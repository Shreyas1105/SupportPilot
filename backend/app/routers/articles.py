from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import articles
from ..auth import admin_only, staff_only
from ..db.repo import get_repo
from ..schemas import ArticleDecision, ArticleSubmit

router = APIRouter(prefix="/api/v1/articles", tags=["articles"])


def _run(fn, *a, **k):
    try:
        return fn(*a, **k)
    except articles.ArticleError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("")
def list_articles(status: str = Query("pending", pattern="^(pending|published|rejected|all)$"), user=Depends(staff_only)):
    repo = get_repo()
    rows = repo.list("kb_articles", None if status == "all" else {"status": status}, "created_at", True, limit=300)
    return {"items": rows, "pending": repo.count("kb_articles", {"status": "pending"})}


@router.post("", status_code=201)
def submit(body: ArticleSubmit, user=Depends(staff_only)):
    return _run(articles.submit, get_repo(), user, body.title, body.content, body.category, body.ticket_id)


@router.post("/{article_id}/publish")
def publish(article_id: str, body: Optional[ArticleDecision] = None, user=Depends(admin_only)):
    return _run(articles.decide, get_repo(), user, article_id, True, body.note if body else None)


@router.post("/{article_id}/reject")
def reject(article_id: str, body: Optional[ArticleDecision] = None, user=Depends(admin_only)):
    return _run(articles.decide, get_repo(), user, article_id, False, body.note if body else None)
