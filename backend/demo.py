"""Offline demo responses, used when no AI key is set or every AI route is unavailable.

This keeps the live demo alive even if the venue Wi-Fi or API credits die.
"""

from backend.rules import BIN_BLUE, BIN_GREEN, BIN_BROWN, BIN_TRASH, BIN_SPECIAL, BIN_DONATE


def _item(name, material, bin_, confidence, reason, prep_steps=None, common_mistake=""):
    return {
        "name": name,
        "material": material,
        "bin": bin_,
        "confidence": confidence,
        "reason": reason,
        "prep_steps": prep_steps or [],
        "common_mistake": common_mistake,
    }


DEMO_LIBRARY = {
    "coffee": [
        _item("Paper coffee cup", "plastic-lined paper", BIN_TRASH, 0.9,
              "The thin plastic lining means NYC can't recycle it as paper.",
              ["Pour out any leftover coffee"], "Putting it in the green paper bin."),
        _item("Plastic lid", "rigid plastic", BIN_BLUE, 0.85,
              "Rigid plastic goes in the blue bin.", ["Rinse off coffee"], ""),
        _item("Cardboard sleeve", "paper", BIN_GREEN, 0.9,
              "Clean, dry paper goes in the green bin.", [], "Leaving it on the cup so it ends up in trash."),
    ],
    "pizza": [
        _item("Pizza box (greasy bottom)", "food-soiled cardboard", BIN_BROWN, 0.85,
              "Greasy cardboard contaminates paper recycling but composts fine.",
              ["Tear off clean top half → green bin", "Greasy half → brown bin"],
              "Putting the whole greasy box in the green bin."),
    ],
    "bottle": [
        _item("Plastic water bottle", "rigid plastic (PET)", BIN_BLUE, 0.95,
              "Plastic bottles are blue-bin recycling.", ["Empty it", "Cap can stay on"],
              "Throwing it in the trash when a blue bin is right there."),
    ],
    "can": [
        _item("Aluminum can", "metal", BIN_BLUE, 0.97,
              "Metal cans go in the blue bin.", ["Empty and rinse"], ""),
    ],
    "banana": [
        _item("Banana peel", "food scrap", BIN_BROWN, 0.97,
              "All food scraps go in NYC's brown compost bin.", [], "Tossing it in the trash."),
    ],
    "styrofoam": [
        _item("Foam takeout container", "expanded polystyrene", BIN_TRASH, 0.92,
              "NYC does not recycle plastic foam.", ["Scrape leftover food into compost"],
              "Putting it in the blue bin because it 'looks like plastic'."),
    ],
    "bag": [
        _item("Plastic shopping bag", "plastic film", BIN_SPECIAL, 0.8,
              "Plastic bags jam sorting machines; bring clean ones to a store take-back bin.",
              ["Make sure it's clean and empty"], "Bagging recyclables in it or tossing it in blue."),
    ],
    "battery": [
        _item("Rechargeable lithium-ion battery", "battery", BIN_SPECIAL, 0.9,
              "Rechargeable batteries are a fire risk; stores that sell them must take them back.",
              ["Tape the terminals"], "Throwing it in trash or recycling."),
    ],
    "phone": [
        _item("Old phone", "electronics", BIN_SPECIAL, 0.95,
              "It's illegal to throw electronics in NYC trash; use e-waste drop-off.",
              ["Wipe your data first"], ""),
    ],
    "shirt": [
        _item("T-shirt", "textile", BIN_DONATE, 0.85,
              "Wearable clothes should be donated or dropped at a textile bin.", [], "Throwing clothes in trash."),
    ],
    "chip": [
        _item("Chip bag", "metallized plastic film", BIN_TRASH, 0.9,
              "Chip bags are mixed plastic film and aren't recyclable in NYC.", [],
              "Putting it in blue because it's shiny like foil."),
    ],
    "newspaper": [
        _item("Newspaper", "paper", BIN_GREEN, 0.97, "Clean paper goes in the green bin.", [], ""),
    ],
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
