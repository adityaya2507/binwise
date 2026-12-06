"""Run with: pytest -q   (works without an API key — uses demo mode)."""

import os

os.environ["DEMO_MODE"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from backend.rules import ALL_BINS  # noqa: E402

client = TestClient(app)


def test_health():
    data = client.get("/api/health").json()
    assert data["ok"] and data["demo_mode"]
    assert "en" in data["languages"]


def test_classify_text():
    data = client.post("/api/classify", json={"text": "greasy pizza box"}).json()
    assert data["items"] and data["items"][0]["bin"] in ALL_BINS


def test_classify_requires_input():
    assert client.post("/api/classify", json={}).status_code == 400


def test_classify_rejects_non_image():
    assert client.post("/api/classify", json={"image": "http://x.com/a.png"}).status_code == 400


def test_ask():
    assert client.post("/api/ask", json={"question": "where do laptops go?"}).json()["answer"]


def test_stats_ignores_unknown_bins(tmp_path, monkeypatch):
    from backend.services import stats_store

    monkeypatch.setattr(stats_store, "STATS_FILE", tmp_path / "s.json")
    data = client.post("/api/stats", json={"bins": ["TRASH", "nope"]}).json()
    assert data["total_items"] == 1


def test_frontend_served():
    assert client.get("/").status_code == 200
    assert client.get("/static/js/main.js").status_code == 200
