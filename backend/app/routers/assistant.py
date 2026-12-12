"""Interpret one support request. Only the existing authenticated ticket routes write data."""
from __future__ import annotations

import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..auth import current_user
from ..db.repo import get_repo
from ..schemas import CommentCreate, StatusUpdate, TicketCreate
from ..services.knowledge import get_knowledge
from .tickets import _load

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])
ID_PATTERN = r"TKT-\d{8}-[A-Z0-9]{6}"
TICKET_ID = re.compile(r"\b" + ID_PATTERN + r"\b", re.I)
STATUSES = ("In Progress", "Awaiting Requester", "Escalated", "Resolved", "Closed", "Open")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    next_input: Literal['issue'] | None = None
    focus: str | None = Field(None, pattern=f"^{ID_PATTERN}$")


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["list", "status", "create", "comment", "set_status", "search", "help"]
    text: str = Field("", max_length=4000)
    status: str = Field("", max_length=32)
    scope: Literal["mine", "visible", "assigned"] = "mine"


def local_intent(message: str) -> Intent:
    phrase = re.sub(r"^(?:please\s+|can you\s+|could you\s+)+", "", message.strip(), flags=re.I)
    if re.fullmatch(r"(?:help|hi|hello|what can you do)[?!. ]*", phrase, re.I):
        return Intent(action="help")
    create = re.fullmatch(r"(?:create|open|submit|file|raise|log)\s+(?:(?:a|an|new|support|it)\s+)*ticket\b\s*(?:for\b|about\b|because\b)?[\s:–-]*(.*)", phrase, re.I | re.S)
    if create:
        return Intent(action="create", text=create[1].strip())
    comment = re.fullmatch(r"(?:add\s+(?:a\s+)?comment|comment|reply)(?:\s+(?:on|to))?(?:\s+(?:this ticket|it|" + ID_PATTERN + r"))?\s*:\s*(.+)", phrase, re.I | re.S)
    if comment:
        return Intent(action="comment", text=comment[1].strip())
    for status in STATUSES:
        if re.fullmatch(r"(?:set|mark|change|move)\s+(?:this ticket|it|" + ID_PATTERN + r")\s+(?:as\s+|to\s+)?" + status + r"[.!]?", phrase, re.I):
            return Intent(action="set_status", status=status)
    if re.fullmatch(r"(?:(?:show|list|view)\s+)?(?:(?:me|the)\s+)?(?:my\s+|all\s+|recent\s+)?tickets(?:\s+assigned to me)?[?.! ]*", phrase, re.I):
        scope = "assigned" if "assigned to me" in phrase.lower() else "mine" if "my" in phrase.lower() else "visible"
        return Intent(action="list", scope=scope)
    if TICKET_ID.fullmatch(phrase) or re.search(r"\b(?:status|check|track|show)\b", phrase, re.I) and (TICKET_ID.search(phrase) or re.search(r"\b(?:it|this ticket|status)\b", phrase, re.I)):
        return Intent(action="status")
    return Intent(action="search", text=phrase)


def interpret(message: str, focus: str | None, llm) -> Intent:
    local = local_intent(message)
    # These commands match the entire message and need no model interpretation.
    if local.action in {"list", "help"} or TICKET_ID.fullmatch(message.strip()) or message.strip().lower() == "create a ticket":
        return local
    if llm.provider not in {"offline", "offline-fallback"}:
        system = (
            "Map one IT helpdesk request to JSON with keys action, text, status, scope. "
            "Actions: list, status (read one ticket), create, comment (public reply), "
            "set_status, search (troubleshooting), help (ambiguous or unsupported). "
            "Only choose a write action when explicitly requested. For create and comment copy "
            "the user's issue or reply verbatim into text. Do not invent details. For search put the "
            "query in text. status must be empty or one of " + ", ".join(STATUSES) + ". "
            "scope is mine for tickets I submitted, assigned for work assigned to me, visible for all. "
            "Return JSON only. Ticket references are resolved by the server."
        )
        try:
            raw = llm.generate(system, json.dumps({"message": message, "current_ticket": focus}))
            return Intent.model_validate_json(re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", raw.strip(), flags=re.I))
        except (ValueError, TypeError, RuntimeError):
            pass
    return local


def summary(t):
    return {k: t.get(k) for k in ("ticket_id", "subject", "status", "priority", "assigned_name")}


@router.post("")
def chat(body: ChatRequest, user=Depends(current_user)):
    message = body.message.strip()
    if not message:
        raise HTTPException(422, "Enter a message.")
    kb = get_knowledge()
    if body.next_input == "issue" and message.casefold() == "cancel":
        return {"message": "Cancelled."}
    intent = Intent(action="create", text=message) if body.next_input == "issue" else interpret(message, body.focus, kb.llm)
    staff = user["role"] in {"admin", "support_engineer"}
    if intent.action == "list":
        where = {}
        if not staff or intent.scope == "mine":
            where["user_id"] = user["user_id"]
        if intent.scope == "assigned":
            if not staff:
                return {"message": "Only support staff can have tickets assigned to them."}
            where["assigned_to"] = user["user_id"]
        rows = get_repo().list("tickets", where, "created_at", True, limit=10)
        return {"message": "Your latest matching tickets (up to 10)." if rows else "No matching tickets yet.",
                "tickets": [summary(t) for t in rows]}
    if intent.action == "create":
        if len(" ".join(intent.text.split())) < 10:
            return {"message": "What problem should I put in the ticket? Describe it in at least 10 characters, or type Cancel.", "next_input": "issue"}
        data = TicketCreate(subject=" ".join(intent.text.split())[:200], description=intent.text.strip())
        return {"message": "Review this ticket before submitting.", "action": {"kind": "create", "subject": data.subject, "description": data.description}}
    if intent.action in {"status", "comment", "set_status"}:
        ids = set(t.upper() for t in TICKET_ID.findall(message))
        if len(ids) > 1:
            return {"message": "Choose one ticket at a time."}
        tid = next(iter(ids), body.focus)
        if not tid:
            return {"message": "Include the ticket number in your request. You can find it by asking “Show my tickets”."}
        ticket = _load(tid, user)
        result = {"tickets": [summary(ticket)], "focus": tid}
        if intent.action == "status":
            owner = ticket.get("assigned_name") or "Unassigned"
            return {**result, "message": f"{ticket['status']} · {owner}"}
        if intent.action == "set_status":
            if not staff:
                raise HTTPException(403, "Only support staff can change ticket status.")
            if intent.status not in STATUSES:
                return {"message": "Choose a status from " + ", ".join(STATUSES) + "."}
            action = {"kind": "set_status", "ticket_id": tid, "status": StatusUpdate(status=intent.status).status}
        else:
            if not intent.text.strip():
                return {"message": "Include the reply text after a colon."}
            action = {"kind": "comment", "ticket_id": tid, "body": CommentCreate(body=intent.text.strip()).body}
        return {**result, "message": "Review this change before applying it.", "action": action}
    if intent.action == "search":
        docs = kb.search(intent.text or message, top_k=1)
        if docs:
            doc = docs[0]
            return {"message": doc.content, "source": doc.title}
    return {"message": "I can show your tickets, check a ticket’s status, post a reply, create a ticket, or look up troubleshooting steps." +
            (" You can also ask me to change a ticket’s status." if staff else "")}
