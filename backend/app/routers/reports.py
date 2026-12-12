from __future__ import annotations

from fastapi import APIRouter, Depends

from .. import audit, reports
from ..auth import admin_only
from ..db.repo import get_repo

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


@router.get("/summary")
def summary(days: int = 7, user=Depends(admin_only)):
    return reports.build_report(get_repo(), days)


@router.post("/send")
def send(days: int = 7, user=Depends(admin_only)):
    out = reports.send_report(get_repo(), days, trigger=f"manual by {user['name']}")
    audit.record(get_repo(), user, "report_sent", "report", out["run_id"], {"status": out["status"]})
    return out


@router.get("/history")
def history(user=Depends(admin_only)):
    rows = get_repo().list("report_runs", order_by="created_at", limit=20)
    return {"items": [{k: r.get(k) for k in ("run_id", "created_at", "days", "status", "recipients")} for r in rows]}
