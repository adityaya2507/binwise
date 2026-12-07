"""Sign up / sign in / sign out, saved history, and account deletion."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import AUTH_PER_MINUTE, HISTORY_PAGE_SIZE, HISTORY_PER_MINUTE
from backend.db import Scan, User, get_db
from backend.services import limits
from backend.services.auth import (
    authenticate,
    end_session,
    hash_password,
    normalize_email,
    require_user,
    optional_user,
    start_session,
    validate_password,
)

router = APIRouter(prefix="/api")


class Credentials(BaseModel):
    email: str
    password: str


class DeleteAccountRequest(BaseModel):
    password: str


def _iso_utc(dt: datetime) -> str:
    # SQLite returns naive datetimes; they are stored in UTC, so label them as UTC for the browser
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _public(user: User) -> dict:
    return {"email": user.email, "created_at": _iso_utc(user.created_at)}


# ---------- auth ----------
@router.post("/auth/signup")
def signup(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "auth", AUTH_PER_MINUTE)
    email = normalize_email(body.email)
    validate_password(body.password)
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists. Try signing in.")
    start_session(db, user, request, response)
    return {"user": _public(user)}


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "auth", AUTH_PER_MINUTE)
    user = authenticate(db, normalize_email(body.email), body.password)
    start_session(db, user, request, response)
    return {"user": _public(user)}


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    end_session(db, request, response)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User | None = Depends(optional_user)):
    return {"user": _public(user) if user else None}


@router.delete("/account")
def delete_account(body: DeleteAccountRequest, request: Request, response: Response,
                   user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "auth", AUTH_PER_MINUTE)
    authenticate(db, user.email, body.password)  # confirm it's really them
    end_session(db, request, response)
    db.delete(user)
    db.commit()
    return {"ok": True}


# ---------- history ----------
@router.get("/history")
def history(request: Request, before_id: int | None = None,
            user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    query = select(Scan).where(Scan.user_id == user.id)
    if before_id:
        query = query.where(Scan.id < before_id)
    scans = db.scalars(query.order_by(Scan.id.desc()).limit(HISTORY_PAGE_SIZE)).all()
    total = db.scalar(select(func.count()).select_from(Scan).where(Scan.user_id == user.id))
    return {
        "total": total,
        "scans": [{
            "id": s.id, "created_at": _iso_utc(s.created_at), "query_text": s.query_text,
            "had_photo": s.had_photo, "language": s.language, "items": s.items,
        } for s in scans],
    }


@router.delete("/history/{scan_id}")
def delete_scan(scan_id: int, request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    result = db.execute(delete(Scan).where(Scan.id == scan_id, Scan.user_id == user.id))
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(404, "Not found.")
    return {"ok": True}


@router.delete("/history")
def clear_history(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    db.execute(delete(Scan).where(Scan.user_id == user.id))
    db.commit()
    return {"ok": True}
