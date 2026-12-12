"""AI drafts for staff: a reply to the requester, and a knowledge-base article from a solved ticket.

Both are DRAFTS. Nothing is sent or published by the model: a person reads, edits and presses the button.
Security tickets, Critical severity and access changes get a holding message only (same rule as automated answers)."""
from __future__ import annotations

import re
from typing import Any, Optional

from . import answers
from .config import settings
from .db.repo import Repository
from .services.knowledge import get_knowledge

CATEGORIES = ["Access", "Email", "Hardware", "Network", "Security", "Software", "VPN", "General IT"]
SOLVED = {"Resolved", "Closed", "AI Resolved"}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)(\+?\d[\d\s().-]{8,}\d)(?!\w)")
_IP = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")
_TICKET = re.compile(r"\bTKT-[A-Z0-9-]+\b")


def scrub(text: str, names: tuple[str, ...] = ()) -> str:
    """Remove personal details before anything is written into a shared article."""
    out = _EMAIL.sub("[email]", text or "")
    out = _PHONE.sub("[phone]", out)
    out = _IP.sub("[ip address]", out)
    out = _TICKET.sub("[ticket]", out)
    for n in names:
        for part in {n, *n.split()}:
            if len(part) >= 3:
                out = re.sub(rf"\b{re.escape(part)}\b", "the user", out, flags=re.I)
    return out


def has_personal_details(text: str) -> bool:
    return bool(_EMAIL.search(text) or _PHONE.search(text) or _IP.search(text) or _TICKET.search(text))


def _usable(raw: str) -> bool:
    """Reject empty output, the model's refusal markers, and anything too short to be a real message."""
    r = (raw or "").strip()
    return len(r) >= 25 and r.upper() != "NONE" and "UNSUPPORTED_BY_DOCUMENTATION" not in r.upper()


def _is_offline(llm: Any) -> bool:
    return str(getattr(llm, "provider", "offline")).startswith("offline")


def _steps_from(content: str, limit: int = 4) -> list[str]:
    lines = [re.sub(r"^\s*(\d+[.)]|[-*•]|step\s*\d+[:.])\s*", "", ln, flags=re.I).strip() for ln in (content or "").splitlines()]
    lines = [ln for ln in lines if len(ln) > 8]
    if len(lines) < 2:
        lines = [x.strip() for x in re.split(r"(?<=[.!?])\s+", content or "") if len(x.strip()) > 8]
    return lines[:limit]


def _first(name: Optional[str]) -> str:
    return (name or "there").split()[0]


def draft_reply(repo: Repository, ticket: dict[str, Any], staff: dict[str, Any]) -> dict[str, Any]:
    requester = repo.get("users", ticket["user_id"]) if ticket.get("user_id") else None
    hi = f"Hi {_first((requester or {}).get('name'))},"
    sign = f"\n\n{_first(staff.get('name'))}\nIT Support"
    text = f"{ticket['subject']}. {ticket['description']}"
    reason = answers.restricted_reason(ticket.get("category"), ticket.get("severity"), text)
    if reason:
        body = ("Thank you for reporting this. Because of what it involves, a member of the support team is handling it personally rather than "
                "using an automated answer. We will update you on this ticket as soon as we have more information.")
        return {"draft": f"{hi}\n\n{body}{sign}", "source": "holding", "articles": [], "note": reason}

    docs = get_knowledge().search(text, top_k=2)
    thread = [c for c in repo.list("ticket_comments", {"ticket_id": ticket["ticket_id"]}, "created_at", desc=False, limit=50) if not c.get("is_internal")][-6:]
    llm = get_knowledge().llm
    if settings.allow_ai_suggestions and not _is_offline(llm):
        convo = "\n".join(f"{c['author_name']} ({c['author_role']}): {c['body'][:500]}" for c in thread) or "(no messages yet)"
        ctx = "\n\n".join(f"[{d.title}]\n{d.content[:900]}" for d in docs) or "(no matching articles)"
        system = ("You write a short, friendly reply from an IT support engineer to an employee. Use only facts from the ticket, the conversation and the "
                  "articles. Do not promise a time, do not claim the issue is fixed, and never ask for a password or code. If articles are provided, give at most "
                  "4 numbered steps from them. If none match, ask one or two clarifying questions. Write the message body only: no greeting, no sign-off, under 150 words.")
        try:
            raw = llm.generate(system, f"Ticket: {ticket['subject']}\n{ticket['description'][:1200]}\n\nConversation:\n{convo}\n\nArticles:\n{ctx}").strip()
        except Exception:
            raw = ""
        if _usable(raw):
            return {"draft": f"{hi}\n\n{raw[:1500]}{sign}", "source": "ai", "articles": [d.title for d in docs], "note": "Written by an AI model. Check every step before you send."}
    if docs:
        steps = _steps_from(docs[0].content)
        listing = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
        body = f"Thanks for contacting IT support about \"{ticket['subject']}\". These steps usually fix this:\n\n{listing}\n\nIf this does not solve it, reply here and I will look into it further."
        note = f"No AI model is connected, so this is built from the article \"{docs[0].title}\". Check it fits this ticket."
    else:
        body = (f"Thanks for contacting IT support about \"{ticket['subject']}\". To help me look into this, could you tell me when it started, "
                "what you see on screen (an exact error message helps), and whether it happens for anyone else?")
        note = "No matching article and no AI model, so this is a standard information request."
    return {"draft": f"{hi}\n\n{body}{sign}", "source": "template", "articles": [d.title for d in docs[:1]], "note": note}


