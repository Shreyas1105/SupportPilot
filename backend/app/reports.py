"""Weekly executive summary: plain-language, one page, built only from real ticket data (no LLM, nothing invented)."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from . import tracking
from .config import settings
from .db.repo import Repository, new_id, now_iso
from .integrations.notifier import Notifier


def _in(t: dict[str, Any], start: datetime, end: datetime) -> bool:
    d = tracking._dt(t.get("created_at"))
    return bool(d and start <= d < end)


def _pct(a: int, b: int) -> Optional[float]:
    return round(100 * a / b, 1) if b else None


def _change(now: int, before: int) -> str:
    if not before:
        return "no tickets in the period before"
    diff = round(100 * (now - before) / before)
    return f"{'up' if diff > 0 else 'down' if diff < 0 else 'unchanged'}{'' if diff == 0 else f' {abs(diff)}%'} from {before}"


def build_report(repo: Repository, days: int = 7, now: Optional[datetime] = None) -> dict[str, Any]:
    days = max(1, min(int(days), 90))
    now = now or datetime.now(timezone.utc)
    start, prev_start = now - timedelta(days=days), now - timedelta(days=2 * days)
    allt = [t for t in repo.list("tickets", limit=20000) if t.get("source") != "demo"]
    cur = [t for t in allt if _in(t, start, now)]
    prev = [t for t in allt if _in(t, prev_start, start)]
    ids = {t["ticket_id"] for t in cur}

    cats, pcats = Counter(t.get("category") or "Other" for t in cur), Counter(t.get("category") or "Other" for t in prev)
    trends = [{"category": c, "count": n, "previous": pcats.get(c, 0), "change": n - pcats.get(c, 0)} for c, n in cats.most_common()]
    tiers = Counter(t.get("answer_tier") or "none" for t in cur)
    judged = [tracking.sla_view(t)["state"] for t in cur if t["status"] != "Processing"]
    sla_done = [s for s in judged if s in {"met", "missed", "breached"}]
    sla_pct = _pct(sum(s == "met" for s in sla_done), len(sla_done))
    breached_open = [t for t in cur if t["status"] in tracking.OPEN_STATES and tracking.sla_view(t)["state"] == "breached"]
    open_all = [t for t in allt if t["status"] in tracking.OPEN_STATES]
    unassigned = sum(not t.get("assigned_to") for t in open_all)
    fb = [f for f in repo.list("ticket_feedback", limit=20000) if f["ticket_id"] in ids]
    fixed, need = sum(f["outcome"] == "fixed" for f in fb), sum(f["outcome"] == "need_help" for f in fb)
    ratings = [f["rating"] for f in fb if f.get("rating")]
    avg = round(sum(ratings) / len(ratings), 2) if ratings else None
    reopened = sum(int(t.get("reopen_count") or 0) > 0 for t in cur)
    chained = sum(int(t.get("escalation_level") or 0) > 0 for t in cur)
    critical = sum(t.get("priority") in {"Critical", "High"} for t in cur)
    resolved = sum(t["status"] in tracking.DONE_STATES for t in cur)

    wins, risks = [], []
    if cur and sla_pct is not None and sla_pct >= 90:
        wins.append(f"{sla_pct}% of tickets met their response and resolution targets.")
    if fixed:
        wins.append(f"{fixed} ticket{'s' if fixed != 1 else ''} confirmed fixed by the person who raised them.")
    if avg is not None and avg >= 4:
        wins.append(f"Average satisfaction rating is {avg} out of 5.")
    if tiers.get("verified"):
        wins.append(f"{tiers['verified']} ticket{'s' if tiers['verified'] != 1 else ''} were answered from approved knowledge articles.")
    if cur and len(cur) < len(prev):
        wins.append("Ticket volume is lower than the period before.")
    if sla_pct is not None and sla_pct < 80:
        risks.append(f"Only {sla_pct}% of tickets met their targets.")
    if breached_open:
        risks.append(f"{len(breached_open)} open ticket{'s are' if len(breached_open) != 1 else ' is'} already past the deadline.")
    if unassigned:
        risks.append(f"{unassigned} open ticket{'s have' if unassigned != 1 else ' has'} no owner.")
    if need:
        risks.append(f"{need} requester{'s' if need != 1 else ''} said the suggested answer did not help.")
    if reopened:
        risks.append(f"{reopened} ticket{'s were' if reopened != 1 else ' was'} reopened after being closed.")
    if chained:
        risks.append(f"{chained} ticket{'s' if chained != 1 else ''} had no reply in time and moved up the escalation chain.")
    if prev and len(cur) > len(prev) * 1.25 and len(cur) - len(prev) >= 3:
        risks.append("Ticket volume rose by more than a quarter.")
    for tr in trends[:3]:
        if tr["previous"] and tr["change"] >= 3 and tr["count"] >= tr["previous"] * 1.5:
            risks.append(f"{tr['category']} tickets jumped from {tr['previous']} to {tr['count']}.")
    if not cur:
        risks.append("No tickets were raised in this period, so there is nothing to report on.")

    headline = (f"{len(cur)} ticket{'s' if len(cur) != 1 else ''} raised in the last {days} days ({_change(len(cur), len(prev))}); "
                f"{resolved} resolved or closed, {critical} high or critical priority.")
    return {
        "period_start": start.isoformat(), "period_end": now.isoformat(), "days": days, "headline": headline,
        "totals": {"raised": len(cur), "previous": len(prev), "resolved": resolved, "high_or_critical": critical, "open_now": len(open_all), "unassigned_open": unassigned},
        "trends": trends, "answer_mix": [{"name": k, "value": v} for k, v in tiers.most_common()],
        "sla": {"compliance_pct": sla_pct, "judged": len(sla_done), "breached_open": len(breached_open)},
        "people": {"confirmed_fixed": fixed, "need_help": need, "avg_rating": avg, "ratings": len(ratings), "reopened": reopened, "chain_escalations": chained},
        "wins": wins or ["No standout wins this period."], "risks": risks or ["No major risks found."],
    }


def to_text(r: dict[str, Any]) -> str:
    s = datetime.fromisoformat(r["period_start"]).strftime("%d %b %Y")
    e = datetime.fromisoformat(r["period_end"]).strftime("%d %b %Y")
    out = [f"SupportPilot weekly summary ({s} to {e})", "", r["headline"], "", "WINS"] + [f"- {w}" for w in r["wins"]]
    out += ["", "RISKS"] + [f"- {x}" for x in r["risks"]] + ["", "WHAT PEOPLE ASKED ABOUT"]
    out += [f"- {t['category']}: {t['count']} (before: {t['previous']})" for t in r["trends"][:6]] or ["- Nothing this period."]
    sla = r["sla"]["compliance_pct"]
    out += ["", f"Targets met: {sla}%" if sla is not None else "Targets met: not enough finished tickets yet",
            "", "Built from real ticket data only. Nothing here is estimated or written by an AI model."]
    return "\n".join(out)


def send_report(repo: Repository, days: int, trigger: str = "manual") -> dict[str, Any]:
    """Email the report to every admin. Records the run. If SMTP is not set up, nothing is sent and the run says so."""
    r = build_report(repo, days)
    admins = [u["email"] for u in repo.list("users", {"role": "admin"}, limit=200) if u.get("email")]
    notifier, sent, failed = Notifier(repo), 0, 0
    subject = f"SupportPilot weekly summary: {r['totals']['raised']} tickets"
    if not admins:
        status = "no admins to send to"
    elif not notifier.configured:
        status = "not sent: email (SMTP) is not set up"
    else:
        body = to_text(r)
        for a in admins:
            rec = notifier.send(None, a, subject, body)
            ok = bool(rec) and rec.get("status") == "sent"
            sent, failed = sent + ok, failed + (not ok)
        status = f"sent to {sent}" + (f", {failed} failed" if failed else "")
    run = repo.insert("report_runs", {"run_id": new_id("RPT"), "period_start": r["period_start"], "period_end": r["period_end"], "days": r["days"],
                                      "recipients": admins, "status": f"{trigger}: {status}", "summary": r, "created_at": now_iso()})
    return {"run_id": run["run_id"], "status": run["status"], "recipients": admins, "report": r}


def due_for_weekly(repo: Repository, now: Optional[datetime] = None) -> bool:
    """True at most once per week: right day/hour and no run in the last 6 days."""
    now = now or datetime.now(timezone.utc)
    if not settings.report_enabled or now.weekday() != settings.report_weekday or now.hour != settings.report_hour_utc:
        return False
    last = repo.list("report_runs", order_by="created_at", limit=1)
    d = tracking._dt(last[0]["created_at"]) if last else None
    return not d or now - d > timedelta(days=6)
