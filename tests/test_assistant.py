"""The grounded assistant: verified rules and NYC data first, AI only as a cited fallback.
NYC data and the AI are mocked: no network, no key."""

import pytest
from fastapi.testclient import TestClient

from backend import assistant
from backend.main import app
from backend.services import ai, local_data, limits

client = TestClient(app)
UNION_SQ = (40.7359, -73.9911)
FAKE_SITE = {"type": "textiles", "name": "Test textile bin", "address": "1 Test St", "lat": 40.736, "lng": -73.99,
             "miles": 0.1, "hours": "", "notes": "", "website": ""}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every NYC data call is mocked; a test that forgets would fail loudly instead of going online."""
    def boom(*a, **k):
        raise AssertionError("network call in a test")
    monkeypatch.setattr(local_data, "_get_json", boom)
    limits._hits.clear()  # rate limits are tested elsewhere
    limits._cache.clear()


@pytest.fixture
def fake_ai(monkeypatch):
    """Pretend an AI route exists; record what it was asked."""
    calls = []
    replies = []

    def chat(messages):
        calls.append(messages)
        return replies.pop(0) if replies else "ok\nRULES: none"
    monkeypatch.setattr(ai, "_routes", [object()])
    monkeypatch.setattr(ai, "_chat", chat)
    monkeypatch.setattr(ai, "take_daily_ai_call", lambda: True)
    monkeypatch.setattr(ai, "cache_get", lambda key: None)
    monkeypatch.setattr(ai, "cache_put", lambda key, value: None)
    return calls, replies


def ask(question, **extra):
    res = client.post("/api/ask", json={"question": question, **extra})
    assert res.status_code == 200, res.text
    return res.json()


def test_greasy_pizza_box_from_the_rule_without_ai(fake_ai):
    data = ask("Can I recycle a greasy pizza box?")
    assert data["grounded"] and data["rules"] == ["food_soiled_paper"]
    assert "compost" in data["answer"].lower()
    assert data["sources"][0]["url"].startswith("https://")
    assert fake_ai[0] == []  # no AI call


def test_old_laptop_is_electronics():
    data = ask("What should I do with an old laptop?")
    assert data["rules"] == ["electronics"] and "illegal" in data["answer"]
    assert data["site_type"] == "electronics"


def test_batteries_depends_on_the_kind():
    data = ask("Where can I dispose of batteries?")
    assert data["answer"].startswith("It depends")
    assert {"battery_alkaline", "battery_rechargeable"} <= set(data["rules"])
    assert data["safety"]  # rechargeable batteries are a fire risk


def test_plastic_container_is_rigid_plastic():
    assert ask("Can I recycle this plastic container?")["rules"] == ["rigid_plastic"]


def test_nearest_textile_sites_come_from_nyc_data(monkeypatch):
    monkeypatch.setattr(local_data, "nearest", lambda kind, lat, lng, limit: [FAKE_SITE | {"type": kind}])
    data = ask("Where is the nearest textile donation centre?", lat=UNION_SQ[0], lng=UNION_SQ[1])
    assert data["rules"] == ["textiles"] and data["site_type"] == "textiles"
    assert data["sites"][0]["name"] == "Test textile bin"
    assert data["sites"][0]["hours"] == ""  # unknown hours stay unknown
    assert any("Open Data" in s["title"] for s in data["sources"])
    assert data["action"] == "open_local"


def test_nearest_without_location_asks_for_one():
    data = ask("Where is the nearest textile donation centre?")
    assert data["sites"] == [] and "Near me" in data["answer"]


def test_sites_down_is_said_not_hidden(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("503")
    monkeypatch.setattr(local_data, "nearest", down)
    data = ask("where can I drop off an old phone", lat=UNION_SQ[0], lng=UNION_SQ[1])
    assert data["sites"] == [] and "didn't load" in data["answer"]


def test_compost_pickup_needs_an_address():
    data = ask("When is my next compost pickup?")
    assert data["uncertain"] and data["action"] == "open_local"
    assert "never guesses" in data["answer"]


def test_compost_pickup_from_dsny_data(monkeypatch):
    seen = {}

    def schedule(lat, lng):
        seen["point"] = (lat, lng)
        return {"trash": "MWF", "recycling": "W", "compost": "W", "bulk": "F", "district": "MN03", "section": "1"}
    monkeypatch.setattr(local_data, "get_schedule", schedule)
    data = ask("When is my next compost pickup?", lat=UNION_SQ[0], lng=UNION_SQ[1])
    assert "Compost: W" in data["answer"] and "Trash" not in data["answer"]
    assert data["grounded"] and not data["uncertain"]


def test_missing_schedule_is_not_guessed(monkeypatch):
    monkeypatch.setattr(local_data, "get_schedule", lambda lat, lng: {"trash": "MWF", "recycling": "", "compost": "", "bulk": ""})
    data = ask("what day is recycling pickup", lat=UNION_SQ[0], lng=UNION_SQ[1])
    assert "not listed" in data["answer"] and data["uncertain"]


def test_dangerous_unknown_item_gets_official_guidance_only(fake_ai):
    data = ask("how do I get rid of asbestos tiles?")
    assert data["safety"] and data["uncertain"]
    assert any("SAFE" in s["title"] for s in data["sources"])
    assert fake_ai[0] == []  # never asks the AI about dangerous items


def test_needles_point_to_the_official_medical_waste_guidance():
    data = ask("where do used needles go")
    assert data["rules"] == ["sharps_medical"] and data["safety"]
    assert "311" in data["sources"][0]["title"]


def test_ai_fallback_must_cite_real_rules(fake_ai):
    calls, replies = fake_ai
    replies.append("Hula hoops are rigid plastic, so recycle them.\nRULES: [rigid_plastic], [made_up_rule]")
    data = ask("is a hula hoop recyclable?")
    assert calls and "RULES:" in calls[0][0]["content"]
    assert data["rules"] == ["rigid_plastic"] and data["ai"]
    assert "RULES" not in data["answer"]


def test_ai_answer_without_a_rule_is_marked_not_covered(fake_ai):
    _, replies = fake_ai
    replies.append("I think you could try a scrap yard.\nRULES: none")
    data = ask("what about a broken trampoline?")
    assert data["uncertain"] and not data["rules"]
    assert any("How to Get Rid Of" in s["title"] for s in data["sources"])


def test_demo_mode_never_makes_up_an_answer():
    data = ask("what about a broken trampoline?")
    assert data["uncertain"] and data["demo"]


def test_other_languages_get_a_faithful_translation_of_the_rule(fake_ai):
    calls, replies = fake_ai
    replies.append("Caja de pizza grasienta: contenedor marrón.")
    data = ask("greasy pizza box", language="es")
    assert data["answer"].startswith("Caja") and data["translated"]
    assert "Translate" in calls[0][0]["content"] and data["rules"] == ["food_soiled_paper"]


def test_translation_failure_keeps_the_english_rule(monkeypatch, fake_ai):
    def fail(messages):
        raise ai.RouteError("rate limit", 60, "busy")
    monkeypatch.setattr(ai, "_chat", fail)
    data = ask("greasy pizza box", language="es")
    assert "compost" in data["answer"].lower()


def test_parse_ai_answer():
    assert assistant.parse_ai_answer("Hi.\nRULES: metal, nope") == ("Hi.", ["metal"])
    assert assistant.parse_ai_answer("No rules line") == ("No rules line", [])


def test_location_is_rounded_before_use(monkeypatch):
    seen = {}
    monkeypatch.setattr(local_data, "nearest", lambda kind, lat, lng, limit: seen.update(p=(lat, lng)) or [])
    ask("where is the nearest e-waste drop off for a laptop", lat=40.735912, lng=-73.991134)
    assert seen["p"] == (40.736, -73.991)
