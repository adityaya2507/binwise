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
# Any key you set is used. If one hits its limit (or is slow/down), BinWise automatically moves to the
# next route in the chain, then to offline demo answers. Gemini first because it has a free tier.
PROVIDER_GEMINI = "gemini"
PROVIDER_CLAUDE = "claude"
PROVIDER_OPENAI = "openai"


def _key_list(*names: str) -> list[str]:
    """Read one or more comma/space-separated keys from any of the given env vars, de-duplicated, in order."""
    keys: list[str] = []
    for name in names:
        for k in os.getenv(name, "").replace(",", " ").split():
            if k not in keys:
                keys.append(k)
    return keys


GEMINI_API_KEYS = _key_list("GEMINI_API_KEY", "GEMINI_API_KEYS")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")  # ~1s per scan on the free tier
# Google counts free-tier limits per model, so a second model is a real backup when the first is used up.
GEMINI_FALLBACK_MODELS = os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.6-flash").replace(",", " ").split()
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# Optional: "low" / "medium" / "high" thinking for Gemini. Empty = model default (fastest for Flash-Lite).
GEMINI_REASONING_EFFORT = os.getenv("GEMINI_REASONING_EFFORT", "")

ANTHROPIC_API_KEYS = _key_list("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEYS")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")
CLAUDE_MAX_TOKENS = 2048

OPENAI_API_KEYS = _key_list("OPENAI_API_KEY", "OPENAI_API_KEYS")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# How long a route rests after hitting a limit or failing, before it's tried again
RATE_LIMIT_COOLDOWN_SECONDS = int(os.getenv("RATE_LIMIT_COOLDOWN_SECONDS", "60"))
DAILY_QUOTA_COOLDOWN_SECONDS = int(os.getenv("DAILY_QUOTA_COOLDOWN_SECONDS", "3600"))
ERROR_COOLDOWN_SECONDS = 30


def _build_routes() -> list[tuple[str, str, str]]:
    """Ordered (provider, api_key, model) chain. AI_PROVIDER, if set, goes first."""
    gemini = [(PROVIDER_GEMINI, k, m) for m in [GEMINI_MODEL, *GEMINI_FALLBACK_MODELS] for k in GEMINI_API_KEYS]
    claude = [(PROVIDER_CLAUDE, k, CLAUDE_MODEL) for k in ANTHROPIC_API_KEYS]
    openai = [(PROVIDER_OPENAI, k, OPENAI_MODEL) for k in OPENAI_API_KEYS]
    groups = {PROVIDER_GEMINI: gemini, PROVIDER_CLAUDE: claude, PROVIDER_OPENAI: openai}
    first = os.getenv("AI_PROVIDER", "").strip().lower()
    order = [first] + [p for p in groups if p != first] if first in groups else list(groups)
    routes = []
    for p in order:
        for r in groups[p]:
            if r not in routes:
                routes.append(r)
    return routes


AI_ROUTES = [] if FORCE_DEMO_MODE else _build_routes()
AI_PROVIDER = AI_ROUTES[0][0] if AI_ROUTES else None
AI_MODEL = AI_ROUTES[0][2] if AI_ROUTES else "demo"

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
