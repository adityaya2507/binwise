"""Protects the free AI quota when the app is public.

- Per-person rate limit (by IP, sliding one-minute window)
- Daily cap on real AI calls for the whole server (after that: offline demo answers)
- Answer cache so repeated questions ("pizza box") cost one AI call, not hundreds

All in memory: perfect for one server. Use Redis if you ever run several.
"""

import hashlib
import threading
import time
from collections import OrderedDict, defaultdict, deque
from datetime import date

from fastapi import HTTPException, Request

from backend.config import CACHE_MAX_ENTRIES, CACHE_TTL_SECONDS, DAILY_AI_LIMIT

WINDOW_SECONDS = 60
RATE_LIMIT_MESSAGE = "You're going a bit fast — wait a few seconds and try again."

_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)
_cache: "OrderedDict[str, tuple[float, dict]]" = OrderedDict()
_daily = {"day": date.today(), "count": 0}


def client_ip(request: Request) -> str:
    """The visitor's IP for rate limits.

    Render sits behind Cloudflare, which sets CF-Connecting-IP itself (a client can't fake it). Render does
    NOT strip a client-supplied X-Forwarded-For (it only appends), so its first entry can be forged; when
    there is no Cloudflare header we use the entry Render's edge appended, i.e. the second from the right
    (the rightmost is Cloudflare's own address), or the only entry if there is just one.
    """
    cf = request.headers.get("cf-connecting-ip", "").strip()
    if cf:
        return cf
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(forwarded) >= 2:
        return forwarded[-2]
    if forwarded:
        return forwarded[0]
    return request.client.host if request.client else "unknown"


def check_rate_limit(request: Request, bucket: str, per_minute: int) -> None:
    key = f"{bucket}:{client_ip(request)}"
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > WINDOW_SECONDS:
            q.popleft()
        if len(q) >= per_minute:
            retry = int(WINDOW_SECONDS - (now - q[0])) + 1
            raise HTTPException(429, RATE_LIMIT_MESSAGE, headers={"Retry-After": str(retry)})
        q.append(now)
        if len(_hits) > 10_000:  # forget idle visitors so memory stays small
            for k in [k for k, v in _hits.items() if not v][:5_000]:
                del _hits[k]


def take_daily_ai_call() -> bool:
    """True if we may spend one more real AI call today."""
    with _lock:
        today = date.today()
        if _daily["day"] != today:
            _daily.update(day=today, count=0)
        if _daily["count"] >= DAILY_AI_LIMIT:
            return False
        _daily["count"] += 1
        return True


def daily_usage() -> dict:
    with _lock:
        return {"used_today": _daily["count"], "daily_limit": DAILY_AI_LIMIT}


def cache_key(*parts: str | None) -> str:
    raw = "\x1f".join((p or "").strip().lower() for p in parts)
    return hashlib.sha256(raw.encode()).hexdigest()


def cache_get(key: str) -> dict | None:
    with _lock:
        hit = _cache.get(key)
        if not hit:
            return None
        stored_at, value = hit
        if time.time() - stored_at > CACHE_TTL_SECONDS:
            del _cache[key]
            return None
        _cache.move_to_end(key)
        return value


def cache_put(key: str, value: dict) -> None:
    with _lock:
        _cache[key] = (time.time(), value)
        _cache.move_to_end(key)
        while len(_cache) > CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)


def clear_cache() -> None:
    """Drop every cached answer (after a rules admin changes a rule, cached answers may carry the old one)."""
    with _lock:
        _cache.clear()


def reset_for_tests() -> None:
    with _lock:
        _hits.clear()
        _cache.clear()
        _daily.update(day=date.today(), count=0)
