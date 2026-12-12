from __future__ import annotations

from typing import Any, Optional

from . import audit, drafts
from .db.repo import Repository, new_id, now_iso


class ArticleError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def submit(repo: Repository, user: dict[str, Any], title: str, content: str, category: str, ticket_id: Optional[str]) -> dict[str, Any]:
    title, content = title.strip(), content.strip()
    if category not in drafts.CATEGORIES:
        raise ArticleError("Choose a valid category.")
    if len(title) < 5 or len(content) < 40:
        raise ArticleError("Give the article a clear title and at least a few sentences of content.")
    if drafts.has_personal_details(title + " " + content):
        raise ArticleError("Remove personal details first: email addresses, phone numbers, IP addresses and ticket numbers must not appear in shared articles.")
    if ticket_id:
        t = repo.get("tickets", ticket_id)
        if not t:
            raise ArticleError("That ticket does not exist.", 404)
        if any(a["source_ticket_id"] == ticket_id and a["status"] in {"pending", "published"} for a in repo.list("kb_articles", {"source_ticket_id": ticket_id}, limit=20)):
            raise ArticleError("An article from this ticket is already waiting for review or published.", 409)
    row = repo.insert("kb_articles", {"article_id": new_id("KBA"), "title": title[:120], "content": content[:4000], "category": category, "source_ticket_id": ticket_id,
                                      "status": "pending", "drafted_by": user["user_id"], "drafted_name": user["name"], "reviewed_by": None, "review_note": None,
                                      "created_at": now_iso(), "reviewed_at": None})
    audit.record(repo, user, "article_submitted", "article", row["article_id"], {"title": row["title"], "ticket": ticket_id})
    return row


def decide(repo: Repository, admin: dict[str, Any], article_id: str, publish: bool, note: Optional[str] = None) -> dict[str, Any]:
    row = repo.get("kb_articles", article_id)
    if not row:
        raise ArticleError("Article not found.", 404)
    if row["status"] != "pending":
        raise ArticleError(f"This article was already {row['status']}.", 409)
    row = repo.update("kb_articles", article_id, {"status": "published" if publish else "rejected", "reviewed_by": admin["name"], "review_note": (note or "")[:300], "reviewed_at": now_iso()})
    audit.record(repo, admin, "article_published" if publish else "article_rejected", "article", article_id, {"title": row["title"]})
    if publish:
        from .services.knowledge import get_knowledge

        get_knowledge().refresh_approved()
    return row
