from __future__ import annotations

from typing import Any, Optional

import requests

from ..config import settings
from ..db.repo import Repository, new_id, now_iso
from .errors import IntegrationError

PRIORITY_MAP = {"Critical": "Highest", "High": "High", "Medium": "Medium", "Low": "Low"}
TIMEOUT = 20


def _doc(text: str) -> dict[str, Any]:
    """Atlassian Document Format: one paragraph per line."""
    paragraphs = [{"type": "paragraph", "content": [{"type": "text", "text": line}]} for line in text.split("\n") if line.strip()]
    return {"type": "doc", "version": 1, "content": paragraphs or [{"type": "paragraph", "content": []}]}


class JiraClient:
    def __init__(self, repo: Repository):
        self.repo = repo

    @property
    def configured(self) -> bool:
        return settings.jira_configured

    # ---- HTTP ----
    def _call(self, method: str, path: str, **kw) -> requests.Response:
        try:
            r = requests.request(method, f"{settings.jira_base_url}{path}", auth=(settings.jira_email, settings.jira_api_token),
                                 headers={"Accept": "application/json"}, timeout=TIMEOUT, **kw)
        except requests.RequestException as exc:
            raise IntegrationError(f"Could not reach Jira: {type(exc).__name__}") from exc
        if r.status_code >= 400:
            detail = ""
            try:
                j = r.json()
                detail = "; ".join([*j.get("errorMessages", []), *[f"{k}: {v}" for k, v in (j.get("errors") or {}).items()]])
            except ValueError:
                pass
            hint = {401: "check JIRA_EMAIL and JIRA_API_TOKEN", 403: "this account lacks permission in the project",
                    404: "check JIRA_BASE_URL and JIRA_PROJECT_KEY"}.get(r.status_code, "")
            raise IntegrationError(f"Jira returned {r.status_code}. {detail}{' (' + hint + ')' if hint else ''}".strip())
        return r

    def create_issue(self, ticket: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Create a Jira issue for the ticket. Returns None if Jira is not configured. Raises IntegrationError on failure."""
        if not self.configured:
            return None
        existing = self.repo.list("jira_tickets", {"ticket_id": ticket["ticket_id"]}, limit=1)
        if existing: 
            return existing[0]
        text = (f"{ticket['description']}\n\nSupportPilot ticket: {ticket['ticket_id']}\n"
                f"Category: {ticket.get('category')} | Priority: {ticket.get('priority')} | Severity: {ticket.get('severity')}")
        fields: dict[str, Any] = {
            "project": {"key": settings.jira_project_key},
            "summary": f"[{ticket.get('category', 'IT')}] {ticket['subject']}"[:250],
            "issuetype": {"name": settings.jira_issue_type},
            "description": _doc(text),
            "labels": ["supportpilot", str(ticket.get("category", "general")).lower().replace(" ", "-")],
        }
        if ticket.get("priority") in PRIORITY_MAP:
            fields["priority"] = {"name": PRIORITY_MAP[ticket["priority"]]}
        try:
            r = self._call("POST", "/rest/api/3/issue", json={"fields": fields})
        except IntegrationError as exc:
            if "priority" in str(exc).lower() and "priority" in fields: 
                fields.pop("priority")
                r = self._call("POST", "/rest/api/3/issue", json={"fields": fields})
            else:
                raise
        key = r.json()["key"]
        return self.repo.insert("jira_tickets", {
            "jira_id": new_id("JRA"), "ticket_id": ticket["ticket_id"], "jira_issue_key": key, "jira_status": self._status(key) or "To Do",
            "jira_url": f"{settings.jira_base_url}/browse/{key}", "mode": "jira-cloud", "last_updated": now_iso()})

    def update_status(self, ticket_id: str, status: str, comment: str | None = None) -> Optional[dict[str, Any]]:
        if not self.configured:
            return None
        rows = self.repo.list("jira_tickets", {"ticket_id": ticket_id}, limit=1)
        if not rows:
            return None
        row = rows[0]
        base = f"/rest/api/3/issue/{row['jira_issue_key']}"
        if comment:
            self._call("POST", f"{base}/comment", json={"body": _doc(comment)})
        current = self._status(row["jira_issue_key"])
        if current and current.lower() != status.lower():
            transitions = self._call("GET", f"{base}/transitions").json().get("transitions", [])
            match = next((t for t in transitions if t["to"]["name"].lower() == status.lower() or t["name"].lower() == status.lower()), None)
            if not match:
                names = ", ".join(sorted({t["to"]["name"] for t in transitions})) or "none"
                raise IntegrationError(f"Jira workflow has no transition to '{status}' from '{current}' (available: {names}).")
            self._call("POST", f"{base}/transitions", json={"transition": {"id": match["id"]}})
        return self.repo.update("jira_tickets", row["jira_id"], {"jira_status": self._status(row["jira_issue_key"]) or status, "last_updated": now_iso()})

    def add_comment(self, ticket_id: str, text: str) -> bool:
        rows = self.repo.list("jira_tickets", {"ticket_id": ticket_id}, limit=1)
        if not rows or not self.configured:
            return False
        self._call("POST", f"/rest/api/3/issue/{rows[0]['jira_issue_key']}/comment", json={"body": _doc(text)})
        return True

    def _status(self, key: str) -> Optional[str]:
        try:
            return self._call("GET", f"/rest/api/3/issue/{key}", params={"fields": "status"}).json()["fields"]["status"]["name"]
        except (IntegrationError, KeyError, ValueError):
            return None

    def check(self) -> dict[str, Any]:
        if not self.configured:
            return {"ok": False, "message": "Not configured. Set JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN and JIRA_PROJECT_KEY."}
        try:
            me = self._call("GET", "/rest/api/3/myself").json()
            self._call("GET", f"/rest/api/3/project/{settings.jira_project_key}")
            return {"ok": True, "message": f"Connected as {me.get('displayName') or me.get('emailAddress') or settings.jira_email}."}
        except IntegrationError as exc:
            return {"ok": False, "message": str(exc)}

    def sync_missing(self, limit: int = 100) -> dict[str, int]:
        done = failed = 0
        if not self.configured:
            return {"created": 0, "failed": 0}
        have = {r["ticket_id"] for r in self.repo.list("jira_tickets", limit=5000)}
        for t in self.repo.list("tickets", order_by="created_at", limit=limit):
            if t["ticket_id"] in have or t.get("source") == "demo":
                continue
            try:
                self.create_issue(t)
                target = {"AI Resolved": "Done", "Resolved": "Done", "Closed": "Done", "Escalated": "In Progress", "In Progress": "In Progress"}.get(t["status"])
                if target:
                    self.update_status(t["ticket_id"], target)
                done += 1
            except IntegrationError:
                failed += 1
        return {"created": done, "failed": failed}
