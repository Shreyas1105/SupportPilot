"""Major incident mode: group many tickets under one incident ("VPN is down"), post one update that reaches every affected person,
and resolve them all together. Requesters see the incident on their own ticket."""
from __future__ import annotations

from typing import Any, Optional

from . import audit, tracking
from .db.repo import Repository, new_id, now_iso


class IncidentError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _get(repo: Repository, incident_id: str) -> dict[str, Any]:
    inc = repo.get("incidents", incident_id)
    if not inc:
        raise IncidentError("Incident not found.", 404)
    return inc


def linked(repo: Repository, incident_id: str) -> list[dict[str, Any]]:
    return [t for t in repo.list("tickets", {"incident_id": incident_id}, "created_at", True, limit=2000)]


def _tell_requesters(repo: Repository, inc: dict[str, Any], kind: str, title: str, body: str) -> int:
    """One message per affected person, however many of their tickets are linked. Demo tickets are skipped inside notify()."""
    seen: set[str] = set()
    for t in linked(repo, inc["incident_id"]):
        uid = t.get("user_id")
        if uid and uid not in seen:
            seen.add(uid)
            tracking.notify(repo, repo.get("users", uid), t, kind, title, body, email=True)
    return len(seen)


def create(repo: Repository, user: dict[str, Any], title: str, description: str, severity: str, ticket_ids: list[str]) -> dict[str, Any]:
    inc = repo.insert("incidents", {"incident_id": new_id("INC"), "title": title.strip()[:150], "description": description.strip()[:2000], "severity": severity, "status": "open",
                                    "created_by": user["user_id"], "created_by_name": user["name"], "created_at": now_iso(), "resolved_at": None, "last_update": None, "last_update_at": None})
    audit.record(repo, user, "incident_created", "incident", inc["incident_id"], {"title": inc["title"], "severity": severity})
    for tid in dict.fromkeys(ticket_ids):
        link(repo, user, inc["incident_id"], tid)
    return inc


def link(repo: Repository, user: dict[str, Any], incident_id: str, ticket_id: str) -> dict[str, Any]:
    inc = _get(repo, incident_id)
    if inc["status"] != "open":
        raise IncidentError("This incident is resolved. Open a new one.", 409)
    t = repo.get("tickets", ticket_id)
    if not t:
        raise IncidentError(f"Ticket {ticket_id} does not exist.", 404)
    if t.get("incident_id") == incident_id:
        return t
    if t.get("incident_id"):
        raise IncidentError(f"{ticket_id} is already part of another incident.", 409)
    t = repo.update("tickets", ticket_id, {"incident_id": incident_id, "updated_at": now_iso()})
    tracking.log(repo, ticket_id, "incident_linked", tracking.actor_label(user), {"incident": incident_id, "title": inc["title"]})
    audit.record(repo, user, "incident_ticket_linked", "incident", incident_id, {"ticket": ticket_id})
    tracking.notify(repo, repo.get("users", t["user_id"]) if t.get("user_id") else None, t, "incident", f"Part of a bigger issue: {inc['title']}",
                    "We found that many people are affected by the same problem, so your ticket is now handled together with theirs. We will post updates here.")
    return t


def unlink(repo: Repository, user: dict[str, Any], incident_id: str, ticket_id: str) -> None:
    _get(repo, incident_id)
    t = repo.get("tickets", ticket_id)
    if not t or t.get("incident_id") != incident_id:
        raise IncidentError("That ticket is not part of this incident.", 404)
    repo.update("tickets", ticket_id, {"incident_id": None, "updated_at": now_iso()})
    audit.record(repo, user, "incident_ticket_unlinked", "incident", incident_id, {"ticket": ticket_id})


def post_update(repo: Repository, user: dict[str, Any], incident_id: str, body: str) -> dict[str, Any]:
    inc = _get(repo, incident_id)
    if inc["status"] != "open":
        raise IncidentError("This incident is resolved.", 409)
    body = body.strip()
    repo.insert("incident_updates", {"update_id": new_id("IUP"), "incident_id": incident_id, "author_name": user["name"], "body": body[:2000], "created_at": now_iso()})
    inc = repo.update("incidents", incident_id, {"last_update": body[:2000], "last_update_at": now_iso()})
    n = _tell_requesters(repo, inc, "incident", f"Update: {inc['title']}", body[:500])
    audit.record(repo, user, "incident_update", "incident", incident_id, {"people_told": n})
    return {**inc, "people_told": n}


def resolve(repo: Repository, user: dict[str, Any], incident_id: str, summary: str) -> dict[str, Any]:
    inc = _get(repo, incident_id)
    if inc["status"] != "open":
        raise IncidentError("This incident is already resolved.", 409)
    note = f"Major incident resolved: {inc['title']}"
    moved = 0
    for t in linked(repo, incident_id):
        if t["status"] in tracking.OPEN_STATES:
            tracking.set_status(repo, t["ticket_id"], "Resolved", user, note, quiet=True)
            moved += 1
        tracking.log(repo, t["ticket_id"], "incident_resolved", tracking.actor_label(user), {"title": inc["title"]})
    repo.insert("incident_updates", {"update_id": new_id("IUP"), "incident_id": incident_id, "author_name": user["name"], "body": f"Resolved: {summary.strip()[:1800]}", "created_at": now_iso()})
    inc = repo.update("incidents", incident_id, {"status": "resolved", "resolved_at": now_iso(), "last_update": f"Resolved: {summary.strip()[:1800]}", "last_update_at": now_iso()})
    n = _tell_requesters(repo, inc, "incident", f"Resolved: {inc['title']}", f"{summary.strip()[:450]}\n\nPlease check that it works for you and confirm on your ticket.")
    audit.record(repo, user, "incident_resolved", "incident", incident_id, {"tickets_resolved": moved, "people_told": n})
    return {**inc, "tickets_resolved": moved, "people_told": n}


def view(repo: Repository, incident_id: str) -> dict[str, Any]:
    inc = _get(repo, incident_id)
    tickets = linked(repo, incident_id)
    return {**inc, "tickets": [{k: t.get(k) for k in ("ticket_id", "subject", "status", "priority", "assigned_name", "requester_name", "created_at")} for t in tickets],
            "updates": repo.list("incident_updates", {"incident_id": incident_id}, "created_at", desc=False, limit=200)}


def public(repo: Repository, incident_id: Optional[str]) -> Optional[dict[str, Any]]:
    """What a requester may see about the incident their ticket belongs to."""
    inc = repo.get("incidents", incident_id) if incident_id else None
    if not inc:
        return None
    return {"incident_id": inc["incident_id"], "title": inc["title"], "status": inc["status"], "last_update": inc.get("last_update"), "last_update_at": inc.get("last_update_at")}
