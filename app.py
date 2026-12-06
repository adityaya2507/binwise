"""BinWise — snap a photo, learn the right NYC bin.

Run:  uvicorn app:app --reload --host 0.0.0.0 --port 8000
"""

import json
import logging
import os
import threading
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from demo import demo_answer, demo_classify
from rules import ALL_BINS, ASK_SYSTEM_PROMPT, CLASSIFY_SCHEMA, SYSTEM_PROMPT

load_dotenv()

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
STATS_FILE = BASE_DIR / "community_stats.json"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
FORCE_DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"

MAX_IMAGE_CHARS = 8_000_000          # ~6 MB base64; the frontend resizes well below this
MAX_TEXT_CHARS = 500
MAX_QUESTION_CHARS = 1000
MAX_CONTEXT_CHARS = 4000
MAX_ITEMS_PER_REPORT = 25
IMAGE_DETAIL = "low"                 # "low" is faster/cheaper and plenty for trash photos
CLASSIFY_TEMPERATURE = 0.2
ASK_TEMPERATURE = 0.4
DEFAULT_LANGUAGE = "English"
SUPPORTED_LANGUAGES = ["English", "Español", "中文", "हिन्दी", "Русский", "বাংলা", "Kreyòl ayisyen", "한국어", "Français", "العربية"]

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("binwise")

client = None
if OPENAI_API_KEY and not FORCE_DEMO_MODE:
    from openai import OpenAI
    client = OpenAI(api_key=OPENAI_API_KEY)

app = FastAPI(title="BinWise", version="1.0.0")

# ---------- community stats (tiny JSON store, fine for a hackathon) ----------
_stats_lock = threading.Lock()
EMPTY_STATS = {"total_items": 0, "scans": 0, "by_bin": {b: 0 for b in ALL_BINS}}


def _load_stats() -> dict:
    if STATS_FILE.exists():
        try:
            data = json.loads(STATS_FILE.read_text())
            for b in ALL_BINS:
                data.setdefault("by_bin", {}).setdefault(b, 0)
            return data
        except (json.JSONDecodeError, OSError):
            log.warning("Stats file unreadable, starting fresh")
    return json.loads(json.dumps(EMPTY_STATS))


def _save_stats(stats: dict) -> None:
    STATS_FILE.write_text(json.dumps(stats, indent=2))


# ---------- request models ----------
class ClassifyRequest(BaseModel):
    image: str | None = Field(default=None, description="data:image/...;base64,... URL")
    text: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    language: str = DEFAULT_LANGUAGE


class AskRequest(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_CHARS)
    context: str = Field(default="", max_length=MAX_CONTEXT_CHARS)
    language: str = DEFAULT_LANGUAGE


class ReportRequest(BaseModel):
    bins: list[str] = Field(max_length=MAX_ITEMS_PER_REPORT)


# ---------- helpers ----------
def _language(lang: str) -> str:
    return lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def _call_classifier(req: ClassifyRequest) -> dict:
    user_content = []
    instruction = f"Respond in {_language(req.language)}. "
    if req.text:
        instruction += f"The user describes the item(s) as: \"{req.text}\". "
    if req.image:
        instruction += "Sort every disposable item in this photo."
    else:
        instruction += "Sort the described item(s)."
    user_content.append({"type": "text", "text": instruction})
    if req.image:
        user_content.append({"type": "image_url", "image_url": {"url": req.image, "detail": IMAGE_DETAIL}})

    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        temperature=CLASSIFY_TEMPERATURE,
        response_format={"type": "json_schema", "json_schema": CLASSIFY_SCHEMA},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    result = json.loads(response.choices[0].message.content)
    result["demo"] = False
    return result


# ---------- routes ----------
@app.get("/api/health")
def health():
    return {"ok": True, "demo_mode": client is None, "model": OPENAI_MODEL, "languages": SUPPORTED_LANGUAGES}


@app.post("/api/classify")
def classify(req: ClassifyRequest):
    if not req.image and not (req.text and req.text.strip()):
        raise HTTPException(400, "Send a photo or describe the item.")
    if req.image:
        if not req.image.startswith("data:image/"):
            raise HTTPException(400, "Image must be a data:image/... URL.")
        if len(req.image) > MAX_IMAGE_CHARS:
            raise HTTPException(413, "Image too large.")

    if client is None:
        return demo_classify(req.text, bool(req.image))
    try:
        return _call_classifier(req)
    except Exception as exc:  # keep the demo alive no matter what
        log.exception("OpenAI classify failed, falling back to demo: %s", exc)
        result = demo_classify(req.text, bool(req.image))
        result["fallback_reason"] = "AI service unavailable — showing demo answer."
        return result


@app.post("/api/ask")
def ask(req: AskRequest):
    if not req.question.strip():
        raise HTTPException(400, "Ask a question.")
    if client is None:
        return {"answer": demo_answer(req.question), "demo": True}
    try:
        messages = [{"role": "system", "content": ASK_SYSTEM_PROMPT}]
        if req.context:
            messages.append({"role": "system", "content": f"Items the user just scanned: {req.context}"})
        messages.append({"role": "user", "content": f"(Answer in {_language(req.language)}) {req.question}"})
        response = client.chat.completions.create(
            model=OPENAI_MODEL, temperature=ASK_TEMPERATURE, messages=messages
        )
        return {"answer": response.choices[0].message.content.strip(), "demo": False}
    except Exception as exc:
        log.exception("OpenAI ask failed: %s", exc)
        return {"answer": demo_answer(req.question), "demo": True}


@app.get("/api/stats")
def get_stats():
    with _stats_lock:
        return _load_stats()


@app.post("/api/stats")
def report_stats(req: ReportRequest):
    with _stats_lock:
        stats = _load_stats()
        valid = [b for b in req.bins if b in ALL_BINS]
        stats["scans"] += 1
        stats["total_items"] += len(valid)
        for b in valid:
            stats["by_bin"][b] += 1
        _save_stats(stats)
        return stats


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
