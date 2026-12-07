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
from backend.services import ai, limits, stats_store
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
        if not req.image.startswith("data:image/"):
            raise HTTPException(400, "Image must be a data:image/... URL.")
        if len(req.image) > MAX_IMAGE_CHARS:
            raise HTTPException(413, "Image too large.")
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
    return ai.ask(req.question.strip(), req.context, req.language)


@router.get("/stats")
def get_stats():
    return stats_store.get_stats()


@router.post("/stats")
def report_stats(req: ReportRequest, request: Request):
    limits.check_rate_limit(request, "stats", STATS_PER_MINUTE)
    return stats_store.record(req.bins)
