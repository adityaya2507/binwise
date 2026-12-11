"""Campus profiles and the aggregate-only institution dashboard."""

import json

from fastapi.testclient import TestClient

from backend.main import app
from backend.routes import institutions
from backend.services import limits

PASSWORD = "correct horse battery"


CREATED = []


def setup_function():
    limits.reset_for_tests()


def teardown_function():
    # delete this test's accounts so their scans and teams don't leak into other tests' leaderboards
    limits.reset_for_tests()
    while CREATED:
        CREATED.pop().request("DELETE", "/api/account", json={"password": PASSWORD})


def user(email, team=None, profile=None, scans=()):
    c = TestClient(app)
    c.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
    if team:
        c.put("/api/me/team", json={"team": team})
    if profile:
        c.put("/api/account/prefs", json={"profile": profile})
    for text in scans:
        c.post("/api/classify", json={"text": text})
    CREATED.append(c)
    return c


def test_public_profile_has_disclaimer_and_no_invented_rules_or_locations():
    c = TestClient(app)
    listed = c.get("/api/institutions").json()["institutions"]
    nyu = next(i for i in listed if i["id"] == "nyu")
    assert "not affiliated" in nyu["disclaimer"].lower()
    p = c.get("/api/institutions/nyu").json()
    assert p["rules"] == [] and p["locations"] == [] and "admins" not in json.dumps(p).lower().replace("is_admin", "")
    assert p["is_admin"] is False and "Brittany Hall" in p["residences"]
    assert c.get("/api/institutions/nope").status_code == 404


def test_profiles_must_cite_sources(tmp_path, monkeypatch):
    (tmp_path / "x.json").write_text(json.dumps({"id": "x", "name": "X", "short": "X", "disclaimer": "d", "residences": [],
                                                 "rules": [{"title": "no source"}], "locations": []}))
    monkeypatch.setattr(institutions, "DATA_DIR", tmp_path)
    institutions._profiles.cache_clear()
    try:
        try:
            institutions._profiles()
            raise AssertionError("should refuse a rule without a source")
        except ValueError:
            pass
    finally:
        monkeypatch.undo()
        institutions._profiles.cache_clear()


def test_dashboard_needs_an_admin(monkeypatch):
    monkeypatch.setenv("INSTITUTION_ADMINS", "nyu=boss@example.edu")
    assert TestClient(app).get("/api/institutions/nyu/dashboard").status_code == 401
    assert user("notboss@example.edu").get("/api/institutions/nyu/dashboard").status_code == 403
    boss = user("boss@example.edu")
    assert boss.get("/api/institutions/nyu/dashboard").status_code == 200
    assert boss.get("/api/institutions/nyu").json()["is_admin"] is True


def test_dashboard_is_aggregate_only_and_hides_small_groups(monkeypatch):
    monkeypatch.setenv("INSTITUTION_ADMINS", "nyu=agg-admin@example.edu")
    for i in range(3):
        user(f"small{i}@example.edu", team="Lipton Hall", scans=["soda can"])
    d = user("agg-admin@example.edu").get("/api/institutions/nyu/dashboard").json()
    text = json.dumps(d)
    assert "@" not in text and "lat" not in text                      # no emails, no locations
    lipton = next(r for r in d["residences"] if r["residence"] == "Lipton Hall")
    assert lipton["members"] == "fewer than 5"


def test_dashboard_numbers_once_the_group_is_big_enough(monkeypatch):
    monkeypatch.setenv("INSTITUTION_ADMINS", "nyu=big-admin@example.edu")
    for i in range(6):
        user(f"big{i}@example.edu", team="Rubin Hall", scans=["soda can"])
    admin = user("big-admin@example.edu")
    d = admin.get("/api/institutions/nyu/dashboard").json()
    rubin = next(r for r in d["residences"] if r["residence"] == "Rubin Hall")
    assert rubin["members"] >= 6 and d["items_identified"] >= 6
    assert any(row["people"] >= 3 for row in d["common_items"])
    csv_text = admin.get("/api/institutions/nyu/report.csv").text
    assert "Rubin Hall" in csv_text and "@" not in csv_text


def test_campaigns_admin_only(monkeypatch):
    monkeypatch.setenv("INSTITUTION_ADMINS", "nyu=camp-admin@example.edu")
    admin = user("camp-admin@example.edu")
    r = admin.post("/api/institutions/nyu/campaigns", json={"title": "Pizza box week", "message": "Greasy boxes go in the brown bin."})
    assert r.status_code == 200
    cid = r.json()["id"]
    assert any(c["id"] == cid for c in TestClient(app).get("/api/institutions/nyu").json()["campaigns"])
    other = user("camp-other@example.edu")
    assert other.post("/api/institutions/nyu/campaigns", json={"title": "Spam", "message": "spam spam"}).status_code == 403
    assert other.delete(f"/api/institutions/nyu/campaigns/{cid}").status_code == 403
    assert admin.delete(f"/api/institutions/nyu/campaigns/{cid}").status_code == 200


def test_qr_code_is_svg_pointing_at_the_campus():
    r = TestClient(app).get("/api/institutions/nyu/qr.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and b"<svg" in r.content
    assert TestClient(app).get("/api/institutions/nyu/qr.svg", params={"place": "nope"}).status_code == 404
