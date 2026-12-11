"""Map sources/accepted materials and the collection calendar (NYC sources faked)."""

from datetime import date

from fastapi.testclient import TestClient

from backend import rules_engine
from backend.main import app
from backend.services import holidays, limits, local_data
from tests.test_local_and_community import TANDON, fake_get_json

UPDATED_2026_12_01 = 1796083200  # 2026-12-01 00:00 UTC


def setup_function():
    limits.reset_for_tests()
    local_data.reset_for_tests()


def fake_with_meta(url, params=None):
    if "/api/views/" in url:
        return {"rowsUpdatedAt": UPDATED_2026_12_01}
    return fake_get_json(url, params)


def test_sites_carry_source_date_and_verified_accepts(monkeypatch):
    monkeypatch.setattr(local_data, "_get_json", fake_with_meta)
    data = TestClient(app).get("/api/local/sites", params={"type": "food_scraps", "lat": TANDON[0], "lng": TANDON[1]}).json()
    assert data["source"]["updated"] == "2026-12-01" and "if26-z6xq" in data["source"]["url"]
    assert [a["id"] for a in data["accepts"]] == ["food_scraps"]
    assert data["accepts"][0]["source_url"].startswith("https://") and data["accepts"][0]["verified"]


def test_source_date_missing_is_blank_not_invented(monkeypatch):
    monkeypatch.setattr(local_data, "_get_json", fake_get_json)  # meta lookups fail
    assert local_data.source_info("electronics")["updated"] == ""


def test_special_waste_accepts_only_rules_that_name_the_sites():
    for key in local_data.ACCEPTS["special_waste"]:
        assert "Special Waste Drop-Off" in rules_engine.rule_card(key)["method"]


def test_dsny_holidays_2026_match_dsny_notices():
    got = {d.isoformat(): n for d, n in holidays.holidays(2026)}
    for day in ["2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19", "2026-07-04", "2026-09-07",
                "2026-10-12", "2026-11-03", "2026-11-11", "2026-11-26", "2026-12-25"]:
        assert day in got, day
    assert len(got) == 13


def test_upcoming_marks_holidays_without_moving_pickups():
    sched = {"trash": "Mon, Thu", "recycling": "Fri", "compost": "Fri"}
    out = holidays.upcoming(sched, date(2026, 12, 21), weeks=2)
    by_date = {d["date"]: d for d in out["days"]}
    assert by_date["2026-12-25"]["holiday"] == "Christmas Day"
    assert by_date["2026-12-25"]["streams"] == ["recycling", "compost"]
    assert by_date["2026-12-21"]["holiday"] is None and by_date["2026-12-21"]["streams"] == ["trash"]
    assert "2027-01-01" in by_date and by_date["2027-01-01"]["holiday"] == "New Year's Day"
    assert out["missing"] == [] and out["holiday_source"].startswith("https://www.nyc.gov/")


def test_unreadable_or_missing_frequencies_are_reported():
    out = holidays.upcoming({"trash": "Mon", "recycling": "See DSNY", "compost": ""}, date(2026, 12, 21), 1)
    assert out["unreadable"] == ["recycling"] and out["missing"] == ["compost"]
    assert all(d["streams"] == ["trash"] for d in out["days"])


def test_calendar_endpoint(monkeypatch):
    monkeypatch.setattr(local_data, "_get_json", fake_get_json)
    data = TestClient(app).get("/api/local/calendar", params={"lat": TANDON[0], "lng": TANDON[1], "weeks": 3}).json()
    assert data["schedule"]["recycling"] == "Sat" and data["days"]
    assert all(set(d["streams"]) <= {"trash", "recycling", "compost"} for d in data["days"])
    assert len(data["holidays"]) >= 12
