"""The daily quiz challenge, computed on the server exactly as frontend/js/quiz-engine.js does in the
browser (same seeded generator, same picks), so the server can check that a submitted result is
today's real challenge and score it against the verified rules itself. tests/test_quiz_daily.py
runs the JavaScript engine in Node and checks both pick the same items.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

GUIDE_PATH = Path(__file__).resolve().parent.parent / "frontend" / "data" / "guide.json"
ANSWER_BINS = ("BLUE_RECYCLING", "GREEN_PAPER", "BROWN_COMPOST", "TRASH", "SPECIAL_DROPOFF", "DONATE_REUSE")
DAILY_SIZE = 5

# Must match quiz-engine.js (BEGINNER_RULES and the keys of MISCONCEPTIONS); the parity test checks it.
BEGINNER_RULES = {"metal", "glass_bottle_jar", "rigid_plastic", "paper", "cardboard", "food_scraps", "yard_waste",
                  "electronics", "textiles", "hygiene"}
ADVANCED_RULES = {"carton", "paper_cup", "soft_plastic", "foam", "glass_other", "ice_cream_tub", "battery_alkaline",
                  "battery_rechargeable", "food_soiled_paper", "small_appliance", "plastic_tube_pouch", "wax_paper",
                  "tangler", "mattress", "rug"}


# ---- JavaScript integer arithmetic ----
def _u32(x: int) -> int:
    return x & 0xFFFFFFFF


def _i32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x >= 0x80000000 else x


def _imul(a: int, b: int) -> int:
    return _i32(_u32(a) * _u32(b))


def seeded_random(seed: int):
    """mulberry32, as in quiz-engine.js."""
    state = _u32(seed)

    def rnd() -> float:
        nonlocal state
        state = _u32(state + 0x6D2B79F5)
        t = _i32(state)
        t = _imul(t ^ (_u32(t) >> 15), t | 1)
        t = t ^ _i32(t + _imul(t ^ (_u32(t) >> 7), t | 61))
        return _u32(t ^ (_u32(t) >> 14)) / 4294967296

    return rnd


def hash_string(s: str) -> int:
    """FNV-1a over UTF-16 code units, as in quiz-engine.js."""
    data = s.encode("utf-16-le")
    h = 2166136261
    for i in range(0, len(data), 2):
        h = _imul(_i32(h) ^ int.from_bytes(data[i:i + 2], "little"), 16777619)
    return _u32(h)


def shuffle(items: list, rnd) -> list:
    a = list(items)
    for i in range(len(a) - 1, 0, -1):
        j = int(rnd() * (i + 1))
        a[i], a[j] = a[j], a[i]
    return a


def pick_varied(questions: list[dict], n: int, rnd) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    shuffled = shuffle(questions, rnd)
    for q in shuffled:
        if len(out) >= n:
            break
        if q["rule"] not in seen:
            seen.add(q["rule"])
            out.append(q)
    for q in shuffled:
        if len(out) >= n:
            break
        if not any(o is q for o in out):
            out.append(q)
    return shuffle(out, rnd)


@lru_cache(maxsize=1)
def questions() -> tuple[dict, ...]:
    guide = json.loads(GUIDE_PATH.read_text())
    out = []
    for item in guide["items"]:
        rule = item["rule"]
        if guide["rules"][rule]["bin"] not in ANSWER_BINS:
            continue
        level = "advanced" if rule in ADVANCED_RULES else "beginner" if rule in BEGINNER_RULES else "intermediate"
        out.append({"name": item["name"], "rule": rule, "level": level})
    return tuple(out)


def daily(day: str) -> list[dict]:
    """The challenge for a YYYY-MM-DD day (the player's local date)."""
    rnd = seeded_random(hash_string(f"binwise-daily-{day}"))
    qs = list(questions())
    tricky = pick_varied([q for q in qs if q["level"] == "advanced"], 2, rnd)
    rest = pick_varied([q for q in qs if not any(t["rule"] == q["rule"] for t in tricky)], DAILY_SIZE - len(tricky), rnd)
    return shuffle(tricky + rest, rnd)
