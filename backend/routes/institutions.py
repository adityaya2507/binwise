"""Campus / institution mode: public profiles, and an aggregate-only dashboard for authorized admins.

Each institution is a JSON file in backend/data/institutions/ (residences, verified campus rules and
locations with sources, challenges). Admins are named only in the INSTITUTION_ADMINS environment
variable (never in the repository): "nyu=a@example.edu,b@example.edu;other=c@example.org".

Privacy: dashboards never show a person, an email, a search history or a location. Members are
counted only through what they chose (a campus profile in their preferences, or a team that is one of
the institution's residences). Any group smaller than MIN_GROUP is reported as "fewer than 5", and an
item name is shown only if at least MIN_PEOPLE_PER_ITEM different members sorted it.
"""

import csv
import io
import json
import os
from collections import Counter, defaultdict
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.config import HISTORY_PER_MINUTE
from backend.db import Campaign, Membership, Preferences, Scan, User, get_db, utcnow
from backend.services import limits
from backend.services.auth import optional_user, require_user

router = APIRouter(prefix="/api/institutions")

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "institutions"
MIN_GROUP = 5             # smallest group we report numbers for
MIN_PEOPLE_PER_ITEM = 3   # an item name appears only if this many members sorted it
WINDOW_DAYS = 30
MAX_CAMPAIGNS = 10
TOP_N = 10


