"""Rules admin: rule updates need an admin, an official nyc.gov source and a check date; they apply at once,
are kept in a history, and can be reverted."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend import rules_engine
from backend.db import RuleChange, SessionLocal
from backend.main import app
from backend.routes import rules_admin
from backend.services import limits

PASSWORD = "correct horse battery"
ADMIN = "rules-admin@example.org"
CREATED = []

EDIT = {
    "bin": "SPECIAL_DROPOFF",
    "method": "Take it to a battery drop-off.",
    "source_title": "DSNY: Batteries",
    "source_url": "https://www.nyc.gov/site/dsny/collection/get-rid-of/batteries.page",
    "verified": date.today().isoformat(),
    "note": "Test: DSNY changed the battery guidance.",
}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setenv("RULES_ADMINS", f"{ADMIN}, other-admin@example.org")
    limits.reset_for_tests()
    yield
    db = SessionLocal()
    db.query(RuleChange).delete()
    db.commit()
    rules_admin.apply_active(db)
    db.close()
    while CREATED:
        CREATED.pop().request("DELETE", "/api/account", json={"password": PASSWORD})
    limits.reset_for_tests()


def user(email):
    c = TestClient(app)
    c.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
    CREATED.append(c)
    return c


def test_only_rules_admins_can_see_or_change_rules():
    assert TestClient(app).get("/api/admin/rules").status_code == 401
    someone = user("not-admin@example.org")
    assert someone.get("/api/admin/rules").status_code == 403
    assert someone.post("/api/admin/rules/battery_alkaline", json=EDIT).status_code == 403
    admin = user(ADMIN)
    data = admin.get("/api/admin/rules").json()
    assert len(data["rules"]) == len(rules_engine.categories()) and "SPECIAL_DROPOFF" in data["bins"]


@pytest.mark.parametrize("bad, why", [
    ({"source_url": "https://example.com/batteries"}, "nyc.gov"),
    ({"source_url": "http://www.nyc.gov/site/dsny/x.page"}, "nyc.gov"),
    ({"source_url": "https://nyc.gov.evil.example/x"}, "nyc.gov"),
    ({"verified": (date.today() + timedelta(days=2)).isoformat()}, "future"),
    ({"verified": "11/12/2026"}, "date"),
    ({"bin": "BLACK_HOLE"}, "Bin must be"),
    ({"prep": ["x" * 301]}, "at most"),
])
def test_changes_need_an_official_source_a_real_date_and_a_known_bin(bad, why):
    admin = user(ADMIN)
    res = admin.post("/api/admin/rules/battery_alkaline", json=EDIT | bad)
    assert res.status_code == 422 and why in res.text
    assert admin.post("/api/admin/rules/not_a_rule", json=EDIT).status_code == 404
    missing = {k: v for k, v in EDIT.items() if k != "note"}
    assert admin.post("/api/admin/rules/battery_alkaline", json=missing).status_code == 422
    assert rules_engine.rule_card("battery_alkaline")["bin"] == "TRASH"  # nothing applied


def test_a_change_applies_everywhere_at_once_and_can_be_reverted():
    admin = user(ADMIN)
    limits.cache_put("stale", {"answer": "old rule"})
    res = admin.post("/api/admin/rules/battery_alkaline", json=EDIT)
    assert res.status_code == 200, res.text
    change = res.json()["change"]
    assert change["fields"] == {"bin": "SPECIAL_DROPOFF", "method": EDIT["method"]}
    assert change["previous"]["bin"] == "TRASH" and change["editor"] == ADMIN
    assert limits.cache_get("stale") is None  # cached answers with the old rule are gone

    # scans (via the correction route), the public rules list (guide + quiz) and the assistant all see it
    c = TestClient(app)
    decided = c.post("/api/decide", json={"name": "AA battery", "category": "battery_alkaline"}).json()
    assert decided["bin"] == "SPECIAL_DROPOFF" and decided["rule"]["source_url"] == EDIT["source_url"]
    assert decided["rule"]["verified"] == EDIT["verified"] and decided["rule"]["admin_change"] == change["id"]
    public = {r["id"]: r for r in c.get("/api/rules").json()["rules"]}
    assert public["battery_alkaline"]["bin"] == "SPECIAL_DROPOFF"
    assert c.get("/api/rules").json()["version"].endswith(f"+{change['id']}")
    assert public["metal"]["bin"] == "BLUE_RECYCLING" and "admin_change" not in public["metal"]  # others untouched

    # a second admin reverts it: the reviewed file's rule is back, and the history keeps both facts
    other = user("other-admin@example.org")
    rev = other.post(f"/api/admin/rules/changes/{change['id']}/revert", json={}).json()
    assert rev["change"]["reverted_by"] == "other-admin@example.org"
    assert rules_engine.rule_card("battery_alkaline")["bin"] == "TRASH"
    assert "admin_change" not in rules_engine.rule_card("battery_alkaline")
    history = admin.get("/api/admin/rules").json()["changes"]
    assert history[0]["id"] == change["id"] and history[0]["reverted_at"]


def test_later_changes_stack_and_survive_a_restart():
    admin = user(ADMIN)
    admin.post("/api/admin/rules/battery_alkaline", json=EDIT)
    admin.post("/api/admin/rules/battery_alkaline", json=EDIT | {"method": "Newer wording.", "exceptions": []})
    rules_engine.set_overrides({})  # as after a restart, before the database is read
    rules_admin.load_at_startup()
    card = rules_engine.rule_card("battery_alkaline")
    assert card["bin"] == "SPECIAL_DROPOFF" and card["method"] == "Newer wording." and card["exceptions"] == []


def test_nothing_changed_is_refused():
    admin = user(ADMIN)
    card = rules_engine.rule_card("metal")
    res = admin.post("/api/admin/rules/metal", json={**EDIT, "bin": card["bin"], "method": card["method"],
                                                     "source_url": card["source_url"], "verified": card["verified"]})
    assert res.status_code == 422


def test_admin_page_is_served_but_holds_no_data():
    page = TestClient(app).get("/admin/rules")
    assert page.status_code == 200 and "/static/js/admin-rules.js" in page.text and "battery" not in page.text.lower()
