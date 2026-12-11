"""The 200+ scenario set: shape, coverage, and rule accuracy (given the right category, does the rules
engine reach the bin a person following DSNY would?). Identification accuracy needs the live AI and is
measured by scripts/run_scenarios.py against the deployed site."""

import json
from collections import Counter
from pathlib import Path

from backend import rules_engine

DATA = json.loads((Path(__file__).parent / "scenarios" / "scenarios.json").read_text())
SCENARIOS = DATA["scenarios"]


def test_at_least_200_scenarios_covering_the_required_kinds():
    assert len(SCENARIOS) >= 200
    kinds = Counter(s["kind"] for s in SCENARIOS)
    for kind in ("clean", "contaminated", "mixed_material", "food", "electronics", "batteries", "textiles",
                 "hazardous", "ambiguous", "multiple_items", "irrelevant", "incorrect_description"):
        assert kinds[kind] >= 1, kind
    rules_used = {c for s in SCENARIOS for c in s["accept"]} - {"unknown"}
    assert rules_used == set(rules_engine.load()["rules"]), "every rule should appear in at least one scenario"


def test_rule_accuracy_is_100_percent_for_every_accepted_category():
    wrong = []
    for s in SCENARIOS:
        for cat in s["accept"]:
            if cat == "unknown":
                continue
            card = rules_engine.decide(cat, s["soiled"])
            if card["bin"] not in s["bins"]:
                wrong.append((s["id"], s["text"], cat, card["bin"], s["bins"]))
    assert not wrong, wrong
