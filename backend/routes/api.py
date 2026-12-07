"""JSON API routes."""

from fastapi import APIRouter, HTTPException

from backend.config import AI_MODEL, AI_PROVIDER, MAX_IMAGE_CHARS, SUPPORTED_LANGUAGES
from backend.schemas import AskRequest, ClassifyRequest, ReportRequest
from backend.services import ai, stats_store

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {
        "ok": True,
        "demo_mode": ai.is_demo_mode(),
        "provider": AI_PROVIDER or "demo",
        "model": AI_MODEL,
        "languages": list(SUPPORTED_LANGUAGES),
    }


@router.post("/classify")
def classify(req: ClassifyRequest):
    text = (req.text or "").strip() or None
    if not req.image and not text:
        raise HTTPException(400, "Send a photo or describe the item.")
    if req.image:
        if not req.image.startswith("data:image/"):
            raise HTTPException(400, "Image must be a data:image/... URL.")
        if len(req.image) > MAX_IMAGE_CHARS:
            raise HTTPException(413, "Image too large.")
    return ai.classify(req.image, text, req.language)


@router.post("/ask")
def ask(req: AskRequest):
    if not req.question.strip():
        raise HTTPException(400, "Ask a question.")
    return ai.ask(req.question.strip(), req.context, req.language)


@router.get("/stats")
def get_stats():
    return stats_store.get_stats()


@router.post("/stats")
def report_stats(req: ReportRequest):
    return stats_store.record(req.bins)