@lru_cache
def _profiles() -> dict:
    out = {}
    for path in sorted(DATA_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        for rule in data.get("rules", []):
            if not (rule.get("source_url") and rule.get("verified")):
                raise ValueError(f"{path.name}: every campus rule needs source_url and verified")
        for loc in data.get("locations", []):
            if not (loc.get("source_url") and loc.get("verified")):
                raise ValueError(f"{path.name}: every campus location needs source_url and verified")
        out[data["id"]] = data
    return out


def _profile(inst: str) -> dict:
    data = _profiles().get(inst)
    if not data:
        raise HTTPException(404, "No such campus profile.")
    return data


def _admins() -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for part in os.getenv("INSTITUTION_ADMINS", "").split(";"):
        if "=" in part:
            inst, emails = part.split("=", 1)
            out[inst.strip()] |= {e.strip().lower() for e in emails.split(",") if e.strip()}
    return out


def _is_admin(user: User | None, inst: str) -> bool:
    return bool(user) and user.email.lower() in _admins().get(inst, set())


def require_admin(inst: str, user: User = Depends(require_user)) -> User:
    _profile(inst)
    if not _is_admin(user, inst):
        raise HTTPException(403, "Only this institution's dashboard admins can see this.")
    return user


# ---------- public ----------
@router.get("")
def list_institutions():
    return {"institutions": [{"id": p["id"], "name": p["name"], "short": p["short"], "disclaimer": p["disclaimer"]}
                             for p in _profiles().values()]}


@router.get("/{inst}")
def institution(inst: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    p = _profile(inst)
    campaigns = db.scalars(select(Campaign).where(Campaign.institution == inst).order_by(Campaign.id.desc())).all()
    return {**{k: v for k, v in p.items()},
            "campaigns": [{"id": c.id, "title": c.title, "message": c.message} for c in campaigns],
            "is_admin": _is_admin(user, inst)}


@router.get("/{inst}/qr.svg")
def qr_code(inst: str, request: Request, place: str = ""):
    """A QR code that opens BinWise on this campus profile (and a campus location, if given)."""
    p = _profile(inst)
    if place and place not in {loc["id"] for loc in p.get("locations", [])}:
        raise HTTPException(404, "No such campus location.")
    import segno  # imported here so the rest of the app runs even if the package is missing

    url = str(request.base_url).rstrip("/") + f"/?campus={inst}" + (f"&place={place}" if place else "")
    if request.headers.get("x-forwarded-proto") == "https":
        url = url.replace("http://", "https://", 1)
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", scale=8, border=4, title=f"BinWise {p['short']}")
    return Response(buf.getvalue(), media_type="image/svg+xml",
                    headers={"Content-Disposition": f'inline; filename="binwise-{inst}{"-" + place if place else ""}.svg"'})


# ---------- admin: aggregates only ----------
def _member_ids(db: Session, inst: str) -> dict[int, str]:
    """user id → residence ('' if unknown), for people who chose this campus or one of its residences."""
    residences = set(_profile(inst)["residences"])
    members: dict[int, str] = {}
    for row in db.scalars(select(Preferences)).all():
        if (row.data or {}).get("profile") == inst:
            members[row.user_id] = ""
    for m in db.scalars(select(Membership)).all():
        if m.team in residences:
            members[m.user_id] = m.team
    return members


def _bucket(n: int) -> int | str:
    return n if n >= MIN_GROUP else f"fewer than {MIN_GROUP}"


def _dashboard(db: Session, inst: str) -> dict:
    members = _member_ids(db, inst)
    since = utcnow() - timedelta(days=WINDOW_DAYS)
    by_bin, unsure_people, item_people = Counter(), defaultdict(set), defaultdict(set)
    active, per_res_members, per_res_active = set(), Counter(members.values()), Counter()
    items_total = 0
    if members:
        for s in db.scalars(select(Scan).where(Scan.user_id.in_(list(members)))).all():
            created = s.created_at if s.created_at.tzinfo else s.created_at.replace(tzinfo=since.tzinfo)
            if created < since:
                continue
            if s.user_id not in active:
                active.add(s.user_id)
                per_res_active[members[s.user_id]] += 1
            for it in s.items or []:
                items_total += 1
                by_bin[it.get("bin", "UNKNOWN")] += 1
                name = str(it.get("name", "")).strip().lower()[:60]
                if name:
                    item_people[name].add(s.user_id)
                    if it.get("certainty") in ("unsure", "likely") or it.get("needs_confirmation"):
                        unsure_people[name].add(s.user_id)
    enough = len(members) >= MIN_GROUP
    common = sorted(((n, len(u)) for n, u in item_people.items() if len(u) >= MIN_PEOPLE_PER_ITEM), key=lambda x: -x[1])
    tricky = sorted(((n, len(u)) for n, u in unsure_people.items() if len(u) >= MIN_PEOPLE_PER_ITEM), key=lambda x: -x[1])
    return {
        "institution": inst,
        "window_days": WINDOW_DAYS,
        "min_group": MIN_GROUP,
        "members": _bucket(len(members)),
        "active_members": _bucket(len(active)) if enough else f"fewer than {MIN_GROUP}",
        "items_identified": items_total if enough else None,
        "items_by_bin": dict(by_bin) if enough else {},
        "common_items": [{"name": n, "people": c} for n, c in common[:TOP_N]] if enough else [],
        "needs_confirmation": [{"name": n, "people": c} for n, c in tricky[:TOP_N]] if enough else [],
        "residences": [{"residence": r, "members": _bucket(per_res_members[r]), "active": _bucket(per_res_active[r])}
                       for r in _profile(inst)["residences"] if per_res_members[r]],
        "note": "Aggregates only. Items identified are scans, not confirmed disposals. Groups under "
                f"{MIN_GROUP} people and items sorted by fewer than {MIN_PEOPLE_PER_ITEM} people are hidden.",
    }


@router.get("/{inst}/dashboard")
def dashboard(inst: str, request: Request, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    return _dashboard(db, inst)


@router.get("/{inst}/report.csv")
def report(inst: str, request: Request, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    d = _dashboard(db, inst)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["BinWise campus report", inst, f"last {WINDOW_DAYS} days", utcnow().date().isoformat()])
    w.writerow([d["note"]])
    w.writerow([])
    w.writerow(["Measure", "Value"])
    for key in ("members", "active_members", "items_identified"):
        w.writerow([key.replace("_", " "), d[key] if d[key] is not None else f"hidden (fewer than {MIN_GROUP} members)"])
    w.writerow([])
    w.writerow(["Bin", "Items identified"])
    for b, n in sorted(d["items_by_bin"].items()):
        w.writerow([b, n])
    w.writerow([])
    w.writerow(["Residence", "Members", "Active"])
    for r in d["residences"]:
        w.writerow([r["residence"], r["members"], r["active"]])
    w.writerow([])
    w.writerow(["Needed confirmation (item)", "People"])
    for r in d["needs_confirmation"]:
        w.writerow([r["name"], r["people"]])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="binwise-{inst}-report.csv"'})


class CampaignIn(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    message: str = Field(min_length=3, max_length=400)


@router.post("/{inst}/campaigns")
def add_campaign(inst: str, body: CampaignIn, request: Request, user: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    count = len(db.scalars(select(Campaign.id).where(Campaign.institution == inst)).all())
    if count >= MAX_CAMPAIGNS:
        raise HTTPException(400, f"Up to {MAX_CAMPAIGNS} campaigns at a time. Remove one first.")
    c = Campaign(institution=inst, title=" ".join(body.title.split()), message=" ".join(body.message.split()),
                 created_by=user.id)
    db.add(c)
    db.commit()
    return {"id": c.id, "title": c.title, "message": c.message}


@router.delete("/{inst}/campaigns/{campaign_id}")
def remove_campaign(inst: str, campaign_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    result = db.execute(delete(Campaign).where(Campaign.id == campaign_id, Campaign.institution == inst))
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(404, "Not found.")
    return {"ok": True}
