"""Audit log: an append-only record of security-relevant actions. Admin-only to read. There is no edit or delete.

Never put passwords, tokens, reset links or message bodies in `details`."""
from __future__ import annotations

import csv
import io
import json
from typing import Any, Optional

from .db.repo import Repository, new_id, now_iso

_SECRET_KEYS = {"password", "new_password", "token", "link", "password_hash", "reset_link", "verify_link"}


def _clean(d: Optional[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for k, v in (d or {}).items():
        if k.lower() in _SECRET_KEYS:
            continue
        out[k] = v[:300] if isinstance(v, str) else v
    return out


def record(repo: Repository, actor: Optional[dict[str, Any]], action: str, target_type: Optional[str] = None,
           target_id: Optional[str] = None, details: Optional[dict[str, Any]] = None, actor_name: Optional[str] = None, ip: Optional[str] = None) -> None:
    """Write one entry. Never raises: a logging problem must not break the action being logged."""
    try:
        repo.insert("audit_log", {
            "audit_id": new_id("AUD"), "at": now_iso(), "actor_id": (actor or {}).get("user_id"),
            "actor_name": actor_name or (actor or {}).get("name") or "system", "actor_role": (actor or {}).get("role"),
            "action": action, "target_type": target_type, "target_id": target_id, "details": _clean(details), "ip": ip})
    except Exception:
        pass


def search(repo: Repository, action: Optional[str] = None, q: Optional[str] = None, actor: Optional[str] = None,
           limit: int = 100, offset: int = 0) -> dict[str, Any]:
    where = {"action": action} if action else None
    rows = repo.list("audit_log", where, "at", True, limit=5000)
    if actor:
        rows = [r for r in rows if actor.lower() in (r.get("actor_name") or "").lower()]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in f"{r.get('action')} {r.get('target_id')} {r.get('actor_name')} {r.get('details')}".lower()]
    return {"total": len(rows), "items": rows[offset: offset + limit]}


def to_csv(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "actor", "role", "action", "target_type", "target_id", "details"])
    safe = lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" else v  # noqa: E731  stops spreadsheet formula injection
    for r in rows:
        w.writerow([r["at"], safe(r["actor_name"]), r["actor_role"], r["action"], r["target_type"], safe(r["target_id"]), safe(json.dumps(r.get("details") or {}))])
    return buf.getvalue()
