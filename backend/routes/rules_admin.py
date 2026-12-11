"""Rules admin: update a verified rule when the official NYC guidance changes, without a code deploy.

Who: only people whose account email is listed in the RULES_ADMINS environment variable
(comma-separated; never in the repository). Everyone else gets 403.

What an admin can change: a rule's title, bin, method, preparation steps, exceptions and common
mistake. Every change must name the official nyc.gov page it comes from and the date the admin
checked it, and say why it changed, so no rule ever loses its source. New categories still need a
code change (the AI's category list is part of its instructions), and the rules file in the repository
stays the reviewed baseline: edits are applied on top of it and can be reverted.

Every change is kept (who, when, what it replaced). Reverting marks a change reverted; it is never
deleted. After any change, cached scan and assistant answers are dropped so nobody gets the old rule.
"""

import os
from datetime import date
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import rules_engine
from backend.config import HISTORY_PER_MINUTE
from backend.db import RuleChange, SessionLocal, User, get_db, utcnow
from backend.rules import ALL_BINS
from backend.services import limits
from backend.services.auth import require_user

router = APIRouter(prefix="/api/admin/rules")

OFFICIAL_HOSTS = ("nyc.gov",)  # the rules are NYC's: sources must be NYC government pages (incl. subdomains)
MAX_LINES = 10
MAX_LINE = 300


def _admins() -> set[str]:
    return {e.strip().lower() for e in os.getenv("RULES_ADMINS", "").split(",") if e.strip()}


def is_rules_admin(user: User | None) -> bool:
    return bool(user) and user.email.lower() in _admins()


def require_rules_admin(user: User = Depends(require_user)) -> User:
    if not is_rules_admin(user):
        raise HTTPException(403, "Only rules admins can change the verified rules.")
    return user


def _lines(values: list[str], what: str) -> list[str]:
    out = [v.strip() for v in values if v and v.strip()]
    if len(out) > MAX_LINES or any(len(v) > MAX_LINE for v in out):
        raise HTTPException(422, f"{what}: at most {MAX_LINES} lines of {MAX_LINE} characters.")
    return out


class RuleEdit(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    bin: str | None = None
    method: str | None = Field(default=None, max_length=600)
    prep: list[str] | None = None
    exceptions: list[str] | None = None
    mistake: str | None = Field(default=None, max_length=300)
    source_title: str = Field(min_length=3, max_length=160)
    source_url: str = Field(min_length=10, max_length=400)
    verified: str = Field(min_length=10, max_length=10)
    note: str = Field(min_length=5, max_length=400)


def _validate(rule_id: str, body: RuleEdit) -> dict:
    current = rules_engine.load()["rules"].get(rule_id)
    if current is None:
        raise HTTPException(404, "No such rule. New categories need a code change.")
    url = urlparse(body.source_url.strip())
    host = (url.hostname or "").lower()
    if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in OFFICIAL_HOSTS):
        raise HTTPException(422, "The source must be an official https://…nyc.gov page.")
    try:
        checked = date.fromisoformat(body.verified)
    except ValueError:
        raise HTTPException(422, "Verified must be a date (YYYY-MM-DD).")
    if checked > date.today():
        raise HTTPException(422, "The verified date can't be in the future.")
    fields: dict = {}
    for key in ("title", "method", "mistake"):
        value = getattr(body, key)
        if value is not None and value.strip() != current.get(key, ""):
            fields[key] = value.strip()
    if body.bin is not None and body.bin != current["bin"]:
        if body.bin not in ALL_BINS:
            raise HTTPException(422, f"Bin must be one of {', '.join(ALL_BINS)}.")
        fields["bin"] = body.bin
    for key in ("prep", "exceptions"):
        value = getattr(body, key)
        if value is not None:
            lines = _lines(value, key)
            if lines != list(current.get(key, [])):
                fields[key] = lines
    if "title" in fields and not fields["title"] or "method" in fields and not fields["method"]:
        raise HTTPException(422, "Title and method can't be empty.")
    return fields


def apply_active(db: Session) -> None:
    """Put the active (not reverted) changes into the rules engine: the latest change per rule wins,
    on top of the earlier ones, and drop cached answers that may carry the old rules."""
    active = db.scalars(select(RuleChange).where(RuleChange.reverted_at.is_(None)).order_by(RuleChange.id)).all()
    overrides: dict[str, dict] = {}
    for ch in active:
        fields = {**overrides.get(ch.rule_id, {}).get("fields", {}), **ch.fields}
        overrides[ch.rule_id] = {"fields": fields, "source_title": ch.source_title, "source_url": ch.source_url,
                                 "verified": ch.verified, "change_id": ch.id}
    rules_engine.set_overrides(overrides)
    limits.clear_cache()


def load_at_startup() -> None:
    db = SessionLocal()
    try:
        apply_active(db)
    finally:
        db.close()


def _change_out(ch: RuleChange) -> dict:
    return {"id": ch.id, "rule_id": ch.rule_id, "fields": ch.fields, "previous": ch.previous,
            "source_title": ch.source_title, "source_url": ch.source_url, "verified": ch.verified, "note": ch.note,
            "editor": ch.editor_email, "created_at": ch.created_at.isoformat(),
            "reverted_at": ch.reverted_at.isoformat() if ch.reverted_at else None, "reverted_by": ch.reverted_by}


@router.get("")
def overview(request: Request, _: User = Depends(require_rules_admin), db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "rules_admin", HISTORY_PER_MINUTE)
    data = rules_engine.load()
    rules = [rules_engine.rule_card(key) | {"mistake": rule.get("mistake", ""), "examples": rule["examples"]}
             for key, rule in data["rules"].items()]
    changes = db.scalars(select(RuleChange).order_by(RuleChange.id.desc()).limit(200)).all()
    return {"version": data["version"], "bins": list(ALL_BINS), "rules": rules,
            "changes": [_change_out(c) for c in changes]}


@router.post("/{rule_id}")
def change_rule(rule_id: str, body: RuleEdit, request: Request, user: User = Depends(require_rules_admin),
                db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "rules_admin", HISTORY_PER_MINUTE)
    fields = _validate(rule_id, body)
    current = rules_engine.load()["rules"][rule_id]
    if not fields and body.verified == current.get("verified") and body.source_url.strip() == rules_engine.rule_card(rule_id)["source_url"]:
        raise HTTPException(422, "Nothing changed.")
    previous = {k: current.get(k) for k in rules_engine.EDITABLE} | {
        "source_url": rules_engine.rule_card(rule_id)["source_url"], "verified": current.get("verified")}
    ch = RuleChange(rule_id=rule_id, fields=fields, previous=previous, source_title=body.source_title.strip(),
                    source_url=body.source_url.strip(), verified=body.verified, note=body.note.strip(),
                    editor_email=user.email)
    db.add(ch)
    db.commit()
    apply_active(db)
    return {"change": _change_out(ch), "rule": rules_engine.rule_card(rule_id)}


@router.post("/changes/{change_id}/revert")
def revert_change(change_id: int, request: Request, user: User = Depends(require_rules_admin),
                  db: Session = Depends(get_db)):
    limits.check_rate_limit(request, "rules_admin", HISTORY_PER_MINUTE)
    ch = db.get(RuleChange, change_id)
    if ch is None:
        raise HTTPException(404, "No such change.")
    if ch.reverted_at is None:
        ch.reverted_at = utcnow()
        ch.reverted_by = user.email
        db.commit()
    apply_active(db)
    return {"change": _change_out(ch), "rule": rules_engine.rule_card(ch.rule_id)}
