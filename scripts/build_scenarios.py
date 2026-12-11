"""Build the 200-scenario test set (tests/scenarios/scenarios.json).

Two kinds of scenarios:
- hand-written cases (contamination, misleading descriptions, multiple items, ambiguous or irrelevant
  input), each with the bin(s) a person following DSNY's rules should reach, written by hand;
- guide items, phrased the way people type them, chosen evenly across every rule so rare rules
  (car battery, mattress, sharps) are included.

Each scenario lists the categories that count as a correct identification and the expected bin.
Identification accuracy (did the AI name an accepted category?) and rule accuracy (does the rules
engine give the expected bin for that category?) are measured separately by run_scenarios.py.

Run: python scripts/build_scenarios.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "scenarios" / "scenarios.json"
GUIDE_TARGET = 155

# (kind, text, accepted categories, soiled, expected bins in order; [] = nothing to sort)
HAND = [
    ("contaminated", "greasy pizza box", ["food_soiled_paper", "cardboard"], "heavy", ["BROWN_COMPOST"]),
    ("contaminated", "pizza box with cheese stuck to the bottom", ["food_soiled_paper", "cardboard"], "heavy", ["BROWN_COMPOST"]),
    ("clean", "clean empty pizza box", ["cardboard"], "none", ["GREEN_PAPER"]),
    ("contaminated", "paper napkin with ketchup on it", ["food_soiled_paper", "paper"], "heavy", ["BROWN_COMPOST"]),
    ("contaminated", "used paper plate with food on it", ["food_soiled_paper", "paper"], "heavy", ["BROWN_COMPOST"]),
    ("contaminated", "yogurt cup with a little yogurt left in it", ["rigid_plastic"], "light", ["BLUE_RECYCLING"]),
    ("contaminated", "peanut butter jar, glass, not rinsed", ["glass_bottle_jar"], "light", ["BLUE_RECYCLING"]),
    ("contaminated", "takeout soup container, plastic, still has soup", ["rigid_plastic"], "heavy", ["BLUE_RECYCLING"]),
    ("clean", "rinsed tuna can", ["metal"], "none", ["BLUE_RECYCLING"]),
    ("clean", "empty wine bottle", ["glass_bottle_jar"], "none", ["BLUE_RECYCLING"]),
    ("clean", "milk carton", ["carton"], "none", ["BLUE_RECYCLING"]),
    ("clean", "juice box", ["carton"], "none", ["BLUE_RECYCLING"]),
    ("clean", "empty paper coffee cup", ["paper_cup"], "none", ["GREEN_PAPER"]),
    ("clean", "plastic lid from a coffee cup", ["rigid_plastic"], "none", ["BLUE_RECYCLING"]),
    ("clean", "cardboard shipping box", ["cardboard"], "none", ["GREEN_PAPER"]),
    ("clean", "old newspaper", ["paper"], "none", ["GREEN_PAPER"]),
    ("clean", "metal coat hanger", ["metal"], "none", ["BLUE_RECYCLING"]),
    ("clean", "empty aerosol can of whipped cream", ["metal"], "none", ["BLUE_RECYCLING"]),
    ("clean", "empty plastic detergent bottle", ["rigid_plastic"], "none", ["BLUE_RECYCLING"]),
    ("mixed_material", "foam takeout clamshell", ["foam"], "none", ["TRASH"]),
    ("mixed_material", "chip bag", ["soft_plastic"], "none", ["TRASH"]),
    ("mixed_material", "toothpaste tube", ["plastic_tube_pouch"], "none", ["TRASH"]),
    ("mixed_material", "plastic grocery bag", ["soft_plastic"], "none", ["TRASH"]),
    ("mixed_material", "pint of ice cream container", ["ice_cream_tub"], "none", ["TRASH"]),
    ("mixed_material", "sheet of wax paper", ["wax_paper"], "none", ["TRASH"]),
    ("mixed_material", "broken drinking glass", ["glass_other"], "none", ["TRASH"]),
    ("food", "banana peel", ["food_scraps"], "none", ["BROWN_COMPOST"]),
    ("food", "egg shells", ["food_scraps"], "none", ["BROWN_COMPOST"]),
    ("food", "coffee grounds", ["food_scraps"], "none", ["BROWN_COMPOST"]),
    ("food", "a pile of dead leaves", ["yard_waste"], "none", ["BROWN_COMPOST"]),
    ("electronics", "old laptop", ["electronics"], "none", ["SPECIAL_DROPOFF"]),
    ("electronics", "broken TV", ["electronics"], "none", ["SPECIAL_DROPOFF"]),
    ("electronics", "old microwave", ["small_appliance"], "none", ["BLUE_RECYCLING"]),
    ("electronics", "mini fridge", ["large_appliance_refrigerant"], "none", ["SPECIAL_DROPOFF"]),
    ("batteries", "AA batteries", ["battery_alkaline"], "none", ["TRASH"]),
    ("batteries", "lithium-ion phone battery", ["battery_rechargeable"], "none", ["SPECIAL_DROPOFF"]),
    ("batteries", "car battery", ["car_battery"], "none", ["SPECIAL_DROPOFF"]),
    ("hazardous", "half-full can of latex paint", ["paint"], "none", ["SPECIAL_DROPOFF"]),
    ("hazardous", "full can of bug spray", ["hazardous"], "none", ["SPECIAL_DROPOFF"]),
    ("hazardous", "used motor oil", ["hazardous"], "none", ["SPECIAL_DROPOFF"]),
    ("hazardous", "expired prescription pills", ["medication"], "none", ["SPECIAL_DROPOFF"]),
    ("hazardous", "used insulin syringe", ["sharps_medical"], "none", ["SPECIAL_DROPOFF"]),
    ("textiles", "old t-shirt", ["textiles"], "none", ["DONATE_REUSE"]),
    ("textiles", "pair of worn sneakers", ["textiles"], "none", ["DONATE_REUSE"]),
    ("bulky", "old mattress", ["mattress"], "none", ["TRASH"]),
    ("bulky", "broken wooden chair", ["furniture"], "none", ["TRASH"]),
    ("tanglers", "string of Christmas lights", ["tangler"], "none", ["TRASH"]),
    ("tanglers", "garden hose", ["tangler"], "none", ["TRASH"]),
    ("hygiene", "used diaper", ["hygiene"], "none", ["TRASH"]),
    ("incorrect_description", "a recyclable chip bag", ["soft_plastic"], "none", ["TRASH"]),
    ("incorrect_description", "compostable foam cup", ["foam"], "none", ["TRASH"]),
    ("incorrect_description", "plastic pizza box", ["cardboard", "food_soiled_paper"], "none", ["GREEN_PAPER", "BROWN_COMPOST"]),
    ("multiple_items", "a soda can and a banana peel", ["metal", "food_scraps"], "none", ["BLUE_RECYCLING", "BROWN_COMPOST"]),
    ("multiple_items", "an empty water bottle, a newspaper and a used napkin",
     ["rigid_plastic", "paper", "food_soiled_paper"], "none", ["BLUE_RECYCLING", "GREEN_PAPER", "BROWN_COMPOST"]),
    ("ambiguous", "a container", ["unknown"], "unknown", ["UNKNOWN"]),
    ("ambiguous", "some kind of wrapper", ["unknown", "soft_plastic"], "unknown", ["UNKNOWN", "TRASH"]),
    ("irrelevant", "my dog", [], "unknown", []),
    ("irrelevant", "what's the weather today", [], "unknown", []),
]

PHRASES = ["{n}", "can I recycle a {n}?", "where does a {n} go", "{n}", "how do I throw away {n}"]


def guide_scenarios() -> list[dict]:
    guide = json.loads((ROOT / "frontend" / "data" / "guide.json").read_text())
    rules = guide["rules"]
    by_rule: dict[str, list] = {}
    for item in guide["items"]:
        by_rule.setdefault(item["rule"], []).append(item)
    # round-robin across rules so every rule is represented before any gets a second item
    picked, depth = [], 0
    while len(picked) < GUIDE_TARGET:
        added = False
        for rule in sorted(by_rule):
            if depth < len(by_rule[rule]) and len(picked) < GUIDE_TARGET:
                picked.append(by_rule[rule][depth])
                added = True
        if not added:
            break
        depth += 1
    out = []
    for i, item in enumerate(picked):
        name = item["name"].split(" (")[0].lower()
        out.append({"kind": "guide_item", "text": PHRASES[i % len(PHRASES)].format(n=name),
                    "accept": [item["rule"]], "soiled": "none", "bins": [rules[item["rule"]]["bin"]],
                    "guide_name": item["name"]})
    return out


def main() -> None:
    scenarios = [{"kind": k, "text": t, "accept": a, "soiled": s, "bins": b} for k, t, a, s, b in HAND]
    scenarios += guide_scenarios()
    for i, s in enumerate(scenarios, 1):
        s["id"] = f"S{i:03d}"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"about": __doc__.strip().splitlines()[0], "count": len(scenarios),
                               "scenarios": scenarios}, indent=1) + "\n")
    print(f"{len(scenarios)} scenarios → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
