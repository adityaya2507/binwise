"""The verified rules engine.

The AI only says WHAT an item is: a category from data/nyc_rules.json (or "unknown") and how
soiled it is. The bin, the instructions, the exceptions, the official source and the date the rule
was checked all come from the rules file, never from the AI. When the AI isn't sure what the item
is, the result says so and asks, instead of guessing a bin.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

RULES_PATH = Path(__file__).with_name("data") / "nyc_rules.json"
UNKNOWN = "unknown"
CERTAINTY = ("clear", "likely", "unsure")
SOILED = ("none", "light", "heavy", "unknown")


# Rule edits made by a rules admin (backend/routes/rules_admin.py), stored in the database and applied
# on top of the rules file: rule id -> {"fields": {...}, "source_title", "source_url", "verified", "change_id"}.
EDITABLE = ("title", "bin", "method", "prep", "exceptions", "mistake")
_overrides: dict[str, dict] = {}


@lru_cache(maxsize=1)
def _file() -> dict:
    data = json.loads(RULES_PATH.read_text())
    for key, rule in data["rules"].items():
        if rule["source"] not in data["sources"]:
            raise ValueError(f"rule {key}: unknown source {rule['source']}")
    return data


@lru_cache(maxsize=1)
def load() -> dict:
    """The rules in force: the reviewed rules file, plus any admin edits (each with its own official source and date)."""
    base = _file()
    if not _overrides:
        return base
    data = {**base, "sources": dict(base["sources"]), "rules": {k: dict(v) for k, v in base["rules"].items()}}
    for key, ov in _overrides.items():
        if key not in data["rules"]:
            continue  # a rule removed from the file since the edit: the file wins
        src = f"admin_{ov['change_id']}"
        data["sources"][src] = {"title": ov["source_title"], "url": ov["source_url"]}
        data["rules"][key].update({k: v for k, v in ov["fields"].items() if k in EDITABLE})
        data["rules"][key].update({"source": src, "verified": ov["verified"], "admin_change": ov["change_id"]})
    data["version"] = f"{base['version']}+{max(ov['change_id'] for ov in _overrides.values())}"
    return data


def set_overrides(overrides: dict[str, dict]) -> dict:
    """Replace the admin edits in force (called at startup and after every admin change)."""
    _overrides.clear()
    _overrides.update(overrides)
    load.cache_clear()
    return load()


def reload() -> dict:
    """After the rules file changes (tests, an admin update)."""
    _file.cache_clear()
    load.cache_clear()
    return load()


def categories() -> list[str]:
    return list(load()["rules"])


def category_guide() -> str:
    """The categories the AI chooses from, with examples (built from the rules file)."""
    return "\n".join(f"- {key}: {rule['examples']}" for key, rule in load()["rules"].items())


def rule_card(key: str) -> dict:
    """A rule as the app shows it: what to do, how, exceptions, the official source and when it was checked."""
    data = load()
    rule = data["rules"][key]
    source = data["sources"][rule["source"]]
    card = {
        "id": key,
        "title": rule["title"],
        "bin": rule["bin"],
        "method": rule["method"],
        "prep": list(rule["prep"]),
        "exceptions": list(rule["exceptions"]),
        "source_title": source["title"],
        "source_url": source["url"],
        "verified": rule["verified"],
    }
    if rule.get("admin_change"):
        card["admin_change"] = rule["admin_change"]  # edited by a rules admin since the file was reviewed
    return card


def decide(category: str, soiled: str = "none") -> dict | None:
    """The rule for an item: its category, adjusted for food soiling. None when unknown."""
    data = load()
    if category not in data["rules"]:
        return None
    override = data.get("soiled_overrides", {}).get(category, {}).get(soiled)
    return rule_card(override or category)


def clean_box(box) -> list[float] | None:
    """The AI's [ymin, xmin, ymax, xmax] (0-1000) as fractions [x, y, w, h], or None if it isn't usable."""
    try:
        ymin, xmin, ymax, xmax = (float(v) for v in box)
    except (TypeError, ValueError):
        return None
    if not (0 <= xmin < xmax <= 1000 and 0 <= ymin < ymax <= 1000):
        return None
    if (xmax - xmin) < 10 or (ymax - ymin) < 10:  # a speck: not a real placement
        return None
    return [round(xmin / 1000, 4), round(ymin / 1000, 4), round((xmax - xmin) / 1000, 4), round((ymax - ymin) / 1000, 4)]


def apply(item: dict) -> dict:
    """Turn the AI's identification of one item into a verified answer.

    Keeps the AI's words for what it is (name, material, its own extra prep steps); takes the bin,
    reason, steps, exceptions, source and verification date from the rules."""
    category = item.get("category") or UNKNOWN
    soiled = item.get("soiled") if item.get("soiled") in SOILED else "unknown"
    certainty = item.get("certainty") if item.get("certainty") in CERTAINTY else "unsure"
    out = {
        "name": item.get("name") or "Item",
        "material": item.get("material") or "",
        "category": category,
        "soiled": soiled,
        "certainty": certainty,
        "ai_bin": item.get("bin"),
        "box": clean_box(item.get("box")),
    }
    card = decide(category, soiled)
    if card is None:
        out.update({
            "bin": "UNKNOWN",
            "reason": "BinWise couldn't tell what this is made of, so it won't guess a bin.",
            "prep_steps": [],
            "common_mistake": "",
            "rule": None,
            "needs_confirmation": True,
            "question": item.get("question") or "What is it made of? Pick the material or describe it.",
        })
        return out
    rule = load()["rules"][card["id"]]
    steps = list(card["prep"])
    for step in item.get("extra_steps") or []:  # item-specific, e.g. "pour out the coffee"
        if step and step not in steps:
            steps.append(step)
    out.update({
        "bin": card["bin"],
        "reason": card["method"],
        "prep_steps": steps,
        "common_mistake": rule.get("mistake", ""),
        "rule": card,
        "needs_confirmation": certainty == "unsure",
        "question": item.get("question") or "",
    })
    return out
