"""Sign up / sign in / sign out, saved history, and account deletion."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import AUTH_PER_MINUTE, HISTORY_PAGE_SIZE, HISTORY_PER_MINUTE
from backend.db import Campaign, Membership, Preferences, QuizResult, Scan, User, get_db, utcnow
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


MAX_PLACES = 5
MAX_FAVORITES = 20
SITE_KINDS = {"food_scraps", "electronics", "textiles", "special_waste"}
REMINDER_STREAMS = {"trash", "recycling", "compost"}


class Place(BaseModel):
    label: str = Field(default="", max_length=120)
    lat: float = Field(ge=40.45, le=40.95)      # NYC only, same box as the map
    lng: float = Field(ge=-74.30, le=-73.65)


class FavoriteSite(Place):
    type: str
    name: str = Field(max_length=160)
    address: str = Field(default="", max_length=200)

    @field_validator("type")
    @classmethod
    def known_type(cls, v: str) -> str:
        if v not in SITE_KINDS:
            raise ValueError("unknown site type")
        return v


class Prefs(BaseModel):
    places: list[Place] = Field(default_factory=list, max_length=MAX_PLACES)
    favorites: list[FavoriteSite] = Field(default_factory=list, max_length=MAX_FAVORITES)
    language: str = Field(default="", max_length=8)
    reminders: list[str] = Field(default_factory=list, max_length=3)
    profile: str = Field(default="", max_length=60)   # campus / residence profile id, if any

    @field_validator("reminders")
    @classmethod
    def known_streams(cls, v: list[str]) -> list[str]:
        if any(s not in REMINDER_STREAMS for s in v):
            raise ValueError("unknown collection stream")
        return sorted(set(v))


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
    # SQLite doesn't enforce ON DELETE CASCADE, so remove the side tables explicitly
    db.execute(delete(Membership).where(Membership.user_id == user.id))
    db.execute(delete(Preferences).where(Preferences.user_id == user.id))
    db.execute(delete(Campaign).where(Campaign.created_by == user.id))
    db.execute(delete(QuizResult).where(QuizResult.user_id == user.id))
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


# ---------- synced preferences ----------
@router.get("/account/prefs")
def get_prefs(user: User = Depends(require_user), db: Session = Depends(get_db)):
    row = db.get(Preferences, user.id)
    return Prefs(**(row.data if row else {})).model_dump()


@router.put("/account/prefs")
def put_prefs(body: Prefs, request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    row = db.get(Preferences, user.id)
    data = body.model_dump()
    if row:
        row.data = data
        row.updated_at = utcnow()
    else:
        db.add(Preferences(user_id=user.id, data=data))
    db.commit()
    return data


# ---------- data export ----------
@router.get("/account/export")
def export_account(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Everything BinWise stores about this account, as one JSON file."""
    limits.check_rate_limit(request, "history", HISTORY_PER_MINUTE)
    scans = db.scalars(select(Scan).where(Scan.user_id == user.id).order_by(Scan.id)).all()
    membership = db.get(Membership, user.id)
    prefs = db.get(Preferences, user.id)
    quiz = db.scalars(select(QuizResult).where(QuizResult.user_id == user.id).order_by(QuizResult.day)).all()
    return {
        "exported_at": _iso_utc(utcnow()),
        "account": _public(user),
        "team": {"team": membership.team, "joined_at": _iso_utc(membership.joined_at)} if membership else None,
        "preferences": prefs.data if prefs else {},
        "history": [{"created_at": _iso_utc(s.created_at), "query_text": s.query_text, "had_photo": s.had_photo,
                     "language": s.language, "items": s.items} for s in scans],
        "daily_quiz": [{"day": q.day, "right": q.right, "total": q.total, "team": q.team} for q in quiz],
        "not_stored": ["photos", "your password (only a one-way hash of it)", "your GPS position (only addresses you chose to save)"],
    }
