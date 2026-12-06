"""App-wide settings, loaded once from environment variables (.env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
STATS_FILE = ROOT_DIR / "community_stats.json"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
FORCE_DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"

MAX_IMAGE_CHARS = 8_000_000      # ~6 MB base64; the frontend resizes far below this
MAX_TEXT_CHARS = 500
MAX_QUESTION_CHARS = 1000
MAX_CONTEXT_CHARS = 4000
MAX_ITEMS_PER_REPORT = 25
IMAGE_DETAIL = "low"             # fast + cheap, plenty for trash photos
CLASSIFY_TEMPERATURE = 0.2
ASK_TEMPERATURE = 0.4

DEFAULT_LANGUAGE = "en"
# code -> English name the model understands. Covers NYC's most spoken languages (+ Marathi).
SUPPORTED_LANGUAGES = {
    "en": "English",
    "es": "Spanish",
    "zh": "Simplified Chinese",
    "ru": "Russian",
    "bn": "Bengali",
    "ht": "Haitian Creole",
    "ko": "Korean",
    "ar": "Arabic",
    "fr": "French",
    "hi": "Hindi",
    "mr": "Marathi",
}


def language_name(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES[DEFAULT_LANGUAGE])
