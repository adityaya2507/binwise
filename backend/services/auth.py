"""Passwords and sessions.

- Passwords: scrypt (memory-hard, from Python's standard library) with a random salt per user.
- Sessions: a random 256-bit token in an HttpOnly cookie; the database stores only its SHA-256.
"""

import base64
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import (
    COOKIE_SECURE,
    MAX_EMAIL_LENGTH,
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    SESSION_COOKIE,
    SESSION_DAYS,
)
from backend.db import AuthSession, User, get_db, utcnow

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 64
SALT_BYTES = 16
TOKEN_BYTES = 32
HASH_SCHEME = "scrypt"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- passwords ----------
def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(password, salt)
    return f"{HASH_SCHEME}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_b64, digest_b64 = stored.split("$")
        if scheme != HASH_SCHEME:
            return False
        return hmac.compare_digest(_scrypt(password, base64.b64decode(salt_b64)), base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


# A real hash used to spend the same time when the email doesn't exist (no "which emails exist" leaks)
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.match(email):
        raise HTTPException(400, "Please enter a valid email address.")
    return email


def validate_password(password: str) -> None:
    if not (MIN_PASSWORD_LENGTH <= len(password or "") <= MAX_PASSWORD_LENGTH):
        raise HTTPException(400, f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise HTTPException(401, "Wrong email or password.")
    if not verify_password(password, user.password_hash):
        raise HTTPException(401, "Wrong email or password.")
    return user


# ---------- sessions ----------
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _is_https(request: Request) -> bool:
    if COOKIE_SECURE in ("true", "1"):
        return True
    if COOKIE_SECURE in ("false", "0"):
        return False
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def start_session(db: Session, user: User, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    db.add(AuthSession(token_hash=_token_hash(token), user_id=user.id,
                       expires_at=utcnow() + timedelta(days=SESSION_DAYS)))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_DAYS * 24 * 3600,
        httponly=True, samesite="lax", secure=_is_https(request), path="/",
    )


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        session = db.scalar(select(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
    if session is None:
        return None
    expires = session.expires_at
    if expires.tzinfo is None:  # SQLite drops timezone info
        expires = expires.replace(tzinfo=utcnow().tzinfo)
    if expires < utcnow():
        db.delete(session)
        db.commit()
        return None
    return session.user


def require_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Please sign in first.")
    return user
