"""Offline demo responses, used when no AI key is set or every AI route is unavailable.

This keeps the live demo alive even if the venue Wi-Fi or API credits die.
"""

from backend import rules_engine


def _item(name, material, category, soiled="none", certainty="clear", extra_steps=None):
    """What the AI would identify; the rules engine decides the bin."""
    return {"name": name, "material": material, "category": category, "soiled": soiled,
            "certainty": certainty, "extra_steps": extra_steps or []}


DEMO_LIBRARY = {
    "coffee": [
        _item("Paper coffee cup", "paper", "paper_cup", extra_steps=["Pour out any leftover coffee"]),
        _item("Plastic lid", "rigid plastic", "rigid_plastic"),
        _item("Cardboard sleeve", "paper", "paper"),
    ],
    "pizza": [_item("Pizza box (greasy bottom)", "cardboard", "cardboard", soiled="heavy")],
    "bottle": [_item("Plastic water bottle", "rigid plastic", "rigid_plastic")],
    "can": [_item("Aluminum can", "metal", "metal")],
    "banana": [_item("Banana peel", "food", "food_scraps")],
    "styrofoam": [_item("Foam takeout container", "plastic foam", "foam", extra_steps=["Scrape leftover food into compost"])],
    "bag": [_item("Plastic shopping bag", "plastic film", "soft_plastic")],
    "battery": [_item("Rechargeable lithium-ion battery", "battery", "battery_rechargeable")],
    "phone": [_item("Old phone", "electronics", "electronics")],
    "shirt": [_item("T-shirt", "textile", "textiles")],
    "chip": [_item("Chip bag", "plastic film", "soft_plastic")],
    "newspaper": [_item("Newspaper", "paper", "paper")],
}

DEFAULT_IMAGE_DEMO = "coffee"

DEMO_FUN_FACT = "NYC's curbside composting is mandatory for all residents, and brown bin compost is picked up on recycling day."


def demo_classify(text: str | None, has_image: bool) -> dict:
    query = (text or "").lower()
    items = []
    for keyword, entries in DEMO_LIBRARY.items():
        if keyword in query:
            items.extend(entries)
    if not items and has_image:
        items = list(DEMO_LIBRARY[DEFAULT_IMAGE_DEMO])
    items = [rules_engine.apply(dict(i)) for i in items]
    if not items:
        return {
            "items": [],
            "needs_better_photo": not has_image,
            "clarifying_question": "Demo mode only knows a few items (coffee, pizza, bottle, can, banana, "
                                   "styrofoam, bag, battery, phone, shirt, chip, newspaper). Add an API key for everything.",
            "scene_description": "",
            "fun_fact": DEMO_FUN_FACT,
            "demo": True,
        }
    return {
        "scene_description": "Demo answer: " + ", ".join(i["name"] for i in items) + ".",
        "items": items,
        "needs_better_photo": False,
        "clarifying_question": "",
        "fun_fact": DEMO_FUN_FACT,
        "demo": True,
    }


def demo_answer(question: str) -> str:
    return ("Demo mode is on, so I can't answer free-form questions. Quick rule of thumb in NYC: "
            "blue = metal, glass, rigid plastic & cartons; green = clean paper & cardboard; "
            "brown = food scraps & food-soiled paper; electronics never go in the trash.")
