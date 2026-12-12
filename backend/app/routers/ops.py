from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from ..auth import admin_only, staff_only
from ..config import settings
from ..db.repo import get_repo
from .. import tracking
from ..integrations import inbox
from ..integrations.errors import IntegrationError
from ..integrations.jira import JiraClient
from ..integrations.notifier import Notifier
from ..services.classifier import get_classifier
from ..services.knowledge import get_knowledge

router = APIRouter(prefix="/api/v1", tags=["operations"])


@router.get("/health")
def health():
    repo, kb = get_repo(), get_knowledge()
    return {"status": "ok", "database": repo.backend, "retrieval": kb.mode, "llm_provider": kb.llm.provider,
            "llm_model": kb.llm.model_name, "category_model_loaded": get_classifier().ready,
            "jira_configured": settings.jira_configured, "email_configured": settings.smtp_configured,
            "inbox_configured": settings.imap_configured}


@router.get("/agents/runs")
def agent_runs(ticket_id: Optional[str] = None, limit: int = 60, user=Depends(staff_only)):
    repo = get_repo()
    rows = repo.list("agent_runs", {"ticket_id": ticket_id} if ticket_id else None, "started_at", True, limit)
    return {"items": rows}


@router.get("/integrations")
def integrations(user=Depends(staff_only)):
    repo = get_repo()
    jira = repo.list("jira_tickets", order_by="last_updated", limit=25)
    mail = repo.list("notifications", order_by="created_at", limit=25)
    kb = get_knowledge()
    failed_mail = sum(1 for n in repo.list("notifications", limit=1000) if str(n.get("status", "")).startswith("failed"))
    have = {r["ticket_id"] for r in repo.list("jira_tickets", limit=5000)}
    unsynced = sum(1 for t in repo.list("tickets", limit=5000) if t["ticket_id"] not in have and t.get("source") != "demo") if settings.jira_configured else 0
    return {
        "jira": {"configured": settings.jira_configured, "base_url": settings.jira_base_url, "project": settings.jira_project_key,
                 "total": repo.count("jira_tickets"), "tickets_without_issue": unsynced, "items": jira},
        "email": {"configured": settings.smtp_configured, "from": settings.sender_address, "total": repo.count("notifications"),
                  "failed": failed_mail, "items": mail},
        "inbox": {"configured": settings.imap_configured, "mailbox": settings.imap_user, "folder": settings.imap_folder,
                  "polling": bool(inbox.STATUS["running"]), "interval_seconds": settings.inbox_poll_seconds,
                  "last_run": inbox.STATUS["last_run"], "last_error": inbox.STATUS["last_error"], "last_result": inbox.STATUS["last_result"],
                  "tickets_created": repo.count("tickets", {"source": "email"}), "recent": repo.list("inbound_emails", order_by="received_at", limit=15)},
        "llm": {"provider": kb.llm.provider, "model": kb.llm.model_name},
        "vector_store": {"mode": kb.mode, "articles": len(kb.list_articles())},
        "database": {"backend": repo.backend},
    }


@router.post("/integrations/check")
def check_integrations(user=Depends(admin_only)):
    repo = get_repo()
    return {"jira": JiraClient(repo).check(), "email": Notifier(repo).check(), "inbox": inbox.check()}


@router.post("/integrations/retry")
def retry_integrations(user=Depends(staff_only)):
    repo = get_repo()
    return {"jira": JiraClient(repo).sync_missing(), "email": Notifier(repo).retry_failed()}


@router.post("/inbox/poll")
def poll_inbox(user=Depends(staff_only)):
    try:
        return inbox.poll_and_record()
    except IntegrationError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/analytics/summary")
