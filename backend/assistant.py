"""The grounded assistant: answers questions from the verified rules and NYC's location data.

Order of answering:
1. A question about pickup days uses the official DSNY collection data for the user's saved
   location (or asks for one). It never guesses a schedule.
2. A question about an item found in the offline guide is answered straight from that item's
   verified rule (bin, steps, source, check date), with nearby drop-off sites from NYC Open Data
   when the question asks where. No AI call.
3. A dangerous item the guide doesn't know gets only the official guidance links.
4. Anything else goes to the AI with the verified rules as its only reference; the AI must name
   the rules it used. If it names none, the answer is marked uncertain and points to official help.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from backend import rules_engine

GUIDE_PATH = Path(__file__).resolve().parent.parent / "frontend" / "data" / "guide.json"
MAX_RULES_IN_ANSWER = 3
NEARBY_SITES = 3
COORD_DECIMALS = 3  # ~100 m: enough for "nearest", without keeping an exact location

BIN_NAMES = {
    "BLUE_RECYCLING": "the blue bin (metal, glass, plastic and cartons)",
    "GREEN_PAPER": "the green bin (paper and cardboard)",
    "BROWN_COMPOST": "the brown bin (compost)",
    "TRASH": "the trash",
    "SPECIAL_DROPOFF": "a special drop-off (never the trash or recycling)",
    "DONATE_REUSE": "donation or reuse",
}

# Which kind of drop-off site serves each rule (sites come from NYC Open Data, see local_data).
SITE_TYPE_FOR_RULE = {
    "food_scraps": "food_scraps", "food_soiled_paper": "food_scraps", "yard_waste": "food_scraps",
    "electronics": "electronics", "textiles": "textiles",
    "battery_rechargeable": "special_waste", "car_battery": "special_waste", "paint": "special_waste",
    "hazardous": "special_waste",
}
SAFETY_RULES = {"hazardous", "medication", "sharps_medical", "paint", "car_battery", "battery_rechargeable",
                "large_appliance_refrigerant"}

STOPWORDS = set((
    "a an the my our your this that these those is are be it its of for to in on at with can could should "
    "would do does did i we you how where what which when who whats wheres recycle recycled recycling "
    "recyclable dispose disposal throw away out put go goes get rid nyc new york city please old used empty "
    "bin bins into nearest closest near me nearby around here drop off dropoff donate donation donating "
    "centre center centers centres place places location locations site sites take bring leave thing stuff "
    "about way best right correct properly safely safe there any some or and if so compost composted composting "
    "compostable waste e ewaste item items"
).split())

SCHEDULE_PATTERN = re.compile(
    r"\b(pick ?ups?|collection|collected|schedule|garbage day|trash day|recycling day|compost day|bulk day)\b", re.I)
WHEN_PATTERN = re.compile(r"\b(when|what day|which day|next|days?)\b", re.I)
WHERE_PATTERN = re.compile(r"\b(where|nearest|closest|near me|nearby|drop[- ]?off|donat\w*)\b", re.I)
DANGER_PATTERN = re.compile(
    r"\b(needles?|syringes?|sharps|lancets?|pills?|medications?|medicines?|drugs?|propane|gasoline|gas can|"
    r"kerosene|motor oil|antifreeze|pesticides?|poison|bleach|chemicals?|solvents?|mercury|thermometers?|"
    r"fireworks?|ammunition|ammo|bullets?|explosives?|flares?|asbestos|acid|fuel|lighter fluid|pool chemicals)\b",
    re.I)
STREAMS = {"compost": re.compile(r"\b(compost|organics?|food scraps?|brown)\b", re.I),
           "recycling": re.compile(r"\b(recycl\w*|blue|green|paper)\b", re.I),
           "bulk": re.compile(r"\b(bulk|furniture|mattress)\b", re.I),
           "trash": re.compile(r"\b(trash|garbage|refuse)\b", re.I)}

SCHEDULE_SOURCE = {"title": "DSNY collection frequencies (official DSNY map data)",
                   "url": "https://services.arcgis.com/uKN48PkxmWiqJM9q/ArcGIS/rest/services/DSNY_Frequencies_OFFICIAL/FeatureServer/0",
                   "verified": None}
SITES_SOURCE = {"title": "NYC Open Data: DSNY drop-off sites", "url": "https://opendata.cityofnewyork.us/",
                "verified": None}
HOWTO = "howto"
SAFE = "safe"


# ---------- guide search (a Python twin of frontend/js/guide-search.js, simpler) ----------
def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower().replace("'", "").replace("’", "")).strip()


def stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and re.search(r"(ches|shes|xes|sses)$", word):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def query_words(text: str) -> list[str]:
    return [stem(w) for w in normalize(text).split() if w not in STOPWORDS]


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _word_score(word: str, item_words: list[str]) -> int:
    best = 0
    typos = 2 if len(word) >= 8 else 1 if len(word) >= 4 else 0
    for w in item_words:
        if w == word:
            return 3
        if len(word) >= 3 and w.startswith(word):
            best = max(best, 2)
        elif best < 1 and typos and abs(len(w) - len(word)) <= typos and edit_distance(word, w) <= typos:
            best = 1
    return best


@lru_cache(maxsize=1)
def guide() -> dict:
    data = json.loads(GUIDE_PATH.read_text())
    for item in data["items"]:
        item["_name"] = [stem(w) for w in normalize(item["name"]).split()]
        item["_alias"] = [stem(w) for w in normalize(item["aliases"]).split()]
    return data


def match_items(question: str) -> list[dict]:
    """Guide items that match EVERY meaningful word of the question, best first (each with its _score)."""
    words = query_words(question)
    if not words:
        return []
    full = " ".join(words)
    scored = []
    for item in guide()["items"]:
        scores = [max(_word_score(w, item["_name"]) * 1.2, _word_score(w, item["_alias"])) for w in words]
        if min(scores) <= 0:
            continue
        score = sum(scores) + (3 if full in " ".join(item["_name"]) else 0)
        scored.append((score, item["name"], item))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [{**s[2], "_score": s[0]} for s in scored]


# ---------- answers ----------
def _source(rule_id: str) -> dict:
    card = rules_engine.rule_card(rule_id)
    return {"title": card["source_title"], "url": card["source_url"], "verified": card["verified"]}


def _official(key: str) -> dict:
    src = rules_engine.load()["sources"][key]
    return {"title": src["title"], "url": src["url"], "verified": None}


def _rule_sentence(item_name: str, rule_id: str, with_steps: bool = True) -> str:
    card = rules_engine.rule_card(rule_id)
    text = f"{item_name}: {BIN_NAMES.get(card['bin'], card['bin'])}. {card['method']}"
    if with_steps and card["prep"]:
        text += " " + " ".join(card["prep"])
    return text


def _empty(answer: str, kind: str) -> dict:
    return {"answer": answer, "kind": kind, "grounded": False, "uncertain": False, "safety": False, "rules": [],
            "sources": [], "sites": [], "site_type": None, "action": None, "demo": False}


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), COORD_DECIMALS)


def schedule_answer(question: str, lat: float | None, lng: float | None, local_data) -> dict:
    stream = next((name for name, pattern in STREAMS.items() if pattern.search(question)), None)
    if lat is None or lng is None or not local_data.in_nyc(lat, lng):
        out = _empty("Pickup days depend on your address. Set your address in Near me and BinWise will show "
                     "DSNY's official schedule for it (BinWise never guesses a schedule).", "schedule")
        out.update(action="open_local", uncertain=True, sources=[SCHEDULE_SOURCE])
        return out
    try:
        sched = local_data.get_schedule(lat, lng)
    except Exception:  # noqa: BLE001 — the city's service is down: say so, don't guess
        sched = None
        failed = True
    else:
        failed = False
    if not sched:
        reason = "NYC's open data service didn't answer" if failed else "DSNY's data has no schedule for that spot"
        out = _empty(f"{reason}, so BinWise can't tell you the pickup day. Check nyc.gov or call 311.", "schedule")
        out.update(uncertain=True, sources=[SCHEDULE_SOURCE])
        return out
    labels = {"trash": "Trash", "recycling": "Recycling", "compost": "Compost", "bulk": "Bulk items"}
    wanted = [stream] if stream else ["trash", "recycling", "compost"]
    parts = []
    for key in wanted:
        value = sched.get(key)
        parts.append(f"{labels[key]}: {value}" if value else f"{labels[key]}: not listed in DSNY's data")
    out = _empty("DSNY's schedule for your saved location: " + "; ".join(parts) +
                 ". Near me shows the next dates and can add calendar reminders. Holidays can shift pickup.", "schedule")
    out.update(grounded=True, action="open_local", sources=[SCHEDULE_SOURCE],
               uncertain=any(not sched.get(k) for k in wanted))
    return out


def _nearby(site_type: str, lat: float | None, lng: float | None, local_data) -> tuple[list, str]:
    if lat is None or lng is None or not local_data.in_nyc(lat, lng):
        return [], "Set your location in Near me to see the nearest sites."
    try:
        sites = local_data.nearest(site_type, lat, lng, NEARBY_SITES)
    except Exception:  # noqa: BLE001
        return [], "NYC's drop-off data didn't load right now; try Near me in a minute."
    keep = ("name", "address", "miles", "hours", "website")
    return [{k: s.get(k, "") for k in keep} for s in sites], ""


def rule_answer(question: str, matches: list[dict], lat, lng, local_data) -> dict:
    """Answer from the verified rules of the matched guide items."""
    top = matches[0]
    # One clear answer when the best match beats the rest or they share its rule; otherwise it depends.
    tied = [m for m in matches if m["_score"] >= top["_score"]]
    if len({m["rule"] for m in tied}) == 1:
        chosen = [top["rule"]]
        text = _rule_sentence(top["name"], top["rule"])
        if top.get("note"):
            text += f" {top['note']}"
    else:
        rule_ids = list(dict.fromkeys(m["rule"] for m in tied))
        chosen = rule_ids[:MAX_RULES_IN_ANSWER]
        text = "It depends on which kind: " + " ".join(
            _rule_sentence(rules_engine.rule_card(r)["title"], r, with_steps=False) for r in chosen)
    out = _empty(text, "rule")
    out.update(grounded=True, rules=chosen, sources=_dedupe([_source(r) for r in chosen]),
               safety=any(r in SAFETY_RULES for r in chosen),
               uncertain=any(rules_engine.rule_card(r)["verified"] is None for r in chosen))
    site_types = [SITE_TYPE_FOR_RULE[r] for r in chosen if r in SITE_TYPE_FOR_RULE]
    if site_types:
        out["site_type"] = site_types[0]
        if WHERE_PATTERN.search(question):
            out["sites"], note = _nearby(site_types[0], _round(lat), _round(lng), local_data)
            if out["sites"]:
                out["answer"] += " Nearest sites (from NYC Open Data; hours change, so check before you go) are listed below."
                out["sources"].append(SITES_SOURCE)
            elif note:
                out["answer"] += f" {note}"
            out["action"] = "open_local"
    return out


def danger_answer() -> dict:
    out = _empty("This may be dangerous, and BinWise has no verified rule for it, so it won't guess. Follow "
                 "DSNY's official guidance: bring harmful products to a SAFE Disposal event or a Special Waste "
                 "Drop-Off site, check How to Get Rid Of, or call 311.", "danger")
    out.update(safety=True, uncertain=True, sources=[_official(SAFE), _official(HOWTO)])
    return out


def not_covered(extra: str = "") -> dict:
    out = _empty((extra + " " if extra else "") + "BinWise's verified rules don't cover that. Check DSNY's How to "
                 "Get Rid Of tool or call 311.", "not_covered")
    out.update(uncertain=True, sources=[_official(HOWTO)])
    return out


def _dedupe(sources: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sources:
        if s["url"] not in seen:
            seen.add(s["url"])
            out.append(s)
    return out


# ---------- AI fallback ----------
def ai_prompt() -> str:
    data = rules_engine.load()
    lines = []
    for key, rule in data["rules"].items():
        exceptions = f" Exceptions: {' '.join(rule['exceptions'])}" if rule["exceptions"] else ""
        lines.append(f"[{key}] {rule['title']} ({rule['examples']}) → {rule['bin']}. {rule['method']}{exceptions}")
    rules = "\n".join(lines)
    return f"""You are BinWise, a concise guide to New York City waste sorting.
Answer in 2-4 sentences using ONLY the verified rules below. Never invent rules, statistics, places,
opening hours or collection days. If the rules don't cover the question, say so and point to
nyc.gov/howtogetridof or 311. For hazardous, medical or flammable items give only the official route.
On the LAST line write "RULES:" followed by the ids in brackets of the rules you used, comma separated,
or "RULES: none" if no rule covers it.

{rules}
"""


RULES_LINE = re.compile(r"^\s*RULES:\s*(.*)$", re.I | re.M)


def parse_ai_answer(text: str) -> tuple[str, list[str]]:
    """Split the AI's answer from its RULES: line; keep only real rule ids."""
    match = None
    for match in RULES_LINE.finditer(text):
        pass
    if not match:
        return text.strip(), []
    answer = (text[: match.start()] + text[match.end():]).strip()
    known = set(rules_engine.categories())
    ids = [i.strip(" []") for i in match.group(1).split(",")]
    return answer, [i for i in ids if i in known]


def translate_prompt(language_name: str) -> str:
    return (f"Translate the user's text into {language_name}. Keep every fact, add nothing, remove nothing. "
            "Return only the translation.")
