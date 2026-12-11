"""Score a live run of the scenario set (results JSON from the deployed site) against tests/scenarios.

Reports three numbers separately, plus latency:
- identification accuracy: the AI named an accepted category for the item (or, for multiple items,
  covered every expected category; for ambiguous input, said "unknown" or "unsure"; for irrelevant
  input, returned nothing to sort or "unknown");
- rule accuracy: given the AI's category, the rules engine's bin matches the expected bin(s);
- end-to-end accuracy: the bin shown to the user is right.

Usage: python scripts/score_scenarios.py results.json > docs/test-results-2.0-scenarios.md
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def judge(s: dict, r: dict) -> tuple[bool, bool, bool]:
    """For one expected item, the AI may also list leftover food as its own item (DSNY: scrape food
    into compost), so the expected item counts as found if any returned item has an accepted category."""
    items = r.get("items") or []
    cats = [i["c"] for i in items]
    bins = [i["b"] for i in items]
    if s["kind"] == "irrelevant":
        ok = not items or all(c == "unknown" for c in cats)
        return ok, True, ok
    if s["kind"] == "ambiguous":
        ok = any(c == "unknown" or i.get("u") == "unsure" for c, i in zip(cats, items)) or any(c in s["accept"] for c in cats)
        return ok, True, ok and (not bins or any(b in s["bins"] for b in bins))
    if s["kind"] == "multiple_items":
        ident = all(c in cats for c in s["accept"] if c not in ("food_soiled_paper",)) and len(items) >= len(s["bins"])
        end = all(b in bins for b in s["bins"])
        return ident, True, end
    match = next((i for i in items if i["c"] in s["accept"]), None)
    main = match or (items[0] if items else None)
    ident = match is not None
    rule = (not ident) or match["b"] in s["bins"]
    end = main is not None and main["b"] in s["bins"]
    return ident, rule, end


def main(path: str) -> None:
    scenarios = {s["id"]: s for s in json.loads((ROOT / "tests/scenarios/scenarios.json").read_text())["scenarios"]}
    results = json.loads(Path(path).read_text())
    results = results["results"] if isinstance(results, dict) else results
    by_kind = defaultdict(lambda: [0, 0, 0, 0])
    misses, ms, errors, demo = [], [], 0, 0
    for r in results:
        s = scenarios[r["id"]]
        if r["status"] != 200:
            errors += 1
            continue
        demo += r.get("demo", False)
        ms.append(r["ms"])
        ident, rule, end = judge(s, r)
        k = by_kind["all"], by_kind[s["kind"]]
        for row in k:
            row[0] += 1; row[1] += ident; row[2] += rule; row[3] += end
        if not (ident and end):
            got = ", ".join(f"{i['c']} → {i['b']}" for i in r.get("items") or []) or "nothing"
            misses.append(f"| {s['id']} | {s['kind']} | {s['text']} | {', '.join(s['accept']) or '(none)'} → {', '.join(s['bins']) or '(none)'} | {got} |")
    pct = lambda a, b: f"{100 * a / b:.1f}%" if b else "–"
    print(f"Scenarios run: {len(results)} (HTTP errors: {errors}, demo answers: {demo})\n")
    print("| Group | Runs | Identification | Rule (given the AI's category) | End-to-end bin |\n|---|---|---|---|---|")
    for kind in ["all"] + sorted(k for k in by_kind if k != "all"):
        n, i, ru, e = by_kind[kind]
        print(f"| {kind} | {n} | {pct(i, n)} | {pct(ru, n)} | {pct(e, n)} |")
    if ms:
        q = statistics.quantiles(ms, n=20)
        print(f"\nLatency per text scan: median {statistics.median(ms) / 1000:.1f} s, 95th percentile {q[18] / 1000:.1f} s "
              f"(includes cache hits for repeated texts).\n")
    print("Misses (identification or end-to-end):\n\n| ID | Kind | Input | Expected | BinWise said |\n|---|---|---|---|---|")
    print("\n".join(misses) or "| – | – | – | – | – |")


if __name__ == "__main__":
    main(sys.argv[1])
