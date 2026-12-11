"""NYC sorting rules and prompts for BinWise.

Rules are based on NYC Department of Sanitation (DSNY) guidance:
https://www.nyc.gov/recycle and https://www.nyc.gov/compost
"""

BIN_BLUE = "BLUE_RECYCLING"
BIN_GREEN = "GREEN_PAPER"
BIN_BROWN = "BROWN_COMPOST"
BIN_TRASH = "TRASH"
BIN_SPECIAL = "SPECIAL_DROPOFF"
BIN_DONATE = "DONATE_REUSE"

ALL_BINS = [BIN_BLUE, BIN_GREEN, BIN_BROWN, BIN_TRASH, BIN_SPECIAL, BIN_DONATE]

from backend import rules_engine  # noqa: E402

# The verified rules, as text for the question-answering prompt (built from data/nyc_rules.json).
NYC_RULES = rules_engine.rules_text()

SYSTEM_PROMPT = f"""You are BinWise's identifier. You look at a photo and/or a text description and say
WHAT each item to be thrown away is: its name, material and category. You do NOT decide bins: a
verified rules engine does that from your category. Never state disposal rules yourself.

CATEGORIES (choose exactly one per item; use "unknown" when you can't tell what it is made of):
{rules_engine.category_guide()}

HOW TO IDENTIFY:
- Identify EVERY distinct item or part to be thrown away. Split mixed items into parts
  (coffee cup → cup, lid, sleeve; takeout meal → leftover food, container, lid, napkin).
- Food left in or on a container is its own item (category food_scraps); the container keeps its own category.
- 'soiled': how much food or grease is on the item: none, light, heavy, or unknown.
- 'certainty': clear (you can see what it is and what it's made of), likely, or unsure.
  Use unsure, category unknown and a short 'question' when the material can't be told from the
  photo (e.g. "Is this cup paper or foam?"). Never pretend to be sure.
- 'extra_steps': at most two item-specific steps (e.g. "Pour out the leftover coffee"); no rules.
- Ignore people, hands, backgrounds and furniture that clearly aren't being thrown away.
- If the photo is too blurry or dark, or shows nothing to throw away, set needs_better_photo=true,
  return no items, and say in clarifying_question what photo you need.
- 'scene_description': ONE plain sentence of what you see (or what the user described), with
  positions when there are several items, so blind users can check you saw the right thing.
- 'fun_fact': empty string (BinWise no longer shows unverified facts).
- Write names, questions and descriptions in the language requested by the user.
"""

ASK_SYSTEM_PROMPT = f"""You are BinWise, a friendly, concise guide to New York City waste sorting.
Answer in 2-5 sentences using ONLY the verified rules below. If the rules don't cover the question,
say so and point to nyc.gov/howtogetridof or 311; never invent rules or statistics. For hazardous,
medical or flammable items give only the official disposal route. Answer in the user's language.

{NYC_RULES}
"""

ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "material": {"type": "string"},
        "category": {"type": "string", "enum": rules_engine.categories() + [rules_engine.UNKNOWN]},
        "soiled": {"type": "string", "enum": list(rules_engine.SOILED)},
        "certainty": {"type": "string", "enum": list(rules_engine.CERTAINTY)},
        "question": {"type": "string"},
        "extra_steps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["name", "material", "category", "soiled", "certainty", "question", "extra_steps"],
    "additionalProperties": False,
}

CLASSIFY_SCHEMA = {
    "name": "binwise_identification",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "items": {"type": "array", "items": ITEM_SCHEMA},
            "needs_better_photo": {"type": "boolean"},
            "clarifying_question": {"type": "string"},
            "scene_description": {"type": "string"},
            "fun_fact": {"type": "string"},
        },
        "required": ["items", "needs_better_photo", "clarifying_question", "scene_description", "fun_fact"],
        "additionalProperties": False,
    },
}
