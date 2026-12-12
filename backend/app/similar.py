"""Duplicate warning: before a ticket is submitted, look for open (or not yet confirmed) tickets that describe the same problem.

The person sees their OWN similar open tickets (with a link). For other people's tickets they only see a count, so nothing
about someone else's ticket is revealed. Staff see the matching tickets."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from . import tracking
from .db.repo import Repository

THRESHOLD = 0.40      # cosine similarity on word TF-IDF; chosen by hand on a few examples, not tuned on a real dataset
WINDOW_DAYS = 14


def rank(repo: Repository, text: str, exclude: set[str] | None = None, threshold: float = THRESHOLD) -> list[tuple[float, dict[str, Any]]]:
    """Open (or not yet confirmed) tickets from the last two weeks, most similar first, above the threshold."""
    since = datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)
    pool = []
    for t in repo.list("tickets", None, "created_at", True, limit=2000):
        d = tracking._dt(t.get("created_at"))
        if t.get("source") != "demo" and t["status"] in tracking.OPEN_STATES | tracking.AWAITING_CONFIRMATION and d and d >= since and t["ticket_id"] not in (exclude or set()):
            pool.append(t)
    if not pool:
        return []
    from sklearn.feature_extraction.text import TfidfVectorizer

    docs = [f"{t['subject']} {t['subject']} {t['description']}" for t in pool]
    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit(docs + [text])
    sims = (vec.transform(docs) @ vec.transform([text]).T).toarray().ravel()
    hits = [(float(x), t) for x, t in zip(sims, pool) if x >= threshold]
    hits.sort(key=lambda h: -h[0])
    return hits


def find(repo: Repository, subject: str, description: str, user: dict[str, Any]) -> dict[str, Any]:
    text = f"{subject} {subject} {description}".strip()
    if len(text) < 12:
        return {"own": [], "others": 0, "matches": []}
    hits = rank(repo, text)
    card = lambda s, t: {"ticket_id": t["ticket_id"], "subject": t["subject"], "status": t["status"], "created_at": t["created_at"], "similarity": round(s, 2)}  # noqa: E731
    mine = [card(s, t) for s, t in hits if t.get("user_id") == user["user_id"]][:3]
    if tracking.is_staff(user):
        return {"own": mine, "others": 0, "matches": [card(s, t) for s, t in hits if t.get("user_id") != user["user_id"]][:5]}
    return {"own": mine, "others": sum(1 for _, t in hits if t.get("user_id") != user["user_id"]), "matches": []}