def draft_article(repo: Repository, ticket: dict[str, Any]) -> dict[str, Any]:
    """A generic how-to written from a solved ticket. Personal details are removed; the staff member edits and submits."""
    requester = repo.get("users", ticket["user_id"]) if ticket.get("user_id") else None
    names = tuple(n for n in {(requester or {}).get("name"), ticket.get("requester_name")} if n)
    comments = repo.list("ticket_comments", {"ticket_id": ticket["ticket_id"]}, "created_at", desc=False, limit=100)
    fixes = [c["body"] for c in comments if c["author_role"] != "employee" and not c.get("is_internal")]
    resp = repo.list("ticket_responses", {"ticket_id": ticket["ticket_id"]}, "generated_at", limit=1)
    verified = [s for s in ((resp[0].get("steps") or []) if resp and resp[0].get("answer_tier") in (None, "verified") else [])]
    problem = scrub(f"{ticket['subject']}. {ticket['description']}", names)[:1200]
    fix = scrub("\n".join(fixes[-4:]) or "\n".join(verified), names)[:2000]
    llm = get_knowledge().llm
    title, content, source = scrub(ticket["subject"], names)[:110], "", "template"
    if settings.allow_ai_suggestions and not _is_offline(llm) and fix:
        system = ("You turn a solved IT support ticket into a short knowledge-base article for all employees. Remove names, emails, phone numbers and "
                  "ticket numbers. Output exactly: a first line 'TITLE: <short title>', then a blank line, then 'Problem:' with one sentence, then 'Steps:' "
                  "with 3 to 6 numbered steps taken only from the fix described. Do not add steps that are not in the fix.")
        try:
            raw = llm.generate(system, f"Problem:\n{problem}\n\nFix described by support:\n{fix}").strip()
        except Exception:
            raw = ""
        m = re.match(r"\s*TITLE:\s*(.+)\n+(.*)", raw, re.S)
        if m and _usable(m.group(2)) and len(m.group(2).strip()) > 40:
            title, content, source = m.group(1).strip()[:110], scrub(m.group(2).strip()), "ai"
    if not content:
        steps = _steps_from(fix, 6)
        content = f"Problem: {problem[:300]}\n\nSteps:\n" + ("\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)) if steps else "1. (Write the steps that fixed this ticket.)")
    cat = ticket.get("category") if ticket.get("category") in CATEGORIES else "General IT"
    return {"title": title, "content": content, "category": cat, "source": source, "ticket_id": ticket["ticket_id"],
            "note": ("Written by an AI model from the ticket. " if source == "ai" else "Built from the ticket and the staff replies. ") + "Personal details were removed automatically, but read it through before you submit."}
