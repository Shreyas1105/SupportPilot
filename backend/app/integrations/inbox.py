from __future__ import annotations

import imaplib
import re
import threading
import time
from email import message_from_bytes, policy
from email.utils import parseaddr
from html.parser import HTMLParser
from typing import Any, Optional

from ..config import settings
from ..db.repo import Repository, get_repo, new_id, now_iso
from .errors import IntegrationError

TICKET_ID_RX = re.compile(r"\bTKT-\d{8}-[A-Z0-9]{6}\b")
AUTO_SUBJECT_RX = re.compile(r"^(auto(matic)? reply|automatic reply|out of office|undeliverable|delivery status|mail delivery|returned mail)", re.I)
REPLY_CUT_RX = re.compile(r"^(on .{5,120} wrote:|-{2,}\s*original message\s*-{2,}|from:\s.+|>.*)$", re.I)

STATUS: dict[str, Any] = {"running": False, "last_run": None, "last_error": None, "last_result": None, "total_tickets": 0}
_lock = threading.Lock()


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self._skip += 1
        if tag in {"br", "p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _body_text(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_type() == "text/html":
        p = _Text()
        p.feed(text)
        text = "".join(p.parts)
    lines = []
    for line in text.replace("\r", "").split("\n"):
        if REPLY_CUT_RX.match(line.strip()) and lines:
            break  # drop quoted history
        lines.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:5000]


def _skip_reason(msg, sender: str) -> Optional[str]:
    own = {a.lower() for a in (settings.sender_address, settings.imap_user) if a}
    if sender in own:
        return "sent by our own address"
    if str(msg.get("Auto-Submitted", "no")).lower() != "no" or str(msg.get("Precedence", "")).lower() in {"bulk", "junk", "list"} \
            or msg.get("X-Auto-Response-Suppress") or msg.get("List-Id") or msg.get("X-Autoreply") or msg.get("X-Autorespond") \
            or msg.get("List-Unsubscribe") or msg.get("X-Mailchimp-ID") or msg.get("Feedback-ID"):
        return "automatic message"
    if AUTO_SUBJECT_RX.match(str(msg.get("Subject", "")).strip()) or sender.startswith(("mailer-daemon@", "postmaster@", "no-reply@", "noreply@", "donotreply@", "do-not-reply@", "newsletter@", "notifications@", "notification@", "marketing@", "news@", "updates@", "alerts@", "info@", "hello@", "team@")):
        return "automatic message"
    if settings.inbox_allowed_domains and sender.split("@")[-1] not in settings.inbox_allowed_domains:
        return "sender domain not allowed"
    if settings.inbox_require_auth:
        results = " ".join(str(h) for h in msg.get_all("Authentication-Results", [])).lower()
        if not re.search(r"\b(dkim|spf)=pass\b", results):
            return "sender not verified (no SPF/DKIM pass from the mail provider)"
    return None


def _connect() -> imaplib.IMAP4:
    try:
        cls = imaplib.IMAP4_SSL if settings.imap_security != "none" else imaplib.IMAP4
        conn = cls(settings.imap_host, settings.imap_port, timeout=30) if cls is imaplib.IMAP4 else cls(settings.imap_host, settings.imap_port)
        conn.login(settings.imap_user, settings.imap_password)
        status, _ = conn.select(settings.imap_folder)
        if status != "OK":
            raise IntegrationError(f"Mailbox folder '{settings.imap_folder}' could not be opened.")
        return conn
    except imaplib.IMAP4.error as exc:
        raise IntegrationError(f"Mailbox login failed: {str(exc)[:120]}. Gmail needs IMAP enabled and an app password.") from exc
    except OSError as exc:
        hint = (" The address could not be found: check IMAP_HOST (Gmail is imap.gmail.com) for typos and extra characters, and that this computer is online."
                if isinstance(exc, __import__("socket").gaierror) else " Check IMAP_PORT (993 for ssl) and that your network allows it.")
        raise IntegrationError(f"Could not reach the mail server {settings.imap_host}:{settings.imap_port} ({type(exc).__name__}).{hint}") from exc


def check() -> dict[str, Any]:
    if not settings.imap_configured:
        return {"ok": False, "message": "Not configured. Set IMAP_HOST, IMAP_USER and IMAP_PASSWORD."}
    try:
        conn = _connect()
        conn.logout()
        return {"ok": True, "message": f"Connected to {settings.imap_host} as {settings.imap_user}."}
    except IntegrationError as exc:
        return {"ok": False, "message": str(exc)}


