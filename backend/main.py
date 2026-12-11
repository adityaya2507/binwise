"""BinWise — snap a photo, learn the right NYC bin.

Run from the project root:
    uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
"""

import hashlib
import json
import logging

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR
from backend.db import init_db
from backend.routes.accounts import router as accounts_router
from backend.routes.api import router as api_router
from backend.routes.community import router as community_router
from backend.routes.institutions import router as institutions_router
from backend.routes.local import router as local_router
from backend.routes.quiz import router as quiz_router
from backend.routes.rules_admin import load_at_startup as load_rule_changes, router as rules_admin_router

logging.basicConfig(level=logging.INFO)


class _NoQueryStrings(logging.Filter):
    """Access logs keep the path but drop the query string, so locations and addresses never land in logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) >= 3 and isinstance(record.args[2], str):
            args = list(record.args)
            args[2] = args[2].split("?", 1)[0]
            record.args = tuple(args)
        return True


logging.getLogger("uvicorn.access").addFilter(_NoQueryStrings())

app = FastAPI(title="BinWise", version="2.0.0")

# Browser security headers on every response. No outside code runs on the page: Leaflet is served from
# frontend/vendor. Map tiles come from OpenStreetMap; everything else is served by BinWise itself.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",   # inline style attributes carry bin colours
    "img-src 'self' data: blob: https://*.tile.openstreetmap.org",
    "connect-src 'self'",
    "media-src 'self' blob:",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=(self), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


app.add_middleware(GZipMiddleware, minimum_size=1024)  # the app's JS/CSS/guide shrink ~4x


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response
init_db()
load_rule_changes()  # admin edits to the verified rules, kept in the database
app.include_router(api_router)
app.include_router(accounts_router)
app.include_router(community_router)
app.include_router(institutions_router)
app.include_router(local_router)
app.include_router(rules_admin_router)
app.include_router(quiz_router)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/admin/rules", include_in_schema=False)
def rules_admin_page():
    # The page is public; its data (/api/admin/rules) is only served to rules admins.
    return FileResponse(FRONTEND_DIR / "admin-rules.html")


# ---------- installable app (PWA) ----------
OFFLINE_DIRS = ("css", "js", "data", "icons")


def _offline_assets() -> tuple[str, list[str]]:
    """Every file the app needs offline, and a version that changes whenever any of them changes."""
    files = sorted(p for d in OFFLINE_DIRS for p in (FRONTEND_DIR / d).rglob("*") if p.is_file())
    digest = hashlib.sha256()
    for p in files + [FRONTEND_DIR / "index.html"]:
        digest.update(p.read_bytes())
    return digest.hexdigest()[:12], [f"/static/{p.relative_to(FRONTEND_DIR).as_posix()}" for p in files]


_VERSION, _ASSETS = _offline_assets()
_SW = ((FRONTEND_DIR / "sw.js").read_text().replace("__VERSION__", _VERSION)
       .replace("__ASSETS__", json.dumps(_ASSETS + ["/manifest.webmanifest"])))


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so it can control the whole app; never cached, so updates arrive on the next visit.
    return Response(_SW, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(FRONTEND_DIR / "manifest.webmanifest", media_type="application/manifest+json")


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
