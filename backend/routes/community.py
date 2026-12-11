"""Teams, leaderboard and personal insights."""

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.config import (
    HISTORY_PER_MINUTE,
    INSIGHTS_DAYS,
    LEADERBOARD_SIZE,
    MAX_TEAM_CHARS,
    MIN_TEAM_CHARS,
    PRESET_TEAMS,
    TOP_ITEMS,
)
from backend.db import Membership, Scan, User, get_db, utcnow
from backend.services import limits
from backend.services.auth import optional_user, require_user

router = APIRouter(prefix="/api")

TEAM_ALLOWED = re.compile(r"^[\w .,'&()\-/]+$", re.UNICODE)
DIVERTED_BINS = {"BLUE_RECYCLING", "GREEN_PAPER", "BROWN_COMPOST", "SPECIAL_DROPOFF", "DONATE_REUSE"}


class TeamRequest(BaseModel):
    team: str


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _clean_team(name: str) -> str:
    name = " ".join((name or "").split())
    preset = {t.lower(): t for t in PRESET_TEAMS}
    if name.lower() in preset:
        return preset[name.lower()]
    if not (MIN_TEAM_CHARS <= len(name) <= MAX_TEAM_CHARS) or not TEAM_ALLOWED.match(name):
        raise HTTPException(400, f"Team names need {MIN_TEAM_CHARS}-{MAX_TEAM_CHARS} letters, numbers or spaces.")
    return name.title() if name.islower() else name


@router.get("/teams")
def teams():
    return {"presets": PRESET_TEAMS}


@router.get("/me/team")
def my_team(user: User = Depends(require_user), db: Session = Depends(get_db)):
    m = db.get(Membership, user.id)
    return {"team": m.team if m else None}


@router.put("/me/team")
def join_team(body: TeamRequest, request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    team = _clean_team(body.team)
    m = db.get(Membership, user.id)
    if m:
        m.team = team
    else:
        db.add(Membership(user_id=user.id, team=team))
    db.commit()
    return {"team": team}


@router.delete("/me/team")
def leave_team(user: User = Depends(require_user), db: Session = Depends(get_db)):
    db.execute(delete(Membership).where(Membership.user_id == user.id))
    db.commit()
    return {"team": None}


@router.get("/leaderboard")
def leaderboard(request: Request, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    month_start = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    members = db.execute(select(Membership.user_id, Membership.team)).all()
    team_of = {uid: team for uid, team in members}
    stats = defaultdict(lambda: {"members": 0, "items_all": 0, "items_month": 0})
    for team in team_of.values():
        stats[team]["members"] += 1
    if team_of:
        rows = db.execute(select(Scan.user_id, Scan.created_at, Scan.items).where(Scan.user_id.in_(team_of))).all()
        for uid, created, items in rows:
            n = len(items or [])
            t = stats[team_of[uid]]
            t["items_all"] += n
            if _aware(created) >= month_start:
                t["items_month"] += n
    ranked = sorted(({"team": k, **v} for k, v in stats.items()),
                    key=lambda r: (r["items_month"], r["items_all"], r["members"]), reverse=True)
    my_team_name = team_of.get(user.id) if user else None
    return {"month": month_start.strftime("%B %Y"), "teams": ranked[:LEADERBOARD_SIZE], "my_team": my_team_name}


@router.get("/me/insights")
def insights(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    since = utcnow() - timedelta(days=INSIGHTS_DAYS)
    scans = db.scalars(select(Scan).where(Scan.user_id == user.id)).all()
    per_day = Counter()
    by_bin = Counter()
    names = Counter()
    tricky = Counter()
    total = diverted = 0
    for s in scans:
        items = s.items or []
        total += len(items)
        created = _aware(s.created_at)
        if created >= since:
            per_day[created.date().isoformat()] += len(items)
        for it in items:
            b = it.get("bin", "TRASH")
            by_bin[b] += 1
            diverted += b in DIVERTED_BINS
            name = str(it.get("name", "")).strip().lower()[:60]
            if name:
                names[name] += 1
                # items the identifier wasn't sure about, or that needed the person to confirm the material
                if it.get("certainty") in ("unsure", "likely") or it.get("needs_confirmation"):
                    tricky[name] += 1
    today = utcnow().date()
    days = [(today - timedelta(days=i)).isoformat() for i in range(INSIGHTS_DAYS - 1, -1, -1)]
    return {
        "total_items": total,
        "diverted_items": diverted,
        "diverted_percent": round(100 * diverted / total) if total else 0,
        "per_day": [{"day": d, "items": per_day.get(d, 0)} for d in days],
        "by_bin": dict(by_bin),
        "top_items": [{"name": n, "count": c} for n, c in names.most_common(TOP_ITEMS)],
        "tricky_items": [{"name": n, "count": c} for n, c in tricky.most_common(TOP_ITEMS)],
    }
