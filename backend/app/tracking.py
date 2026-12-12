"""Ticket tracking (Milestone 4): SLA clocks, assignment, comments, status rules, confirm-fix / Need help,
reopen, in-app + email notifications, timeline, and the background sweep (SLA warnings, auto-close)."""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .config import settings
from .db.repo import Repository, new_id, now_iso, public_user
from .integrations.errors import IntegrationError
from .integrations.jira import JiraClient
from .integrations.notifier import Notifier
from .integrations.email_layout import solution_steps

STAFF = {"support_engineer", "admin"}
OPEN_STATES = {"Open", "Processing", "Escalated", "In Progress", "Awaiting Requester"}
DONE_STATES = {"AI Resolved", "Resolved", "Closed"}
AWAITING_CONFIRMATION = {"AI Resolved", "Resolved"}
JIRA_STATUS = {"Resolved": "Done", "Closed": "Done", "In Progress": "In Progress", "Escalated": "In Progress", "Awaiting Requester": "In Progress"}


class TrackingError(Exception):
    """A rule was broken. `status` maps to an HTTP code in the router."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- helpers
def _dt(iso: Any) -> Optional[datetime]:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_minutes(text: Any) -> Optional[float]:
    """'15 mins' -> 15, '4 hours' -> 240, '2 days' -> 2880."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(min|hour|hr|h|day|d)", str(text or ""), re.I)
    if not m:
        return None
    n, unit = float(m.group(1)), m.group(2).lower()
    return n * (1 if unit.startswith("min") else 60 if unit[0] == "h" else 1440)


_AUDITED = {"status_changed", "assigned", "unassigned", "reopened", "escalation_chain", "auto_closed", "feedback", "suggestion_approved", "suggestion_rejected"}


def log(repo: Repository, ticket_id: str, action: str, by: str = "system", details: Optional[dict] = None) -> None:
    repo.insert("activity_logs", {"log_id": new_id("LOG"), "ticket_id": ticket_id, "action": action,
                                  "performed_by": by, "details": details or {}, "timestamp": now_iso()})
    if action in _AUDITED:
        from . import audit  # local import: audit does not import tracking, but keep the module graph simple
        audit.record(repo, None, f"ticket.{action}", "ticket", ticket_id, {k: v for k, v in (details or {}).items() if k != "note"}, actor_name=by)


def actor_label(user: dict[str, Any]) -> str:
    return f"{user['name']} ({user['role'].replace('_', ' ')})"


def is_staff(user: dict[str, Any]) -> bool:
    return user.get("role") in STAFF


def _jira(repo: Repository, ticket_id: str, status: Optional[str] = None, comment: Optional[str] = None) -> None:
    """Mirror to Jira. A Jira outage is logged on the ticket and never blocks the action."""
    try:
        client = JiraClient(repo)
        if status:
            client.update_status(ticket_id, status, comment)
        elif comment:
            client.add_comment(ticket_id, comment)
    except IntegrationError as exc:
        log(repo, ticket_id, "jira_sync_failed", "jira", {"error": str(exc), "wanted_status": status})


# ---------------------------------------------------------------- notifications
def notify(repo: Repository, user: Optional[dict[str, Any]], ticket: dict[str, Any], kind: str, title: str, body: str, email: bool = True) -> None:
    """In-app notification, plus an email when SMTP is configured. Demo tickets never send email. Never raises."""
    try:
        if not user or ticket.get("source") == "demo":  # sample data never pings real people
            return
        repo.insert("user_notifications", {"notif_id": new_id("UNF"), "user_id": user["user_id"], "ticket_id": ticket["ticket_id"], "kind": kind,
                                           "title": title[:160], "body": body[:600], "is_read": False, "created_at": now_iso()})
        if email and user.get("email") and ticket.get("source") != "demo":
            Notifier(repo).send(ticket["ticket_id"], user["email"], f"[{ticket['ticket_id']}] {title}", f"Hi {user.get('name', '')},\n\n{body}\n\n- SupportPilot")
    except Exception as exc:  # a notification problem must never break ticket handling
        log(repo, ticket["ticket_id"], "notify_failed", "system", {"error": f"{type(exc).__name__}: {exc}"[:200]})


def staff_users(repo: Repository, roles: tuple[str, ...] = ("support_engineer", "admin")) -> list[dict[str, Any]]:
    return [u for u in repo.list("users", limit=5000) if u.get("role") in roles]


def notify_staff(repo: Repository, ticket: dict[str, Any], kind: str, title: str, body: str, roles=("support_engineer", "admin"), email: bool = False) -> None:
    for u in staff_users(repo, roles):
        notify(repo, u, ticket, kind, title, body, email=email)


def notify_owner_side(repo: Repository, ticket: dict[str, Any], kind: str, title: str, body: str, exclude: Optional[str] = None) -> None:
    """Tell the person handling the ticket; if nobody is assigned, tell all staff (in-app only)."""
    if ticket.get("assigned_to"):
        if ticket["assigned_to"] != exclude:
            notify(repo, repo.get("users", ticket["assigned_to"]), ticket, kind, title, body, email=True)
    else:
        for u in staff_users(repo):
            if u["user_id"] != exclude:
                notify(repo, u, ticket, kind, title, body, email=False)


def requester(repo: Repository, ticket: dict[str, Any]) -> Optional[dict[str, Any]]:
    return repo.get("users", ticket["user_id"]) if ticket.get("user_id") else None


