"""BinWise — snap a photo, learn the right NYC bin.

Run from the project root:
    uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
"""

import logging

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR
from backend.db import init_db
from backend.routes.accounts import router as accounts_router
from backend.routes.api import router as api_router
from backend.routes.community import router as community_router
from backend.routes.local import router as local_router

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="BinWise", version="2.0.0")
init_db()
app.include_router(api_router)
app.include_router(accounts_router)
app.include_router(community_router)
app.include_router(local_router)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