def _handle(repo: Repository, msg, mid: str) -> dict[str, Any]:
    from .. import pipeline, tracking
    from ..db.repo import public_user

    name, sender = parseaddr(str(msg.get("From", "")))
    sender = sender.strip().lower()
    subject = re.sub(r"\s+", " ", str(msg.get("Subject", "")).strip())
    reason = _skip_reason(msg, sender) if sender else "no sender address"
    if reason:
        return {"outcome": f"skipped: {reason}", "ticket_id": None, "sender": sender, "subject": subject}
    account = repo.lookup("users", "email", "email,deleted_at", [sender]).get(sender)
    if account and account.get("deleted_at"):
        return {"outcome": "skipped: inactive account", "ticket_id": None, "sender": sender, "subject": subject}
    if not settings.inbox_accept_unknown and not account:
        return {"outcome": "skipped: sender has no SupportPilot account", "ticket_id": None, "sender": sender, "subject": subject}
    body = _body_text(msg)
    clean_subject = re.sub(r"^((re|fw|fwd)\s*:\s*)+", "", subject, flags=re.I).strip() or "(no subject)"
    ref = TICKET_ID_RX.search(subject) or TICKET_ID_RX.search(str(msg.get("In-Reply-To", "")) + " " + str(msg.get("References", "")))
    existing = repo.get("tickets", ref.group(0)) if ref else None

    if existing:
        owner = repo.get("users", existing["user_id"]) if existing.get("user_id") else None
        if not owner or owner["email"].lower() != sender:
            return {"outcome": "skipped: reply from someone other than the requester", "ticket_id": existing["ticket_id"], "sender": sender, "subject": subject}
        tid, status = existing["ticket_id"], existing["status"]
        author = public_user(owner)
        try:
            if status in tracking.AWAITING_CONFIRMATION:
                tracking.submit_feedback(repo, tid, author, "need_help", comment=body[:2000] or "Replied by email.")
                outcome = "reply escalated the ticket" if status == "AI Resolved" else "reply reopened the ticket"
                return {"outcome": outcome, "ticket_id": tid, "sender": sender, "subject": subject}
            if status == "Closed":
                tracking.reopen(repo, tid, author, body[:1000] or "Replied by email.")
                return {"outcome": "reply reopened the ticket", "ticket_id": tid, "sender": sender, "subject": subject}
            tracking.add_comment(repo, tid, author, body or "(empty reply)", via="email")
            return {"outcome": "reply added to the ticket", "ticket_id": tid, "sender": sender, "subject": subject}
        except tracking.TrackingError:
            existing = None

    display = name.strip() or sender.split("@")[0].replace(".", " ").title()
    detail = pipeline.process_ticket(repo, subject=clean_subject[:200], description=body or clean_subject, requester_name=display[:100],
                                     requester_email=sender, source="email")
    return {"outcome": "ticket created", "ticket_id": detail["ticket"]["ticket_id"], "sender": sender, "subject": subject}


def poll_once(repo: Optional[Repository] = None) -> dict[str, Any]:
    """Read unread mail once. Raises IntegrationError if the mailbox cannot be read."""
    repo = repo or get_repo()
    result = {"checked": 0, "tickets": 0, "replies": 0, "skipped": 0, "duplicates": 0, "failed": 0, "details": []}
    if not settings.imap_configured:
        raise IntegrationError("Inbound email is not configured. Set IMAP_HOST, IMAP_USER and IMAP_PASSWORD.")
    with _lock:
        conn = _connect()
        try:
            status, data = conn.search(None, "UNSEEN")
            if status != "OK":
                raise IntegrationError("The mailbox search failed.")
            for num in data[0].split()[: settings.inbox_max_per_poll]:
                status, parts = conn.fetch(num, "(BODY.PEEK[])")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), None) if status == "OK" else None
                if not raw:
                    continue
                msg = message_from_bytes(raw, policy=policy.default)
                mid = str(msg.get("Message-ID", "")).strip() or f"nomid-{hash(raw)}"
                result["checked"] += 1
                if repo.get("inbound_emails", mid):
                    result["duplicates"] += 1
                    conn.store(num, "+FLAGS", "\\Seen")
                    continue
                try:
                    out = _handle(repo, msg, mid)
                except Exception as exc:
                    result["failed"] += 1
                    result["details"].append({"outcome": f"failed: {type(exc).__name__}: {exc}"[:200], "subject": str(msg.get("Subject", ""))})
                    continue
                repo.insert("inbound_emails", {"message_id": mid, "ticket_id": out["ticket_id"], "sender": out["sender"],
                                               "subject": out["subject"][:200], "outcome": out["outcome"], "received_at": now_iso()})
                conn.store(num, "+FLAGS", "\\Seen")
                key = "tickets" if out["outcome"] == "ticket created" else "replies" if out["outcome"].startswith("reply") else "skipped"
                result[key] += 1
                result["details"].append(out)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
    return result


def _record(res: Optional[dict[str, Any]], err: Optional[str]) -> None:
    STATUS["last_run"], STATUS["last_error"] = now_iso(), err
    if res is not None:
        STATUS["last_result"] = {k: v for k, v in res.items() if k != "details"}
        STATUS["total_tickets"] += res["tickets"]


def poll_and_record() -> dict[str, Any]:
    try:
        res = poll_once()
        _record(res, None)
        return res
    except IntegrationError as exc:
        _record(None, str(exc))
        raise


def start_background() -> bool:
    if not settings.imap_configured or settings.inbox_poll_seconds <= 0 or STATUS["running"]:
        return False
    STATUS["running"] = True

    def loop():
        while True:
            try:
                poll_and_record()
            except Exception as exc:
                _record(None, str(exc)[:200])
            time.sleep(settings.inbox_poll_seconds)

    threading.Thread(target=loop, name="inbox-poller", daemon=True).start()
    return True