# ---------------------------------------------------------------- SLA
def sla_deadlines(response_time, resolution_time, start: Optional[datetime] = None) -> dict:
    start = start or datetime.now(timezone.utc)
    r, s = parse_minutes(response_time), parse_minutes(resolution_time)
    return {"response_due_at": (start + timedelta(minutes=r)).isoformat() if r else None,
            "resolution_due_at": (start + timedelta(minutes=s)).isoformat() if s else None}


def init_sla(repo: Repository, ticket: dict[str, Any], start: Optional[datetime] = None) -> dict[str, Any]:
    """(Re)start both SLA clocks from `start` (default now)."""
    patch = sla_deadlines(ticket.get("sla_response"), ticket.get("sla_resolution"), start)
    return repo.update("tickets", ticket["ticket_id"], patch) or ticket


def _clock(due: Optional[datetime], start: Optional[datetime], done_at: Optional[datetime], now: datetime, warn: float) -> dict[str, Any]:
    if not due:
        return {"due": None, "state": "none"}
    if done_at:
        return {"due": due.isoformat(), "state": "met" if done_at <= due else "missed", "at": done_at.isoformat()}
    if now > due:
        return {"due": due.isoformat(), "state": "breached", "minutes_left": round((due - now).total_seconds() / 60)}
    total = (due - start).total_seconds() if start else 0
    elapsed = (now - start).total_seconds() if start else 0
    state = "at_risk" if total > 0 and elapsed / total >= warn else "ok"
    return {"due": due.isoformat(), "state": state, "minutes_left": round((due - now).total_seconds() / 60)}