def summary(days: int = 14, user=Depends(staff_only)):
    repo = get_repo()
    tickets = repo.list("tickets", order_by="created_at", limit=5000)
    responses = repo.list("ticket_responses", limit=5000)
    escalations = repo.list("escalations", limit=5000)
    runs = repo.list("agent_runs", limit=5000)
    total = len(tickets)
    ai = sum(1 for t in tickets if t.get("resolution_type") == "ai")
    esc = sum(1 for t in tickets if t.get("status") == "Escalated" or t.get("resolution_type") == "human")

    today = datetime.now(timezone.utc).date()
    volume = defaultdict(int)
    for t in tickets:
        volume[str(t["created_at"])[:10]] += 1
    series = [{"date": str(today - timedelta(days=i)), "tickets": volume.get(str(today - timedelta(days=i)), 0)} for i in range(days - 1, -1, -1)]

    by_agent = defaultdict(list)
    for r in runs:
        by_agent[r["agent_name"]].append(r["duration_ms"] or 0)
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else 0.0 

    def dist(key):
        return [{"name": k or "Unknown", "value": v} for k, v in Counter(t.get(key) for t in tickets).most_common()]

    return {
        "totals": {"tickets": total, "ai_resolved": ai, "escalated": esc, "open": sum(1 for t in tickets if t["status"] in tracking.OPEN_STATES),
                   "automation_rate": round(ai / total, 4) if total else 0.0, "escalation_rate": round(esc / total, 4) if total else 0.0},
        "avg_confidence": avg([r["confidence_score"] for r in responses if r.get("confidence_score") is not None]),
        "avg_response_ms": avg([r["processing_time_ms"] for r in responses if r.get("processing_time_ms") is not None]),
        "volume": series, "by_category": dist("category"), "by_priority": dist("priority"), "by_severity": dist("severity"), "by_status": dist("status"),
        "escalations_by_team": [{"name": k, "value": v} for k, v in Counter(e["assigned_team"] for e in escalations).most_common()],
        "escalation_status": [{"name": k, "value": v} for k, v in Counter(e["status"] for e in escalations).most_common()],
        "agent_latency_ms": [{"name": k, "value": avg(v), "runs": len(v)} for k, v in by_agent.items()],
        "recent_escalations": escalations[-8:][::-1],
        "tracking": _tracking_stats(repo, tickets),
    }


def _tracking_stats(repo, tickets) -> dict:
    fb = repo.list("ticket_feedback", limit=5000)
    by_id = {t["ticket_id"]: t for t in tickets}
    fixed, need = sum(f["outcome"] == "fixed" for f in fb), sum(f["outcome"] == "need_help" for f in fb)
    ratings = [f["rating"] for f in fb if f.get("rating")]
    verified = [f for f in fb if (by_id.get(f["ticket_id"]) or {}).get("answer_tier") == "verified"]
    v_fixed = sum(f["outcome"] == "fixed" for f in verified)
    slas = [tracking.sla_view(t)["state"] for t in tickets if t["status"] != "Processing"]
    judged = [x for x in slas if x in {"met", "missed", "breached"}]
    open_t = [t for t in tickets if t["status"] in tracking.OPEN_STATES]
    load = Counter(t.get("assigned_name") for t in open_t if t.get("assigned_to"))
    ratio = lambda a, b: round(a / b, 4) if b else None  # noqa: E731
    return {
        "confirmed_fixed": fixed, "need_help": need, "auto_closed": sum(t.get("feedback_outcome") == "auto_closed" for t in tickets),
        "confirmation_rate": ratio(fixed, fixed + need), "verified_answer_success": ratio(v_fixed, len(verified)),
        "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None, "ratings": len(ratings),
        "reopened_tickets": sum(int(t.get("reopen_count") or 0) > 0 for t in tickets), "reopen_rate": ratio(sum(int(t.get("reopen_count") or 0) > 0 for t in tickets), len(tickets)),
        "sla_compliance": ratio(sum(x == "met" for x in judged), len(judged)), "sla_breached_open": sum(x == "breached" for x, t in zip(slas, tickets) if t["status"] in tracking.OPEN_STATES),
        "sla_at_risk": sum(x == "at_risk" for x in slas), "unassigned_open": sum(not t.get("assigned_to") for t in open_t),
        "workload": [{"name": k, "value": v} for k, v in load.most_common()],
        "answer_tiers": [{"name": k, "value": v} for k, v in Counter(t.get("answer_tier") or "unknown" for t in tickets).most_common()],
        "chain_escalations": sum(int(t.get("escalation_level") or 0) > 0 for t in tickets),
        "awaiting_confirmation": sum(t["status"] in tracking.AWAITING_CONFIRMATION for t in tickets),
    }
