"""Synced preferences, data export and complete account deletion."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.db import Membership, Preferences, SessionLocal, User
from backend.main import app
from backend.services import limits

PASSWORD = "correct horse battery"
PLACE = {"label": "6 METROTECH CENTER", "lat": 40.6943, "lng": -73.9868}
FAV = {**PLACE, "type": "electronics", "name": "Test E-waste", "address": "1 Test St"}


def setup_function():
    limits.reset_for_tests()


def signed_in(email):
    c = TestClient(app)
    assert c.post("/api/auth/signup", json={"email": email, "password": PASSWORD}).status_code == 200
    return c


def test_prefs_need_sign_in_and_round_trip():
    assert TestClient(app).get("/api/account/prefs").status_code == 401
    c = signed_in("prefs@example.com")
    assert c.get("/api/account/prefs").json()["places"] == []
    saved = c.put("/api/account/prefs", json={"places": [PLACE], "favorites": [FAV], "language": "es",
                                              "reminders": ["recycling", "trash", "trash"]}).json()
    assert saved["reminders"] == ["recycling", "trash"]
    got = c.get("/api/account/prefs").json()
    assert got["places"][0]["label"] == PLACE["label"] and got["favorites"][0]["type"] == "electronics" and got["language"] == "es"


def test_prefs_reject_bad_input():
    c = signed_in("prefs-bad@example.com")
    assert c.put("/api/account/prefs", json={"places": [{"lat": 34.05, "lng": -118.24}]}).status_code == 422  # not NYC
    assert c.put("/api/account/prefs", json={"places": [PLACE] * 6}).status_code == 422                      # too many
    assert c.put("/api/account/prefs", json={"favorites": [{**FAV, "type": "nope"}]}).status_code == 422
    assert c.put("/api/account/prefs", json={"reminders": ["bulk-nope"]}).status_code == 422


def test_prefs_are_private_per_user():
    a = signed_in("pa@example.com")
    a.put("/api/account/prefs", json={"places": [PLACE]})
    b = signed_in("pb@example.com")
    assert b.get("/api/account/prefs").json()["places"] == []


def test_export_has_everything_and_no_secrets():
    c = signed_in("export@example.com")
    c.post("/api/classify", json={"text": "empty soda can"})
    c.put("/api/account/prefs", json={"places": [PLACE]})
    data = c.get("/api/account/export").json()
    assert data["account"]["email"] == "export@example.com"
    assert len(data["history"]) == 1 and data["preferences"]["places"][0]["label"] == PLACE["label"]
    text = str(data)
    assert "password_hash" not in text and "token" not in text


def test_delete_account_removes_prefs_and_team():
    c = signed_in("gone@example.com")
    c.put("/api/account/prefs", json={"places": [PLACE]})
    assert c.put("/api/me/team", json={"team": "Test Hall"}).status_code == 200
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == "gone@example.com"))
        assert db.get(Preferences, uid) and db.get(Membership, uid)
    assert c.request("DELETE", "/api/account", json={"password": PASSWORD}).status_code == 200
    with SessionLocal() as db:
        assert db.get(Preferences, uid) is None and db.get(Membership, uid) is None
