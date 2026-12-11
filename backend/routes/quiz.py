"""Daily quiz results and the team quiz board, scored on the server.

Leaderboard manipulation this prevents: a score can't be typed in (the server scores the answers
against the verified rules), the items can't be chosen (they must be that day's challenge, computed
here exactly as in the browser), a day can't be replayed or back-filled (one result per account per
day, only for today's date give or take the time-zone difference), and nobody's personal results are
shown: only team totals, and only for teams with at least MIN_PLAYERS players that month.

What it can't prevent: the answers are the public guide, so someone can look them up while playing,
and one person can open several accounts. The board therefore ranks by participation first.
"""

from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import quiz_daily, rules_engine
from backend.config import HISTORY_PER_MINUTE, LEADERBOARD_SIZE
from backend.db import Membership, QuizResult, User, get_db, utcnow
from backend.services import limits
from backend.services.auth import optional_user, require_user

router = APIRouter(prefix="/api/quiz")

MIN_PLAYERS = 3  # a team's quiz numbers are shown only when at least this many members played this month


class Answer(BaseModel):
    name: str = Field(max_length=120)
    bin: str = Field(max_length=20)


class DailySubmission(BaseModel):
    day: str = Field(min_length=10, max_length=10)
    answers: list[Answer] = Field(max_length=quiz_daily.DAILY_SIZE)


def _check_day(day: str) -> None:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(422, "day must be YYYY-MM-DD.")
    today = utcnow().date()
    if not (today - timedelta(days=1) <= d <= today + timedelta(days=1)):  # any time zone's "today"
        raise HTTPException(422, "Only today's challenge can be submitted.")


@router.post("/daily")
def submit_daily(body: DailySubmission, request: Request, user: User = Depends(require_user),
                 db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "quiz", HISTORY_PER_MINUTE)
    _check_day(body.day)
    challenge = quiz_daily.daily(body.day)
    if sorted(a.name for a in body.answers) != sorted(q["name"] for q in challenge):
        raise HTTPException(422, "These aren't the items of that day's challenge.")
    by_name = {q["name"]: q for q in challenge}
    results = []
    for a in body.answers:
        right_bin = rules_engine.rule_card(by_name[a.name]["rule"])["bin"]
        results.append({"name": a.name, "answer": a.bin, "bin": right_bin, "correct": a.bin == right_bin})
    right = sum(r["correct"] for r in results)

    existing = db.scalar(select(QuizResult).where(QuizResult.user_id == user.id, QuizResult.day == body.day))
    if existing:
        return {"counted": False, "already": True, "right": existing.right, "total": existing.total,
                "team": existing.team, "results": results}
    membership = db.get(Membership, user.id)
    row = QuizResult(user_id=user.id, day=body.day, team=membership.team if membership else None,
                     right=right, total=len(results))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:  # a double submit racing this one
        db.rollback()
        return {"counted": False, "already": True, "right": right, "total": len(results), "team": row.team,
                "results": results}
    return {"counted": True, "already": False, "right": right, "total": len(results), "team": row.team,
            "results": results}


@router.get("/leaderboard")
def quiz_leaderboard(request: Request, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """This month's daily-challenge results per team: players, challenges completed, share answered right."""
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    month_start = utcnow().date().replace(day=1).isoformat()
    rows = db.execute(select(QuizResult.team, QuizResult.user_id, QuizResult.right, QuizResult.total)
                      .where(QuizResult.team.is_not(None), QuizResult.day >= month_start)).all()
    teams = defaultdict(lambda: {"players": set(), "challenges": 0, "right": 0, "total": 0})
    for team, uid, right, total in rows:
        t = teams[team]
        t["players"].add(uid)
        t["challenges"] += 1
        t["right"] += right
        t["total"] += total
    board = [{"team": name, "players": len(t["players"]), "challenges": t["challenges"],
              "accuracy": round(100 * t["right"] / t["total"]) if t["total"] else 0}
             for name, t in teams.items() if len(t["players"]) >= MIN_PLAYERS]
    board.sort(key=lambda r: (r["challenges"], r["players"], r["accuracy"]), reverse=True)
    hidden = sum(1 for t in teams.values() if len(t["players"]) < MIN_PLAYERS)
    membership = db.get(Membership, user.id) if user else None
    return {"month": utcnow().strftime("%B %Y"), "teams": board[:LEADERBOARD_SIZE], "min_players": MIN_PLAYERS,
            "teams_too_small": hidden, "my_team": membership.team if membership else None}
