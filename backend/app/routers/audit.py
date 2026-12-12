from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from .. import audit
from ..auth import admin_only
from ..db.repo import get_repo

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.get("")
def list_audit(action: Optional[str] = None, q: Optional[str] = None, actor: Optional[str] = None,
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), user=Depends(admin_only)):
    out = audit.search(get_repo(), action, q, actor, limit, offset)
    out["actions"] = sorted({r["action"] for r in get_repo().list("audit_log", None, "at", True, limit=2000)})
    return out


@router.get("/export.csv")
def export_csv(action: Optional[str] = None, q: Optional[str] = None, actor: Optional[str] = None, user=Depends(admin_only)):
    from fastapi.responses import Response 

    rows = audit.search(get_repo(), action, q, actor, 5000, 0)["items"]
    audit.record(get_repo(), user, "audit_exported", details={"rows": len(rows)})
    return Response(audit.to_csv(rows), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=audit-log.csv"})