def sla_view(ticket: dict[str, Any], now: Optional[datetime] = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    created = _dt(ticket.get("created_at"))
    r_due, s_due = _dt(ticket.get("response_due_at")), _dt(ticket.get("resolution_due_at"))
    r_start = (r_due - timedelta(minutes=parse_minutes(ticket.get("sla_response")) or 0)) if r_due else created
    s_start = (s_due - timedelta(minutes=parse_minutes(ticket.get("sla_resolution")) or 0)) if s_due else created
    warn = settings.sla_warn_fraction
    resolved = _dt(ticket.get("resolved_at")) if ticket.get("status") in DONE_STATES else None
    first = _dt(ticket.get("first_response_at")) or (resolved if resolved else None)
    resp, reso = _clock(r_due, r_start, first, now, warn), _clock(s_due, s_start, resolved, now, warn)
    states = {resp["state"], reso["state"]}
    overall = ("breached" if states & {"breached", "missed"} else "at_risk" if "at_risk" in states
               else "met" if states <= {"met", "none"} and "met" in states else "ok" if states - {"none"} else "none")
    if ticket.get("status") == "Closed" and overall in {"ok", "at_risk"}:
        overall = "met"
    return {"response": resp, "resolution": reso, "state": overall}


# ---------------------------------------------------------------- assignment
def open_load(repo: Repository, user_id: str) -> int:
    return sum(1 for t in repo.list("tickets", {"assigned_to": user_id}, limit=5000) if t["status"] in OPEN_STATES)


def pick_assignee(repo: Repository) -> Optional[dict[str, Any]]:
    """Least-loaded support engineer (admins are not auto-assigned work). None if there are no engineers."""
    engineers = staff_users(repo, ("support_engineer",))
    if not engineers:
        return None
    return min(engineers, key=lambda u: (open_load(repo, u["user_id"]), u.get("name") or ""))


def assign(repo: Repository, ticket_id: str, assignee: Optional[dict[str, Any]], actor: Optional[dict[str, Any]], auto: bool = False) -> dict[str, Any]:
    t = repo.get("tickets", ticket_id)
    if assignee is not None and assignee.get("role") not in STAFF:
        raise TrackingError("Tickets can only be assigned to support engineers or admins.", 422)
    if t["status"] == "Closed":
        raise TrackingError("This ticket is closed. Reopen it before assigning it.")
    by = "auto-assign" if auto else actor_label(actor)
    if assignee is None:
        t = repo.update("tickets", ticket_id, {"assigned_to": None, "assigned_name": None, "assigned_at": None, "updated_at": now_iso()})
        log(repo, ticket_id, "unassigned", by, {})
        return t
    if t.get("assigned_to") == assignee["user_id"]:
        return t
    t = repo.update("tickets", ticket_id, {"assigned_to": assignee["user_id"], "assigned_name": assignee["name"], "assigned_at": now_iso(), "updated_at": now_iso()})
    log(repo, ticket_id, "assigned", by, {"to": assignee["name"], "to_id": assignee["user_id"], "auto": auto})
    if not actor or actor["user_id"] != assignee["user_id"]:
        assignment = "SupportPilot assigned this ticket to you." if auto else f"{by} assigned this ticket to you."
        notify(repo, assignee, t, "assigned", f"Ticket assigned to you: {t['subject']}",
               f"{assignment} Review the request and send the requester an update.\n\n"
               f"Category: {t.get('category')}\nPriority: {t.get('priority')}\nSeverity: {t.get('severity')}\nRespond by: {t.get('response_due_at') or 'see ticket'}")
    owner = requester(repo, t)
    notify(repo, owner, t, "assigned", f"{assignee['name']} is handling your ticket", f"{assignee['name']} from IT support is now handling ticket {ticket_id}: {t['subject']}.")
    return t


def auto_assign(repo: Repository, ticket_id: str) -> Optional[dict[str, Any]]:
    t = repo.get("tickets", ticket_id)
    if not settings.auto_assign or t.get("source") == "demo":
        return None
    if t.get("assigned_to"):
        return t
    who = pick_assignee(repo)
    return assign(repo, ticket_id, who, None, auto=True) if who else None


# ---------------------------------------------------------------- status
def _escalation_sync(repo: Repository, ticket_id: str, status: str) -> None:
    for esc in repo.list("escalations", {"ticket_id": ticket_id}):
        if status in {"Resolved", "Closed"}:
            repo.update("escalations", esc["escalation_id"], {"status": "Resolved"})
        elif status in {"In Progress", "Awaiting Requester"}:
            repo.update("escalations", esc["escalation_id"], {"status": "In Progress"})


def set_status(repo: Repository, ticket_id: str, new: str, actor: dict[str, Any], note: Optional[str] = None, quiet: bool = False) -> dict[str, Any]:
    t = repo.get("tickets", ticket_id)
    old = t["status"]
    if old == "Closed" and new != "Closed":
        raise TrackingError("This ticket is closed. Use Reopen to work on it again.")
    if old == new:
        return t
    patch: dict[str, Any] = {"status": new, "updated_at": now_iso()}
    if new in {"Resolved", "Closed"}:
        patch["resolved_at"] = t.get("resolved_at") or now_iso()
        patch["resolution_type"] = t.get("resolution_type") or "human"
    if new == "Closed":
        patch["closed_at"] = now_iso()
    if new in OPEN_STATES and old in AWAITING_CONFIRMATION:
        patch["resolved_at"] = None
    if is_staff(actor) and not t.get("first_response_at") and new in {"In Progress", "Resolved", "Awaiting Requester"}:
        patch["first_response_at"] = now_iso()
    if is_staff(actor) and not t.get("assigned_to") and new in {"In Progress", "Resolved", "Awaiting Requester"} and actor["role"] == "support_engineer":
        patch.update({"assigned_to": actor["user_id"], "assigned_name": actor["name"], "assigned_at": now_iso()})  # whoever starts work owns it
    t = repo.update("tickets", ticket_id, patch)
    _escalation_sync(repo, ticket_id, new)
    log(repo, ticket_id, "status_changed", actor_label(actor), {"from": old, "status": new, "note": note})
    if new in JIRA_STATUS:
        _jira(repo, ticket_id, JIRA_STATUS[new], note)
    owner = requester(repo, t)
    if quiet:
        return t
    if new == "Resolved":
        notify(repo, owner, t, "resolved", f"Please confirm: {t['subject']}", f"Support marked your ticket {ticket_id} as resolved.{(' Note: ' + note) if note else ''}\nOpen the ticket and choose \"It's fixed\" or \"I still need help\". It closes by itself after {settings.auto_close_hours} hours if you do nothing.")
    elif new == "Awaiting Requester":
        notify(repo, owner, t, "info_needed", f"We need more information: {t['subject']}", f"Support needs a reply from you on ticket {ticket_id}.{(' ' + note) if note else ''}")
    elif new == "In Progress" and old != "In Progress":
        notify(repo, owner, t, "status", f"Work has started: {t['subject']}", f"Support has started working on ticket {ticket_id}.")
    elif new == "Closed":
        notify(repo, owner, t, "status", f"Ticket closed: {t['subject']}", f"Ticket {ticket_id} was closed. You can reopen it within {settings.reopen_window_days} days if the problem comes back.")
    return t


# ---------------------------------------------------------------- comments
def add_comment(repo: Repository, ticket_id: str, author: dict[str, Any], body: str, internal: bool = False, via: str = "portal",
                request_info: bool = False) -> dict[str, Any]:
    body = (body or "").strip()
    if not body:
        raise TrackingError("Write something first.", 422)
    t = repo.get("tickets", ticket_id)
    staff = is_staff(author)
    if internal and not staff:
        raise TrackingError("Only support staff can write internal notes.", 403)
    if t["status"] == "Closed":
        raise TrackingError("This ticket is closed. Reopen it to add a comment.")
    c = repo.insert("ticket_comments", {"comment_id": new_id("CMT"), "ticket_id": ticket_id, "author_id": author["user_id"], "author_name": author["name"],
                                        "author_role": author["role"], "body": body[:5000], "is_internal": bool(internal), "via": via, "created_at": now_iso()})
    log(repo, ticket_id, "comment_internal" if internal else "comment", actor_label(author), {"comment_id": c["comment_id"]})
    patch: dict[str, Any] = {"updated_at": now_iso()}
    if staff and not internal and not t.get("first_response_at"):
        patch["first_response_at"] = now_iso()
    repo.update("tickets", ticket_id, patch)
    t = repo.get("tickets", ticket_id)
    owner = requester(repo, t)

    if staff and not internal:
        if request_info and t["status"] != "Awaiting Requester":
            t = set_status(repo, ticket_id, "Awaiting Requester", author, None, quiet=True)
        notify(repo, owner, t, "info_needed" if request_info else "reply", f"{'We need more information' if request_info else 'New reply on your ticket'}: {t['subject']}", f"{author['name']} (IT support) wrote:\n\n{body[:1500]}\n\nReply in SupportPilot or reply to this email.")
        _jira(repo, ticket_id, comment=f"Reply to requester by {author['name']}:\n{body[:1500]}")
    elif staff and internal:
        _jira(repo, ticket_id, comment=f"Internal note by {author['name']}:\n{body[:1500]}")
        if t.get("assigned_to") and t["assigned_to"] != author["user_id"]:
            notify(repo, repo.get("users", t["assigned_to"]), t, "note", f"Internal note on {ticket_id}", f"{author['name']} added a note:\n\n{body[:800]}", email=False)
    else:
        if t["status"] == "Awaiting Requester":
            t = set_status(repo, ticket_id, "In Progress", author, "Requester replied", quiet=True)
        elif t["status"] in AWAITING_CONFIRMATION:
            pass  # a plain comment is not a verdict; the Need help / It's fixed buttons are
        notify_owner_side(repo, t, "reply", f"{author['name']} replied on {ticket_id}", f"{author['name']} wrote:\n\n{body[:1500]}", exclude=author["user_id"])
        _jira(repo, ticket_id, comment=f"Reply from requester {author['name']}:\n{body[:1500]}")
    return c


# ---------------------------------------------------------------- feedback / reopen
def _restart_for_human(repo: Repository, t: dict[str, Any], reason: str, by: str) -> dict[str, Any]:
    """Put a ticket that was resolved (or closed) back in front of a person with fresh SLA clocks."""
    ticket_id = t["ticket_id"]
    prior = repo.list("ticket_responses", {"ticket_id": ticket_id}, "generated_at", limit=1)
    tried = ""
    if prior and prior[0].get("steps"):
        cleaned = [re.sub(r"\[.*?\]", "", step).strip()[:120] for step in prior[0]["steps"][:4]]
        tried = " Steps already tried: " + " ".join(f"({i}) {step}" for i, step in enumerate(cleaned, 1))
    team = t.get("assigned_name") or "the support team"
    has_owner = bool(t.get("assigned_to"))
    count = int(t.get("reopen_count") or 0) + 1
    patch = {"status": "In Progress" if has_owner else "Escalated", "resolution_type": "human", "resolved_at": None, "closed_at": None,
             "reopen_count": count, "first_response_at": None, "sla_warned": 0, "sla_breach_notified": 0, "escalation_level": 0, "updated_at": now_iso()}
    t = repo.update("tickets", ticket_id, patch)
    t = init_sla(repo, t)
    from .agents.agents import TEAM_BY_CATEGORY  # late import: agents import services that import this module's neighbours
    repo.insert("escalations", {"escalation_id": new_id("ESC"), "ticket_id": ticket_id, "assigned_team": TEAM_BY_CATEGORY.get(t.get("category"), "IT Service Desk (Tier 2)"),
                                "escalation_reason": f"{reason}{tried}"[:900], "status": "Open", "priority": t.get("priority"), "created_at": now_iso()})
    log(repo, ticket_id, "reopened", by, {"reason": reason, "count": count})
    if not has_owner:
        auto_assign(repo, ticket_id)
    t = repo.get("tickets", ticket_id)
    _jira(repo, ticket_id, "In Progress", f"Reopened by {by}: {reason}")
    flag = " This ticket has now been reopened more than once." if count > 1 else ""
    notify_owner_side(repo, t, "reopened", f"Needs help again: {t['subject']}", f"{by} says the problem is not solved.\nReason: {reason}{tried}{flag}\nRespond by: {t.get('response_due_at')}.")
    notify(repo, requester(repo, t), t, "reopened", f"We're on it again: {t['subject']}", f"A support engineer will look at ticket {ticket_id} again. Expected first response: {t.get('sla_response')}.")
    return t


def submit_feedback(repo: Repository, ticket_id: str, user: dict[str, Any], outcome: str, rating: Optional[int] = None, comment: Optional[str] = None) -> dict[str, Any]:
    t = repo.get("tickets", ticket_id)
    if t.get("user_id") != user["user_id"]:
        raise TrackingError("Only the person who raised the ticket can confirm the fix.", 403)
    if t["status"] not in AWAITING_CONFIRMATION:
        raise TrackingError("This ticket is not waiting for your confirmation.")
    if outcome not in {"fixed", "need_help"}:
        raise TrackingError("Outcome must be 'fixed' or 'need_help'.", 422)
    if rating is not None and not 1 <= int(rating) <= 5:
        raise TrackingError("Rating must be between 1 and 5.", 422)
    comment = (comment or "").strip() or None
    repo.insert("ticket_feedback", {"feedback_id": new_id("FBK"), "ticket_id": ticket_id, "user_id": user["user_id"], "outcome": outcome,
                                    "rating": int(rating) if rating else None, "comment": comment, "created_at": now_iso()})
    log(repo, ticket_id, "feedback", actor_label(user), {"outcome": outcome, "rating": rating, "comment": comment})
    if outcome == "fixed":
        t = repo.update("tickets", ticket_id, {"status": "Closed", "closed_at": now_iso(), "resolved_at": t.get("resolved_at") or now_iso(),
                                               "feedback_outcome": "fixed", "rating": int(rating) if rating else None, "updated_at": now_iso()})
        _escalation_sync(repo, ticket_id, "Closed")
        _jira(repo, ticket_id, "Done", f"Requester confirmed the fix{f' ({rating}/5)' if rating else ''}.")
        notify_owner_side(repo, t, "confirmed", f"Confirmed fixed: {t['subject']}", f"{user['name']} confirmed ticket {ticket_id} is fixed{f' and rated it {rating}/5' if rating else ''}.", exclude=user["user_id"])
        return t
    repo.update("tickets", ticket_id, {"feedback_outcome": "need_help", "rating": int(rating) if rating else None})
    if comment:
        repo.insert("ticket_comments", {"comment_id": new_id("CMT"), "ticket_id": ticket_id, "author_id": user["user_id"], "author_name": user["name"],
                                        "author_role": user["role"], "body": comment[:5000], "is_internal": False, "via": "portal", "created_at": now_iso()})
    why = "Requester says the suggested fix did not solve the problem." if t["status"] == "AI Resolved" else "Requester says the problem is not solved."
    return _restart_for_human(repo, repo.get("tickets", ticket_id), why + (f" They wrote: {comment}" if comment else ""), actor_label(user))


def reopen(repo: Repository, ticket_id: str, actor: dict[str, Any], reason: str) -> dict[str, Any]:
    t = repo.get("tickets", ticket_id)
    reason = (reason or "").strip()
    if not reason:
        raise TrackingError("Say why the ticket is being reopened.", 422)
    if t["status"] != "Closed":
        raise TrackingError("Only closed tickets can be reopened.")
    if not is_staff(actor):
        if t.get("user_id") != actor["user_id"]:
            raise TrackingError("Only the person who raised the ticket can reopen it.", 403)
        closed = _dt(t.get("closed_at"))
        if closed and datetime.now(timezone.utc) - closed > timedelta(days=settings.reopen_window_days):
            raise TrackingError(f"Tickets can be reopened for {settings.reopen_window_days} days after closing. Please create a new ticket.")
    return _restart_for_human(repo, t, f"Reopened: {reason}", actor_label(actor))


# ---------------------------------------------------------------- suggestion review
def review_suggestion(repo: Repository, ticket_id: str, actor: dict[str, Any], decision: str) -> dict[str, Any]:
    resp = (repo.list("ticket_responses", {"ticket_id": ticket_id}, "generated_at", limit=1) or [None])[0]
    if not resp or resp.get("answer_tier") != "suggested":
        raise TrackingError("This ticket has no AI-suggested answer to review.")
    if decision not in {"approve", "reject"}:
        raise TrackingError("Decision must be 'approve' or 'reject'.", 422)
    if resp.get("review_status") != "pending":
        raise TrackingError(f"This suggestion was already {resp.get('review_status')}.")
    status = "approved" if decision == "approve" else "rejected"
    repo.update("ticket_responses", resp["response_id"], {"review_status": status, "reviewed_by": actor["name"], "reviewed_at": now_iso()})
    log(repo, ticket_id, f"suggestion_{status}", actor_label(actor), {})
    t = repo.get("tickets", ticket_id)
    if decision == "approve":
        notify(repo, requester(repo, t), t, "suggestion", f"Support checked the suggested steps: {t['subject']}",
               f"{actor['name']} reviewed and approved the AI-suggested steps for ticket {ticket_id}."
               + solution_steps(resp.get("steps") or [])
               + "\n\nLet the team know on your ticket whether the steps worked.")
    return repo.get("ticket_responses", resp["response_id"])


# ---------------------------------------------------------------- timeline
_PUBLIC = {"ticket_created", "escalation_chain", "escalated", "auto_resolved", "ai_suggested", "ai_restricted", "assigned", "unassigned", "status_changed", "feedback", "reopened",
           "auto_closed", "suggestion_approved", "attachment_added", "incident_linked", "incident_resolved"}


def _describe(a: dict[str, Any]) -> tuple[str, str]:
    d, act = a.get("details") or {}, a["action"]
    if act == "ticket_created":
        return "created", f"Ticket created ({d.get('source', 'portal')})"
    if act == "escalated":
        return "escalated", f"Handed to {d.get('team', 'a human')}: {d.get('reason', '')}".strip()
    if act == "auto_resolved":
        return "ai", "SupportPilot suggested a fix from the knowledge base"
    if act == "ai_suggested":
        return "ai", "SupportPilot offered AI-suggested steps (unverified) and flagged the ticket for staff review"
    if act == "ai_restricted":
        return "ai", d.get("reason", "No automated answer was generated; a person handles this ticket")
    if act == "escalation_chain":
        if d.get("level") == 2:
            return "escalated", "Passed to an admin because there was still no response" + (f" ({d['to']})" if d.get("to") else "")
        return "escalated", "Reassigned to another engineer because there was no response in time" + (f" ({d['to']})" if d.get("to") else "")
    if act == "assigned":
        return "assigned", f"Assigned to {d.get('to', 'someone')}" + (" automatically" if d.get("auto") else "")
    if act == "unassigned":
        return "assigned", "Unassigned"
    if act == "status_changed":
        note = d.get("note")
        extra = f" — {note}" if note and note not in {"Updated from the ticket page", "Requester replied"} else ""
        return "status", f"Status changed to {d.get('status')}{extra}"
    if act == "feedback":
        txt = "Requester confirmed the fix" if d.get("outcome") == "fixed" else "Requester said they still need help"
        return "feedback", txt + (f" ({d['rating']}/5)" if d.get("rating") else "")
    if act == "reopened":
        return "reopened", f"Reopened: {d.get('reason', '')}"
    if act == "auto_closed":
        return "status", f"Closed automatically after {settings.auto_close_hours} hours without a reply"
    if act == "suggestion_approved":
        return "ai", "Support reviewed the AI-suggested steps and approved them"
    if act == "attachment_added":
        return "comment", f"Attached {d.get('filename', 'a file')}"
    if act == "incident_linked":
        return "escalated", f"Linked to major incident: {d.get('title', '')}"
    if act == "incident_resolved":
        return "status", f"Major incident resolved: {d.get('title', '')}"
    labels = {"article_drafted": "Knowledge-base article drafted from this ticket", "classified": "Classified", "triaged": "Triaged", "comment_internal": "Internal note", "sla_warning": "SLA warning", "sla_breached": "SLA breached",
              "jira_sync_failed": "Jira sync failed", "suggestion_rejected": "Support rejected the AI-suggested steps", "jira_created": "Jira issue created"}
    return "system", labels.get(act, act.replace("_", " ").replace("agent:", "agent: "))


def timeline(repo: Repository, ticket_id: str, viewer: dict[str, Any], *, activity=None, comments=None) -> list[dict[str, Any]]:
    if activity is None:
        activity = repo.list("activity_logs", {"ticket_id": ticket_id}, "timestamp", desc=False, limit=1000)
    if comments is None:
        comments = repo.list("ticket_comments", {"ticket_id": ticket_id}, "created_at", desc=False, limit=1000)
    staff = is_staff(viewer)
    events: list[dict[str, Any]] = []
    for a in activity:
        if a["action"] in {"comment", "comment_internal", "email_reply"}:
            continue  # comments are added from their own table below
        if not staff and a["action"] not in _PUBLIC:
            continue
        kind, text = _describe(a)
        if a["action"].startswith("agent:") and not staff:
            continue
        events.append({"at": a["timestamp"], "kind": kind, "actor": a.get("performed_by"), "text": text, "action": a["action"]})
    for c in comments:
        if c.get("is_internal") and not staff:
            continue
        events.append({"at": c["created_at"], "kind": "note" if c.get("is_internal") else "comment", "actor": c["author_name"], "role": c["author_role"],
                       "text": c["body"], "internal": bool(c.get("is_internal")), "via": c.get("via"), "action": "comment", "id": c["comment_id"]})
    events.sort(key=lambda e: str(e["at"]))
    return events


# ---------------------------------------------------------------- escalation chain
CHAIN_MAX_LEVEL = 2


def _least_loaded(repo: Repository, roles: tuple[str, ...], exclude: set[str]) -> Optional[dict[str, Any]]:
    people = [u for u in staff_users(repo, roles) if u["user_id"] not in exclude]
    return min(people, key=lambda u: (open_load(repo, u["user_id"]), u.get("name") or "")) if people else None


def chain_step(repo: Repository, t: dict[str, Any], now: Optional[datetime] = None) -> Optional[int]:
    """Escalation chain for tickets nobody has answered.

    Level 1: the first-response deadline passed -> reassign to the least-loaded OTHER engineer.
    Level 2: still unanswered one more response window later -> assign to the least-loaded admin and alert all admins.
    Returns the new level, or None if nothing happened. Stops the moment staff answer (first_response_at is set)."""
    now = now or datetime.now(timezone.utc)
    if not settings.escalation_chain or t.get("source") == "demo" or t["status"] not in OPEN_STATES or t.get("first_response_at"):
        return None
    due, window = _dt(t.get("response_due_at")), parse_minutes(t.get("sla_response"))
    level = int(t.get("escalation_level") or 0)
    if not due or not window or level >= CHAIN_MAX_LEVEL:
        return None
    tid, current = t["ticket_id"], t.get("assigned_to")
    if level == 0 and now > due:
        target = _least_loaded(repo, ("support_engineer",), {current} if current else set())
        repo.update("tickets", tid, {"escalation_level": 1, "updated_at": now_iso()})
        if target:
            assign(repo, tid, target, None, auto=True)
            log(repo, tid, "escalation_chain", "escalation-chain", {"level": 1, "to": target["name"], "from": t.get("assigned_name"), "reason": "No first response before the deadline"})
            if current:
                notify(repo, repo.get("users", current), t, "chain", f"Ticket reassigned: {t['subject']}", f"Ticket {tid} was reassigned to {target['name']} because it had no response by the deadline.")
        else:
            log(repo, tid, "escalation_chain", "escalation-chain", {"level": 1, "to": None, "from": t.get("assigned_name"), "reason": "No first response and no other engineer is available"})
            for admin in staff_users(repo, ("admin",)):
                notify(repo, admin, t, "chain", f"No engineer available: {t['subject']}", f"Ticket {tid} has no response and there is no other engineer to give it to.", email=True)
        return 1
    if level == 1 and now > due + timedelta(minutes=window):
        target = _least_loaded(repo, ("admin",), {current} if current else set()) or _least_loaded(repo, ("admin",), set())
        repo.update("tickets", tid, {"escalation_level": 2, "updated_at": now_iso()})
        if target:
            assign(repo, tid, target, None, auto=True)
        log(repo, tid, "escalation_chain", "escalation-chain", {"level": 2, "to": target["name"] if target else None, "from": t.get("assigned_name"), "reason": "Still no response after a second deadline"})
        for admin in staff_users(repo, ("admin",)):
            notify(repo, admin, t, "chain", f"Escalated to admin: {t['subject']}", f"Ticket {tid} ({t.get('priority')} priority) still has no response after two deadlines" + (f" and was assigned to {target['name']}." if target else "."), email=True)
        return 2
    return None


# ---------------------------------------------------------------- sweep
def sweep(repo: Repository) -> dict[str, int]:
    """SLA warnings and breaches, and auto-close of unconfirmed resolutions. Safe to run as often as you like."""
    out = {"warned": 0, "breached": 0, "auto_closed": 0, "chained": 0}
    now = datetime.now(timezone.utc)
    for t in repo.list("tickets", limit=5000):
        if t.get("source") == "demo":
            continue
        try:
            if chain_step(repo, t, now):
                out["chained"] += 1
                t = repo.get("tickets", t["ticket_id"])
            if t["status"] in OPEN_STATES:
                v = sla_view(t, now)
                if v["state"] == "breached" and not t.get("sla_breach_notified"):
                    which = "first response" if v["response"]["state"] == "breached" else "resolution"
                    repo.update("tickets", t["ticket_id"], {"sla_breach_notified": 1, "sla_warned": 1})
                    log(repo, t["ticket_id"], "sla_breached", "sla-monitor", {"which": which})
                    title, body = f"SLA breached: {t['subject']}", f"Ticket {t['ticket_id']} ({t.get('priority')} priority) has passed its {which} deadline."
                    notify_owner_side(repo, t, "sla_breach", title, body)
                    for admin in staff_users(repo, ("admin",)):
                        if admin["user_id"] != t.get("assigned_to"):
                            notify(repo, admin, t, "sla_breach", title, body, email=True)
                    out["breached"] += 1
                elif v["state"] == "at_risk" and not t.get("sla_warned"):
                    which = "first response" if v["response"]["state"] == "at_risk" else "resolution"
                    repo.update("tickets", t["ticket_id"], {"sla_warned": 1})
                    log(repo, t["ticket_id"], "sla_warning", "sla-monitor", {"which": which})
                    notify_owner_side(repo, t, "sla_warning", f"SLA at risk: {t['subject']}", f"Ticket {t['ticket_id']} is close to its {which} deadline.")
                    out["warned"] += 1
            elif t["status"] in AWAITING_CONFIRMATION and settings.auto_close_hours > 0:
                since = _dt(t.get("resolved_at")) or _dt(t.get("updated_at"))
                if since and now - since >= timedelta(hours=settings.auto_close_hours):
                    repo.update("tickets", t["ticket_id"], {"status": "Closed", "closed_at": now_iso(), "feedback_outcome": "auto_closed", "updated_at": now_iso()})
                    _escalation_sync(repo, t["ticket_id"], "Closed")
                    log(repo, t["ticket_id"], "auto_closed", "system", {})
                    _jira(repo, t["ticket_id"], "Done", "Closed automatically: the requester did not respond.")
                    notify(repo, requester(repo, t), t, "status", f"Ticket closed: {t['subject']}", f"Ticket {t['ticket_id']} was closed because we did not hear back. You can reopen it within {settings.reopen_window_days} days.")
                    out["auto_closed"] += 1
        except Exception as exc:  # one bad ticket must not stop the sweep
            log(repo, t["ticket_id"], "sweep_failed", "system", {"error": f"{type(exc).__name__}: {exc}"[:200]})
    return out


STATUS: dict[str, Any] = {"running": False, "last_run": None, "last_result": None, "last_error": None}
_started = False


def start_background() -> bool:
    global _started
    if _started or settings.sweep_seconds <= 0:
        return False
    _started = True

    def loop() -> None:
        from .db.repo import get_repo
        STATUS["running"] = True
        while True:
            time.sleep(settings.sweep_seconds)
            try:
                repo = get_repo()
                STATUS["last_result"], STATUS["last_error"] = sweep(repo), None
                from . import reports
                if reports.due_for_weekly(repo):
                    reports.send_report(repo, settings.report_days, trigger="weekly schedule")
            except Exception as exc:
                STATUS["last_error"] = f"{type(exc).__name__}: {exc}"[:200]
            STATUS["last_run"] = now_iso()

    threading.Thread(target=loop, name="sla-sweep", daemon=True).start()
    return True


# ---------------------------------------------------------------- in-app notifications
def list_notifications(repo: Repository, user_id: str, limit: int = 30) -> dict[str, Any]:
    items = repo.list("user_notifications", {"user_id": user_id}, "created_at", True, limit)
    return {"items": items, "unread": repo.count("user_notifications", {"user_id": user_id, "is_read": 0 if repo.backend == "sqlite" else False})}


def mark_read(repo: Repository, user_id: str, notif_id: Optional[str] = None) -> int:
    n = 0
    rows = [repo.get("user_notifications", notif_id)] if notif_id else repo.list("user_notifications", {"user_id": user_id}, limit=500)
    for r in rows:
        if r and r["user_id"] == user_id and not r.get("is_read"):
            repo.update("user_notifications", r["notif_id"], {"is_read": True})
            n += 1
    return n


# ---------------------------------------------------------------- what a given viewer gets to see
# ---------------------------------------------------------------- progress tracker
def progress(repo: Repository, t: dict[str, Any], *, logs=None) -> dict[str, Any]:
    """Where the ticket is on its journey: Created > Under review > (Escalated) > In progress > Resolved > Closed.

    Worked out from the ticket's status and its activity log, so it is always consistent with the real state."""
    if logs is None:
        logs = repo.list("activity_logs", {"ticket_id": t["ticket_id"]}, "timestamp", desc=False, limit=1000)
    first = lambda *acts: next((a for a in logs if a["action"] in acts), None)  # noqa: E731
    status, n_chain = t["status"], int(t.get("escalation_level") or 0)
    esc = first("escalated", "escalation_chain")
    was_escalated = bool(esc) or status == "Escalated" or n_chain > 0
    reviewed = first("auto_resolved", "ai_suggested", "ai_restricted", "escalated")
    worked = first("assigned") or next((a for a in logs if a["action"] == "status_changed" and (a.get("details") or {}).get("status") == "In Progress"), None)
    at = lambda a: a["timestamp"] if a else None  # noqa: E731

    keys = ["created", "review"] + (["escalated"] if was_escalated else []) + ["working", "resolved", "closed"]
    if status == "Closed":
        cur = "closed"
    elif status in AWAITING_CONFIRMATION:
        cur = "resolved"
    elif status in {"In Progress", "Awaiting Requester"}:
        cur = "working"
    elif status == "Escalated":
        cur = "escalated"
    else:  # Processing, Open, New
        cur = "review"
    idx = keys.index(cur)
    team = (esc or {}).get("details", {}).get("team") if esc and esc["action"] == "escalated" else None
    detail_cur = {
        "review": "SupportPilot is reading and sorting the ticket" if status == "Processing" else "Waiting for the first look",
        "escalated": f"Handed to {team}" if team else "Passed to the support team",
        "working": "Waiting for the requester's reply" if status == "Awaiting Requester" else (f"{t['assigned_name']} is working on it" if t.get("assigned_name") else "An engineer is working on it"),
        "resolved": "Fix suggested. Waiting for the requester to confirm",
        "closed": "Confirmed or closed",
    }
    labels = {"created": "Ticket created", "review": "Under review", "escalated": "Escalated", "working": "In progress", "resolved": "Resolved", "closed": "Closed"}
    times = {"created": t.get("created_at"), "review": at(reviewed), "escalated": at(esc), "working": at(worked),
             "resolved": t.get("resolved_at") if status in DONE_STATES else None, "closed": t.get("closed_at") if status == "Closed" else None}
    stages = []
    for i, k in enumerate(keys):
        state = "done" if i < idx or (k == cur == "closed") else "current" if k == cur else "upcoming"
        if k == "created":
            state = "done"
        stages.append({"key": k, "label": labels[k], "state": state, "at": times[k] if state != "upcoming" else None,
                       "detail": detail_cur[k] if state == "current" else (f"Handed to {team}" if k == "escalated" and team else None)})
    percent = 100 if cur == "closed" else round(100 * (idx + 0.5) / len(keys))
    headline = {"review": "We are looking at your ticket.", "escalated": "Your ticket is with the support team.", "working": detail_cur["working"] + ".",
                "resolved": "A fix was suggested. Please confirm if it worked.", "closed": "This ticket is closed."}[cur]
    return {"stages": stages, "current": cur, "percent": percent, "headline": headline, "reopened": int(t.get("reopen_count") or 0)}


def present(repo: Repository, detail: dict[str, Any], viewer: dict[str, Any]) -> dict[str, Any]:
    """Add comments, timeline, SLA and the actions this viewer may take; strip what an employee must not see."""
    t, staff = detail["ticket"], is_staff(viewer)
    is_owner = t.get("user_id") == viewer["user_id"]
    out = dict(detail)
    out["comments"] = [c for c in repo.list("ticket_comments", {"ticket_id": t["ticket_id"]}, "created_at", desc=False, limit=1000) if staff or not c.get("is_internal")]
    logs = detail.get("activity")
    if logs is None:
        logs = repo.list("activity_logs", {"ticket_id": t["ticket_id"]}, "timestamp", desc=False, limit=1000)
    logs = logs[:1000]
    out["timeline"] = timeline(repo, t["ticket_id"], viewer, activity=logs, comments=out["comments"])
    out["sla"] = sla_view(t)
    out["progress"] = progress(repo, t, logs=logs)
    from . import attachments  # local: keeps tracking importable on its own
    out["attachments"] = attachments.list_for(repo, t["ticket_id"])
    from . import incidents
    out["incident"] = incidents.public(repo, t.get("incident_id"))
    out["chain"] = {"level": int(t.get("escalation_level") or 0), "max": CHAIN_MAX_LEVEL, "enabled": settings.escalation_chain}
    out["assignee"] = public_user(repo.get("users", t["assigned_to"])) if t.get("assigned_to") else None
    out["feedback"] = repo.list("ticket_feedback", {"ticket_id": t["ticket_id"]}, "created_at", desc=False, limit=50)
    closed = _dt(t.get("closed_at"))
    in_window = not closed or datetime.now(timezone.utc) - closed <= timedelta(days=settings.reopen_window_days)
    out["can"] = {
        "comment": t["status"] != "Closed" and (staff or is_owner),
        "internal_note": staff and t["status"] != "Closed",
        "change_status": staff,
        "assign": staff,
        "assign_others": viewer["role"] == "admin",
        "feedback": is_owner and t["status"] in AWAITING_CONFIRMATION,
        "reopen": t["status"] == "Closed" and (staff or (is_owner and in_window)),
        "review_suggestion": staff and (detail.get("response") or {}).get("answer_tier") == "suggested" and (detail.get("response") or {}).get("review_status") == "pending",
    }
    if not staff:
        out.pop("activity", None)
        out["jira"] = None
    return out
