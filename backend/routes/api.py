"""JSON API routes."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session


from backend.config import (
    AI_MODEL,
    AI_PROVIDER,
    ASK_PER_MINUTE,
    CLASSIFY_PER_MINUTE,
    MAX_HISTORY_PER_USER,
    MAX_IMAGE_CHARS,
    STATS_PER_MINUTE,
    SUPPORTED_LANGUAGES,
)
from backend.db import Scan, User, get_db
from backend.schemas import AskRequest, ClassifyRequest, ReportRequest
from backend import rules_engine
from backend.services import image_check, ai, barcode, limits, stats_store
from backend.services.auth import optional_user

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {
        "ok": True,
        "demo_mode": ai.is_demo_mode(),
        "provider": AI_PROVIDER or "demo",
        "model": AI_MODEL,
        "languages": list(SUPPORTED_LANGUAGES),
        **limits.daily_usage(),
        "ai_routes": ai.routes_status(),
    }


def _save_scan(db: Session, user: User, text: str | None, had_photo: bool, language: str, items: list) -> None:
    db.add(Scan(user_id=user.id, query_text=text, had_photo=had_photo, language=language, items=items))
    db.commit()
    # keep each user's history bounded
    old_ids = db.scalars(select(Scan.id).where(Scan.user_id == user.id)
                         .order_by(Scan.id.desc()).offset(MAX_HISTORY_PER_USER)).all()
    if old_ids:
        for scan in db.scalars(select(Scan).where(Scan.id.in_(old_ids))):
            db.delete(scan)
        db.commit()


@router.post("/classify")
def classify(req: ClassifyRequest, request: Request,
             user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "classify", CLASSIFY_PER_MINUTE)
    text = (req.text or "").strip() or None
    if not req.image and not text:
        raise HTTPException(400, "Send a photo or describe the item.")
    if req.image:
        if len(req.image) > MAX_IMAGE_CHARS:
            raise HTTPException(413, "Image too large.")
        if not image_check.is_photo(req.image):
            raise HTTPException(400, "That doesn't look like a JPEG, PNG or WebP photo.")
    result = dict(ai.classify(req.image, text, req.language))  # copy: never mutate cached answers
    if user and req.save and result.get("items"):
        _save_scan(db, user, text, bool(req.image), req.language, result["items"])
        result["saved"] = True
    return result


@router.post("/ask")
def ask(req: AskRequest, request: Request):
    limits.check_rate_limit(request, "ask", ASK_PER_MINUTE)
    if not req.question.strip():
        raise HTTPException(400, "Ask a question.")
    return ai.ask(req.question.strip(), req.context, req.language, req.lat, req.lng)


@router.get("/stats")
def get_stats():
    return stats_store.get_stats()


@router.post("/stats")
def report_stats(req: ReportRequest, request: Request):
    limits.check_rate_limit(request, "stats", STATS_PER_MINUTE)
    return stats_store.record(req.bins)


@router.get("/rules")
def get_rules():
    """Every verified rule (for the guide and the material picker), with sources and check dates."""
    data = rules_engine.load()
    return {"version": data["version"], "jurisdiction": data["jurisdiction"],
            "rules": [rules_engine.rule_card(key) | {"examples": rule["examples"]} for key, rule in data["rules"].items()]}


@router.post("/decide")
def decide(body: dict, request: Request):
    """The rider corrected or confirmed what an item is: the verified rules decide again (no AI call)."""
    limits.check_rate_limit(request, "decide", CLASSIFY_PER_MINUTE * 4)
    category = str(body.get("category") or "")[:40]
    if category not in rules_engine.categories():
        raise HTTPException(400, "Unknown category.")
    item = {"name": str(body.get("name") or "Item")[:80], "material": str(body.get("material") or "")[:80],
            "category": category, "soiled": str(body.get("soiled") or "none"), "certainty": "clear"}
    return rules_engine.apply(item) | {"corrected": True}


@router.get("/barcode/{code}")
def barcode_lookup(code: str, request: Request):
    """Product and packaging from Open Food Facts; BinWise's inferred categories go through the verified rules."""
    limits.check_rate_limit(request, "barcode", CLASSIFY_PER_MINUTE * 2)
    code = code.strip()
    if not barcode.valid(code):
        raise HTTPException(400, "A barcode is 8 to 14 digits.")
    try:
        return barcode.lookup(code)
    except Exception:  # noqa: BLE001 — network or upstream error: say so, don't guess
        raise HTTPException(502, "Open Food Facts didn't answer. Try again, or take a photo of the packaging instead.")
