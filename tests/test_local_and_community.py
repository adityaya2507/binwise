"""Near-me data (with the NYC sources faked) and teams / leaderboard / insights."""

from fastapi.testclient import TestClient

from backend.main import app
from backend.services import limits, local_data

PASSWORD = "correct horse battery"
TANDON = (40.6943, -73.9868)


def setup_function():
    limits.reset_for_tests()
    local_data.reset_for_tests()


def fake_get_json(url, params=None):
    if "if26-z6xq" in url:
        return [
            {"food_scrap_drop_off_site": "Far Garden", "location": "Bronx", "latitude": "40.85", "longitude": "-73.88"},
            {"food_scrap_drop_off_site": "MetroTech Commons", "location": "Brooklyn", "latitude": "40.6935",
             "longitude": "-73.9865", "open_months": "Year Round", "operation_day_hours": "Sat 9-1"},
            {"food_scrap_drop_off_site": "Bad row", "latitude": "not a number", "longitude": "-73.9"},
            {"food_scrap_drop_off_site": "Los Angeles?", "latitude": "34.05", "longitude": "-118.24"},
        ]
    if "Frequencies" in url:
        return {"features": [{"attributes": {"DISTRICT": "BKN02", "SECTION": "BKN021", "FREQ_REFUSE": "Tue, Thu, Sat",
                                             "FREQ_RECYCLING": "Sat", "FREQ_ORGANICS": "Sat", "FREQ_BULK": "Tue, Thu, Sat"}}]}
    if "geosearch" in url:
        return {"features": [{"geometry": {"coordinates": [TANDON[1], TANDON[0]]}, "properties": {"label": "6 METROTECH CENTER"}}]}
    raise AssertionError(url)


def test_sites_sorted_by_distance_and_cleaned(monkeypatch):
    monkeypatch.setattr(local_data, "_get_json", fake_get_json)
    c = TestClient(app)
    data = c.get("/api/local/sites", params={"type": "food_scraps", "lat": TANDON[0], "lng": TANDON[1]}).json()
    names = [s["name"] for s in data["sites"]]
    assert names == ["MetroTech Commons", "Far Garden"]       # nearest first; junk + non-NYC dropped
    assert data["sites"][0]["miles"] < 0.2 and "Sat 9-1" in data["sites"][0]["hours"]


def test_schedule_and_geocode(monkeypatch):
    monkeypatch.setattr(local_data, "_get_json", fake_get_json)
    c = TestClient(app)
    s = c.get("/api/local/schedule", params={"lat": TANDON[0], "lng": TANDON[1]}).json()
    assert s["recycling"] == "Sat" and s["trash"] == "Tue, Thu, Sat"
    g = c.get("/api/local/geocode", params={"q": "6 MetroTech Center"}).json()
    assert g["label"] == "6 METROTECH CENTER"


def test_local_rejects_outside_nyc_and_bad_type():
    c = TestClient(app)
    assert c.get("/api/local/schedule", params={"lat": 34.05, "lng": -118.24}).status_code == 400
    assert c.get("/api/local/sites", params={"type": "nope", "lat": TANDON[0], "lng": TANDON[1]}).status_code == 400


def test_stale_cache_survives_source_outage(monkeypatch):
    monkeypatch.setattr(local_data, "_get_json", fake_get_json)
    local_data.get_sites("food_scraps")
    monkeypatch.setattr(local_data, "SITES_TTL_SECONDS", -1)  # force refresh
    monkeypatch.setattr(local_data, "_get_json", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert len(local_data.get_sites("food_scraps")) == 2


def signed_in(email):
    c = TestClient(app)
    c.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
    return c


def test_teams_leaderboard_and_insights():
    a = signed_in("a@team.com")
    b = signed_in("b@team.com")
    assert a.put("/api/me/team", json={"team": "othmer hall"}).json()["team"] == "Othmer Hall"  # preset match
    assert b.put("/api/me/team", json={"team": "Rubin Hall"}).status_code == 200
    assert b.put("/api/me/team", json={"team": "<script>"}).status_code == 400
    a.post("/api/classify", json={"text": "pizza box and soda can"})   # demo: 2 items
    b.post("/api/classify", json={"text": "banana"})                   # demo: 1 item

    lb = a.get("/api/leaderboard").json()
    assert [t["team"] for t in lb["teams"]][:2] == ["Othmer Hall", "Rubin Hall"]
    assert lb["teams"][0]["items_month"] == 2 and lb["my_team"] == "Othmer Hall"

    ins = a.get("/api/me/insights").json()
    assert ins["total_items"] == 2 and len(ins["per_day"]) == 30 and ins["per_day"][-1]["items"] == 2
    assert ins["diverted_percent"] == 100

    assert a.delete("/api/me/team").json()["team"] is None
    assert TestClient(app).get("/api/me/insights").status_code == 401


def test_retranslate_does_not_save_twice():
    c = signed_in("r@team.com")
    c.post("/api/classify", json={"text": "soda can", "language": "en"})
    out = c.post("/api/classify", json={"text": "soda can", "language": "hi", "save": False}).json()
    assert "saved" not in out and c.get("/api/history").json()["total"] == 1
