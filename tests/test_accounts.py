"""Accounts, sessions and saved history."""

from fastapi.testclient import TestClient

from backend.main import app
from backend.services import limits
from backend.services.auth import hash_password, verify_password

PASSWORD = "correct horse battery"


def setup_function():
    limits.reset_for_tests()


def new_client():
    return TestClient(app)


def test_password_hashing():
    h = hash_password(PASSWORD)
    assert PASSWORD not in h and verify_password(PASSWORD, h) and not verify_password("nope", h)


def test_signup_login_history_flow():
    c = new_client()
    assert c.get("/api/auth/me").json()["user"] is None
    r = c.post("/api/auth/signup", json={"email": "Aditya@NYU.edu ", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["email"] == "aditya@nyu.edu"
    assert "httponly" in r.headers["set-cookie"].lower()

    assert c.post("/api/classify", json={"text": "pizza box"}).json()["saved"] is True
    c.post("/api/classify", json={"text": "soda can"})
    hist = c.get("/api/history").json()
    assert hist["total"] == 2 and hist["scans"][0]["query_text"] == "soda can"

    # another person can't see or delete it
    other = new_client()
    other.post("/api/auth/signup", json={"email": "someone@else.com", "password": PASSWORD})
    assert other.get("/api/history").json()["total"] == 0
    assert other.delete(f"/api/history/{hist['scans'][0]['id']}").status_code == 404

    assert c.delete(f"/api/history/{hist['scans'][0]['id']}").status_code == 200
    assert c.get("/api/history").json()["total"] == 1

    c.post("/api/auth/logout")
    assert c.get("/api/history").status_code == 401

    again = new_client()
    assert again.post("/api/auth/login", json={"email": "aditya@nyu.edu", "password": "wrong-password"}).status_code == 401
    assert again.post("/api/auth/login", json={"email": "aditya@nyu.edu", "password": PASSWORD}).status_code == 200
    assert again.get("/api/history").json()["total"] == 1


def test_signed_out_scans_are_not_saved():
    assert "saved" not in new_client().post("/api/classify", json={"text": "can"}).json()


def test_duplicate_email_and_validation():
    c = new_client()
    c.post("/api/auth/signup", json={"email": "dup@x.com", "password": PASSWORD})
    assert new_client().post("/api/auth/signup", json={"email": "dup@x.com", "password": PASSWORD}).status_code == 409
    assert new_client().post("/api/auth/signup", json={"email": "bad", "password": PASSWORD}).status_code == 400
    assert new_client().post("/api/auth/signup", json={"email": "a@b.co", "password": "short"}).status_code == 400


def test_delete_account_needs_password():
    c = new_client()
    c.post("/api/auth/signup", json={"email": "bye@x.com", "password": PASSWORD})
    c.post("/api/classify", json={"text": "can"})
    assert c.request("DELETE", "/api/account", json={"password": "wrong-password"}).status_code == 401
    assert c.request("DELETE", "/api/account", json={"password": PASSWORD}).status_code == 200
    assert new_client().post("/api/auth/login", json={"email": "bye@x.com", "password": PASSWORD}).status_code == 401


def test_login_is_rate_limited():
    c = new_client()
    codes = [c.post("/api/auth/login", json={"email": "x@y.com", "password": "whatever1"}).status_code for _ in range(11)]
    assert codes[-1] == 429
