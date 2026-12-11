"""The verified rules engine: the AI identifies, the rules decide; every rule has a source."""

import json
import re

import pytest

from backend import rules_engine
from backend.services import ai


def test_every_rule_is_complete_and_sourced():
    data = rules_engine.load()
    bins = {"BLUE_RECYCLING", "GREEN_PAPER", "BROWN_COMPOST", "TRASH", "SPECIAL_DROPOFF", "DONATE_REUSE"}
    assert len(data["rules"]) >= 30
    for key, rule in data["rules"].items():
        assert rule["bin"] in bins, key
        assert rule["method"] and rule["examples"], key
        assert isinstance(rule["prep"], list) and isinstance(rule["exceptions"], list), key
        source = data["sources"][rule["source"]]
        assert source["url"].startswith("https://"), key
        assert rule["verified"] is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}", rule["verified"]), key


@pytest.mark.parametrize("category, soiled, expected", [
    ("paper_cup", "none", "GREEN_PAPER"),          # DSNY: paper cups, if empty and dry
    ("cardboard", "light", "GREEN_PAPER"),          # lightly soiled pizza boxes are paper
    ("cardboard", "heavy", "BROWN_COMPOST"),        # greasy pizza box -> compost
    ("rigid_plastic", "heavy", "BLUE_RECYCLING"),   # dirty plastic is still plastic (rinse it)
    ("metal", "heavy", "BLUE_RECYCLING"),           # metal is never compost
    ("glass_other", "none", "TRASH"),
    ("ice_cream_tub", "none", "TRASH"),
    ("carton", "none", "BLUE_RECYCLING"),
    ("electronics", "none", "SPECIAL_DROPOFF"),
    ("battery_rechargeable", "none", "SPECIAL_DROPOFF"),
    ("food_scraps", "heavy", "BROWN_COMPOST"),
    ("mattress", "none", "TRASH"),
])
def test_decisions(category, soiled, expected):
    assert rules_engine.decide(category, soiled)["bin"] == expected


def test_the_ai_bin_is_ignored():
    item = rules_engine.apply({"name": "Foil tray", "material": "aluminum", "category": "metal", "soiled": "heavy",
                               "certainty": "clear", "bin": "BROWN_COMPOST", "extra_steps": ["Scrape food into compost"]})
    assert item["bin"] == "BLUE_RECYCLING"
    assert item["ai_bin"] == "BROWN_COMPOST"
    assert "Scrape food into compost" in item["prep_steps"]
    assert item["rule"]["source_url"].startswith("https://www.nyc.gov/")
    assert item["rule"]["verified"] == "2026-12-11"


def test_unknown_material_asks_instead_of_guessing():
    item = rules_engine.apply({"name": "Cup", "material": "", "category": "unknown", "soiled": "unknown",
                               "certainty": "unsure", "question": "Is this cup paper or foam?"})
    assert item["bin"] == "UNKNOWN"
    assert item["needs_confirmation"] is True
    assert item["question"] == "Is this cup paper or foam?"
    assert item["rule"] is None


def test_unverified_rules_point_to_official_guidance():
    card = rules_engine.decide("sharps_medical")
    assert card["verified"] is None
    assert "311" in card["method"]


def test_classify_runs_ai_output_through_the_rules(monkeypatch):
    raw = {"items": [{"name": "Coffee cup", "material": "paper", "category": "paper_cup", "soiled": "none",
                      "certainty": "likely", "question": "", "extra_steps": ["Pour out the coffee"]},
                     {"name": "Mystery cup", "material": "", "category": "unknown", "soiled": "unknown",
                      "certainty": "unsure", "question": "Is it paper or foam?", "extra_steps": []}],
           "needs_better_photo": False, "clarifying_question": "", "scene_description": "Two cups.", "fun_fact": "Made up."}
    out = ai._normalize(json.loads(json.dumps(raw)))
    assert [i["bin"] for i in out["items"]] == ["GREEN_PAPER", "UNKNOWN"]
    assert out["clarifying_question"] == "Is it paper or foam?"
    assert out["fun_fact"] == ""


def test_schema_offers_every_category():
    from backend.rules import ITEM_SCHEMA
    assert set(ITEM_SCHEMA["properties"]["category"]["enum"]) == set(rules_engine.categories()) | {"unknown"}


def test_boxes_are_converted_and_bad_ones_dropped():
    from backend.rules_engine import clean_box
    assert clean_box([100, 200, 600, 700]) == [0.2, 0.1, 0.5, 0.5]
    assert clean_box([]) is None
    assert clean_box(None) is None
    assert clean_box([600, 200, 100, 700]) is None      # upside down
    assert clean_box([0, 0, 1200, 500]) is None         # off the image
    assert clean_box([10, 10, 12, 12]) is None          # a speck
    assert clean_box(["a", 1, 2, 3]) is None


def test_apply_carries_the_box():
    from backend.rules_engine import apply
    out = apply({"name": "Can", "material": "aluminum", "category": "metal", "soiled": "none",
                 "certainty": "clear", "box": [0, 0, 500, 500]})
    assert out["box"] == [0.0, 0.0, 0.5, 0.5] and out["bin"] == "BLUE_RECYCLING"
