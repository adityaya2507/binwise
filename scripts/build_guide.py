"""Build frontend/data/guide.json: every guide item with its verified rule copied in, so the guide
works offline with no AI call. Run after editing scripts/guide_items.py or the rules file;
CI fails if the committed file is out of date."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backend import rules_engine  # noqa: E402
from guide_items import BRANDS, GROUPS, ITEMS  # noqa: E402

OUT = ROOT / "frontend" / "data" / "guide.json"


def build() -> dict:
    data = rules_engine.load()
    rules = {key: rules_engine.rule_card(key) for key in data["rules"]}
    names = {item[0] for item in ITEMS}
    unknown = set(BRANDS) - names
    if unknown:
        raise ValueError(f"BRANDS names items that don't exist: {sorted(unknown)}")
    items = []
    for name, category, aliases, soiled, note in ITEMS:
        card = rules_engine.decide(category, soiled)
        brands = BRANDS.get(name, "")
        items.append({"name": name, "aliases": " ".join(x for x in (aliases, brands) if x), "rule": card["id"],
                      "group": GROUPS[category], "note": note})
    return {"version": data["version"], "jurisdiction": data["jurisdiction"], "rules": rules,
            "items": sorted(items, key=lambda i: i["name"].lower())}


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=0) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
