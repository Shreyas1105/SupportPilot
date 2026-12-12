from __future__ import annotations

import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException

from .config import settings
from .db.repo import Repository, now_iso
from .integrations.notifier import Notifier

KINDS = {"verify": lambda: timedelta(hours=settings.verify_ttl_hours), "reset": lambda: timedelta(minutes=settings.reset_ttl_minutes)}
PATHS = {"verify": "/verify-email", "reset": "/reset-password"}


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def link_for(kind: str, raw: str) -> str:
    return f"{settings.app_url or 'http://localhost:5173'}{PATHS[kind]}?token={raw}"


def issue(repo: Repository, user_id: str, kind: str) -> str:
    for old in repo.list("auth_tokens", {"user_id": user_id, "kind": kind}, limit=50):
        if not old.get("used_at"):
            repo.update("auth_tokens", old["token_hash"], {"used_at": now_iso()})
    raw = secrets.token_urlsafe(32)
    repo.insert("auth_tokens", {"token_hash": _hash(raw), "user_id": user_id, "kind": kind,
                                "expires_at": (datetime.now(timezone.utc) + KINDS[kind]()).isoformat(), "used_at": None, "created_at": now_iso()})
    return raw


def consume(repo: Repository, raw: str, kind: str) -> dict[str, Any]:
    bad = HTTPException(400, "This link is invalid, already used, or expired. Request a new one.")
    row = repo.get("auth_tokens", _hash(raw)) if raw else None
    if not row or row["kind"] != kind or row.get("used_at"):
        raise bad
    exp = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise bad
    user = repo.get("users", row["user_id"])
    if not user:
        raise bad
    repo.update("auth_tokens", row["token_hash"], {"used_at": now_iso()})
    return user


def send_verification(repo: Repository, user: dict[str, Any]) -> bool:
    notifier = Notifier(repo)
    if not notifier.configured:
        return False
    rec = notifier.verify_email(user["email"], user["name"], link_for("verify", issue(repo, user["user_id"], "verify")))
    return bool(rec) and rec.get("status") == "sent"


def send_reset(repo: Repository, user: dict[str, Any]) -> bool:
    notifier = Notifier(repo)
    if not notifier.configured:
        return False
    rec = notifier.password_reset(user["email"], user["name"], link_for("reset", issue(repo, user["user_id"], "reset")), settings.reset_ttl_minutes)
    return bool(rec) and rec.get("status") == "sent"


def set_password(repo: Repository, user: dict[str, Any], new_hash: str) -> None:
    repo.update("users", user["user_id"], {"password_hash": new_hash, "pw_changed_at": int(time.time())})
