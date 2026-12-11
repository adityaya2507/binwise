"""Server-scored daily quiz and the team quiz board."""

import json
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import quiz_daily, rules_engine
from backend.db import utcnow
from backend.main import app
from backend.services import limits

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "correct horse battery"
CREATED = []


@pytest.fixture(autouse=True)
def clean():
    limits.reset_for_tests()
    yield
    while CREATED:
        CREATED.pop().request("DELETE", "/api/account", json={"password": PASSWORD})
    limits.reset_for_tests()


def user(email, team=None):
    c = TestClient(app)
    c.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
    if team:
        c.put("/api/me/team", json={"team": team})
    CREATED.append(c)
    return c


def today() -> str:
    return utcnow().date().isoformat()


def answers(day, right=5):
    """The day's challenge answered with `right` correct bins."""
    out = []
    for i, q in enumerate(quiz_daily.daily(day)):
        good = rules_engine.rule_card(q["rule"])["bin"]
        wrong = "TRASH" if good != "TRASH" else "BLUE_RECYCLING"
        out.append({"name": q["name"], "bin": good if i < right else wrong})
    return out


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the browser's quiz engine")
def test_server_picks_the_same_daily_items_as_the_browser():
    days = [(utcnow().date() + timedelta(days=i)).isoformat() for i in range(-20, 40)]
    script = f"""
      import {{ readFileSync }} from "node:fs";
      import {{ buildQuestions, dailyQuestions }} from "{ROOT / 'frontend/js/quiz-engine.js'}";
      const guide = JSON.parse(readFileSync("{ROOT / 'frontend/data/guide.json'}"));
      const qs = buildQuestions(guide);
      const out = {{}};
      for (const d of {json.dumps(days)}) {{
        const [y, m, dd] = d.split("-").map(Number);
        out[d] = dailyQuestions(qs, new Date(y, m - 1, dd, 12)).map((q) => q.name);
      }}
      console.log(JSON.stringify(out));
    """
    res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    browser = json.loads(res.stdout)
    for d in days:
        assert [q["name"] for q in quiz_daily.daily(d)] == browser[d], d


def test_levels_match_the_browser_engine():
    engine = (ROOT / "frontend/js/quiz-engine.js").read_text()
    beginner = engine[engine.index("BEGINNER_RULES = new Set(["):engine.index("]);")]
    assert all(f'"{r}"' in beginner for r in quiz_daily.BEGINNER_RULES)
    misc = engine[engine.index("export const MISCONCEPTIONS"):engine.index("};", engine.index("export const MISCONCEPTIONS"))]
    assert {line.split(":")[0].strip() for line in misc.splitlines()[1:] if ":" in line} == quiz_daily.ADVANCED_RULES


def test_the_server_scores_once_per_day():
    c = user("quiz-a@example.org", team="Brittany Hall")
    res = c.post("/api/quiz/daily", json={"day": today(), "answers": answers(today(), right=3)}).json()
    assert res["counted"] and res["right"] == 3 and res["total"] == 5 and res["team"] == "Brittany Hall"
    assert sum(r["correct"] for r in res["results"]) == 3
    again = c.post("/api/quiz/daily", json={"day": today(), "answers": answers(today(), right=5)}).json()
    assert again["counted"] is False and again["already"] and again["right"] == 3  # the first result stands
    export = c.get("/api/account/export").json()
    assert export["daily_quiz"] == [{"day": today(), "right": 3, "total": 5, "team": "Brittany Hall"}]


def test_scores_cant_be_typed_items_chosen_or_days_backfilled():
    c = user("quiz-b@example.org", team="Brittany Hall")
    assert TestClient(app).post("/api/quiz/daily", json={"day": today(), "answers": answers(today())}).status_code == 401
    other_day = (utcnow().date() - timedelta(days=5)).isoformat()
    assert c.post("/api/quiz/daily", json={"day": other_day, "answers": answers(other_day)}).status_code == 422
    easy = [{"name": "Aluminum can", "bin": "BLUE_RECYCLING"}] * 5
    assert c.post("/api/quiz/daily", json={"day": today(), "answers": easy}).status_code == 422
    assert c.post("/api/quiz/daily", json={"day": today(), "answers": answers(today())[:3]}).status_code == 422
    assert c.post("/api/quiz/daily", json={"day": "tomorrow!!", "answers": answers(today())}).status_code == 422
    forged = {"day": today(), "answers": answers(today(), right=0), "right": 5}
    assert c.post("/api/quiz/daily", json=forged).json()["right"] == 0


def test_board_shows_team_totals_only_for_teams_with_enough_players():
    for i in range(3):
        user(f"quiz-big-{i}@example.org", team="Weinstein Hall").post(
            "/api/quiz/daily", json={"day": today(), "answers": answers(today(), right=4)})
    user("quiz-solo@example.org", team="Solo Team").post(
        "/api/quiz/daily", json={"day": today(), "answers": answers(today(), right=5)})
    board = TestClient(app).get("/api/quiz/leaderboard").json()
    rows = {t["team"]: t for t in board["teams"]}
    assert rows["Weinstein Hall"] == {"team": "Weinstein Hall", "players": 3, "challenges": 3, "accuracy": 80}
    assert "Solo Team" not in rows and board["teams_too_small"] >= 1 and board["min_players"] == 3
    assert "email" not in json.dumps(board) and "quiz-big" not in json.dumps(board)


def test_deleting_the_account_removes_its_quiz_results():
    from backend.db import QuizResult, SessionLocal, User
    c = user("quiz-del@example.org", team="Brittany Hall")
    assert c.post("/api/quiz/daily", json={"day": today(), "answers": answers(today())}).json()["counted"]
    db = SessionLocal()
    try:
        uid = db.query(User).filter(User.email == "quiz-del@example.org").one().id
        assert db.query(QuizResult).filter(QuizResult.user_id == uid).count() == 1
        CREATED.remove(c)
        assert c.request("DELETE", "/api/account", json={"password": PASSWORD}).status_code == 200
        db.expire_all()
        assert db.query(QuizResult).filter(QuizResult.user_id == uid).count() == 0
    finally:
        db.close()
