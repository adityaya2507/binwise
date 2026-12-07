"""App-wide settings, loaded once from environment variables (.env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
STATS_FILE = ROOT_DIR / "community_stats.json"

FORCE_DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"

# ---------- AI providers ----------
# Set ONE key. Gemini has a free tier, so it's the default when its key is present.
PROVIDER_GEMINI = "gemini"
PROVIDER_CLAUDE = "claude"
PROVIDER_OPENAI = "openai"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")  # ~1s per scan on the free tier
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# Optional: "low" / "medium" / "high" thinking for Gemini. Empty = model default (fastest for Flash-Lite).
GEMINI_REASONING_EFFORT = os.getenv("GEMINI_REASONING_EFFORT", "")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")
CLAUDE_MAX_TOKENS = 2048

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def _pick_provider() -> str | None:
    forced = os.getenv("AI_PROVIDER", "").strip().lower()
    keys = {PROVIDER_GEMINI: GEMINI_API_KEY, PROVIDER_CLAUDE: ANTHROPIC_API_KEY, PROVIDER_OPENAI: OPENAI_API_KEY}
    if forced in keys and keys[forced]:
        return forced
    for name, key in keys.items():
        if key:
            return name
    return None


AI_PROVIDER = None if FORCE_DEMO_MODE else _pick_provider()
AI_MODEL = {PROVIDER_GEMINI: GEMINI_MODEL, PROVIDER_CLAUDE: CLAUDE_MODEL, PROVIDER_OPENAI: OPENAI_MODEL}.get(AI_PROVIDER, "demo")

MAX_IMAGE_CHARS = 8_000_000      # ~6 MB base64; the frontend resizes far below this
MAX_TEXT_CHARS = 500
MAX_QUESTION_CHARS = 1000
MAX_CONTEXT_CHARS = 4000
MAX_ITEMS_PER_REPORT = 25
IMAGE_DETAIL = "low"             # fast + cheap, plenty for trash photos
CLASSIFY_TEMPERATURE = 0.2
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "20"))  # never leave a user staring at a spinner
AI_MAX_RETRIES = 1
ASK_TEMPERATURE = 0.4

# ---------- accounts + saved history ----------
# Local default: a SQLite file. On Render: the free Postgres database from render.yaml.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT_DIR / 'binwise.db'}")
SESSION_COOKIE = "binwise_session"
SESSION_DAYS = 30
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "auto").lower()   # auto = secure when served over HTTPS
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_EMAIL_LENGTH = 254
HISTORY_PAGE_SIZE = 50
MAX_HISTORY_PER_USER = 1000
LOCAL_PER_MINUTE = 30                                          # map / schedule lookups per person
AUTH_PER_MINUTE = 10                                          # sign-in / sign-up attempts per person
HISTORY_PER_MINUTE = 60

# ---------- teams / leaderboard ----------
PRESET_TEAMS = [
    "Brittany Hall", "Founders Hall", "Lipton Hall", "Rubin Hall", "Third North", "University Hall",
    "Weinstein Hall", "Othmer Hall", "Clark Street", "Gramercy Green", "Lafayette Hall", "Palladium Hall",
    "Carlyle Court", "Coral Towers", "Alumni Hall", "Broome Street", "Off-campus",
]
MIN_TEAM_CHARS = 3
MAX_TEAM_CHARS = 40
LEADERBOARD_SIZE = 20
INSIGHTS_DAYS = 30
TOP_ITEMS = 8

# ---------- public-traffic protection ----------
CLASSIFY_PER_MINUTE = int(os.getenv("CLASSIFY_PER_MINUTE", "10"))   # per person
ASK_PER_MINUTE = int(os.getenv("ASK_PER_MINUTE", "15"))             # per person
STATS_PER_MINUTE = 30                                               # per person
DAILY_AI_LIMIT = int(os.getenv("DAILY_AI_LIMIT", "1000"))           # whole server; then demo answers
CACHE_MAX_ENTRIES = 2000
CACHE_TTL_SECONDS = 7 * 24 * 60 * 60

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
