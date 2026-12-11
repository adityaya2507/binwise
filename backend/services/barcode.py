"""Barcode lookups in Open Food Facts (free, no key; data under the Open Database License).

Open Food Facts is written by volunteers, so its packaging data can be missing, incomplete or
wrong. BinWise keeps two things apart:
- what Open Food Facts lists (shown word for word, credited, never called verified), and
- what BinWise infers from it: a rule category for each packaging part, always marked as inferred
  ("likely"), so the verified rules engine decides the bin and the user can correct it.
When nothing can be inferred, the result asks for the material instead of guessing.
"""

from __future__ import annotations

import logging
import re

import httpx

from backend import rules_engine
from backend.services.limits import cache_get, cache_put

log = logging.getLogger("binwise.barcode")

OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{code}.json"
OFF_PRODUCT_PAGE = "https://world.openfoodfacts.org/product/{code}"
OFF_FIELDS = "code,product_name,brands,packaging,packaging_tags,packagings"
USER_AGENT = "BinWise/2.0 (https://github.com/adityaya2507/binwise)"  # Open Food Facts asks apps to identify themselves
TIMEOUT_SECONDS = 8
BARCODE_PATTERN = re.compile(r"^\d{8,14}$")
SOURCE = {"title": "Open Food Facts (volunteer-contributed product data, ODbL)", "url": "https://world.openfoodfacts.org"}
MAX_PARTS = 6

# Packaging words → BinWise rule categories. Order matters: the first match wins.
MATERIAL_GROUPS = [
    ("carton", re.compile(r"tetra|carton|brick|aseptic|gable", re.I)),
    ("glass", re.compile(r"glass|verre", re.I)),
    ("metal", re.compile(r"alumin|steel|\btin\b|metal|\bcan\b|canette", re.I)),
    ("foam", re.compile(r"polystyrene|styrofoam|\beps\b|\bps\b|foam", re.I)),
    ("paper", re.compile(r"cardboard|paperboard|carton-board|paper|kraft|corrugated", re.I)),
    ("plastic", re.compile(r"plastic|\bpet\b|pete|hdpe|ldpe|\bpp\b|polyprop|polyeth|\bpvc\b|polymer|\bpe\b", re.I)),
]
SOFT_SHAPES = re.compile(r"\bbag\b|film|wrap|wrapper|sachet|packet|sleeve|net\b", re.I)
TUBE_POUCH_SHAPES = re.compile(r"tube|pouch|doypack", re.I)
GLASS_OK_SHAPES = re.compile(r"bottle|jar", re.I)
RIGID_SHAPES = re.compile(r"bottle|jar|tub|pot\b|tray|lid|cap|cup|container|clamshell|box|jug|punnet|dispenser", re.I)
BOX_SHAPES = re.compile(r"box|case|carton|tray|sleeve", re.I)


def valid(code: str) -> bool:
    return bool(BARCODE_PATTERN.match(code or ""))


def _words(tag: str) -> str:
    """'en:pet-1-polyethylene-terephthalate' → 'pet 1 polyethylene terephthalate'."""
    return re.sub(r"^[a-z]{2}:", "", str(tag or "")).replace("-", " ").replace("_", " ").strip()


def infer_category(material: str, shape: str = "") -> str:
    """BinWise's inference of a rule category from a packaging material and shape; 'unknown' if unsure."""
    text = f"{material} {shape}"
    group = next((name for name, pattern in MATERIAL_GROUPS if pattern.search(material or text)), None)
    if group is None:
        group = next((name for name, pattern in MATERIAL_GROUPS if pattern.search(text)), None)
    if group == "carton":
        return "carton"
    if group == "glass":
        if GLASS_OK_SHAPES.search(text):
            return "glass_bottle_jar"
        return "glass_other" if shape else rules_engine.UNKNOWN  # a jar, or a drinking glass? Ask.
    if group == "metal":
        return "metal"
    if group == "foam":
        return "foam"
    if group == "paper":
        return "cardboard" if BOX_SHAPES.search(text) or "cardboard" in text.lower() else "paper"
    if group == "plastic":
        if TUBE_POUCH_SHAPES.search(text):
            return "plastic_tube_pouch"
        if SOFT_SHAPES.search(text) or re.search(r"film|ldpe", material, re.I):
            return "soft_plastic"
        if RIGID_SHAPES.search(text):
            return "rigid_plastic"
        return rules_engine.UNKNOWN  # plastic, but a bag or a bottle? Ask.
    return rules_engine.UNKNOWN


def _parts(product: dict) -> list[dict]:
    """Packaging parts as Open Food Facts lists them, most structured data first."""
    parts = []
    for p in product.get("packagings") or []:
        material, shape = _words(p.get("material")), _words(p.get("shape"))
        if material or shape:
            parts.append({"listed": " ".join(x for x in (shape, material and f"({material})") if x), "material": material, "shape": shape})
    if not parts:
        text = product.get("packaging") or ", ".join(_words(t) for t in product.get("packaging_tags") or [])
        for piece in re.split(r"[,;/]", text or ""):
            piece = piece.strip()
            if piece:
                parts.append({"listed": piece, "material": piece, "shape": ""})
    return parts[:MAX_PARTS]


def _fetch(code: str) -> dict | None:
    """The Open Food Facts product, or None if it isn't in the database. Raises on network errors."""
    with httpx.Client(timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get(OFF_URL.format(code=code), params={"fields": OFF_FIELDS})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    data = r.json()
    if data.get("status") != 1 or not data.get("product"):
        return None
    return data["product"]


def lookup(code: str) -> dict:
    key = f"barcode:{code}"
    cached = cache_get(key)
    if cached:
        return cached
    product = _fetch(code)
    page = OFF_PRODUCT_PAGE.format(code=code)
    if product is None:
        result = {"code": code, "found": False, "product_name": "", "brands": "", "packaging_listed": [], "items": [],
                  "source": SOURCE, "edit_url": page,
                  "message": "This barcode isn't in Open Food Facts. Take a photo of the packaging or describe it instead."}
    else:
        name = (product.get("product_name") or "").strip() or "This product"
        parts = _parts(product)
        items = []
        for part in parts:
            category = infer_category(part["material"], part["shape"])
            item = rules_engine.apply({
                "name": part["listed"][:1].upper() + part["listed"][1:], "material": part["material"], "category": category,
                "soiled": "none",
                "certainty": "likely" if category != rules_engine.UNKNOWN else "unsure",
                "question": "" if category != rules_engine.UNKNOWN else f"Open Food Facts lists \"{part['listed']}\". What is it made of?",
                "extra_steps": [],
            })
            item["inferred"] = True  # the category is BinWise's inference from volunteer data
            item["listed_as"] = part["listed"]
            items.append(item)
        message = "" if items else ("Open Food Facts has this product but no packaging details. Take a photo of the "
                                    "packaging or pick its material.")
        result = {"code": code, "found": True, "product_name": name, "brands": (product.get("brands") or "").strip(),
                  "packaging_listed": [p["listed"] for p in parts], "items": items, "source": SOURCE,
                  "edit_url": page, "message": message}
    cache_put(key, result)
    return result
