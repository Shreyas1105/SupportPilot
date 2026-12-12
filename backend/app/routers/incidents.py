from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .. import incidents, similar
from ..auth import staff_only
from ..db.repo import get_repo
from ..schemas import IncidentCreate, IncidentText, IncidentTicket

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


def _run(fn, *a, **k):
    try:
        return fn(*a, **k)
    except incidents.IncidentError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("")
def list_incidents(user=Depends(staff_only)):
    repo = get_repo()
    rows = repo.list("incidents", None, "created_at", True, limit=200)
    counts: dict[str, int] = {}
    for t in repo.list("tickets", None, "created_at", True, limit=5000):
        if t.get("incident_id"):
            counts[t["incident_id"]] = counts.get(t["incident_id"], 0) + 1
    return {"items": [{**r, "ticket_count": counts.get(r["incident_id"], 0)} for r in rows], "open": sum(r["status"] == "open" for r in rows)}


@router.post("", status_code=201)
def create(body: IncidentCreate, user=Depends(staff_only)):
    inc = _run(incidents.create, get_repo(), user, body.title, body.description, body.severity, body.ticket_ids)
    return incidents.view(get_repo(), inc["incident_id"])


@router.get("/{incident_id}")
def detail(incident_id: str, user=Depends(staff_only)):
    return _run(incidents.view, get_repo(), incident_id)


@router.get("/{incident_id}/suggestions")
def suggestions(incident_id: str, user=Depends(staff_only)):
    repo = get_repo()
    inc = _run(incidents.view, repo, incident_id)
    have = {t["ticket_id"] for t in inc["tickets"]}
    hits = similar.rank(repo, f"{inc['title']} {inc['title']} {inc['description']}", exclude=have, threshold=0.12) 
    return {"items": [{"ticket_id": t["ticket_id"], "subject": t["subject"], "status": t["status"], "similarity": round(s, 2)} for s, t in hits if not t.get("incident_id")][:20]}


@router.post("/{incident_id}/tickets")
def add_ticket(incident_id: str, body: IncidentTicket, user=Depends(staff_only)):
    _run(incidents.link, get_repo(), user, incident_id, body.ticket_id)
    return incidents.view(get_repo(), incident_id)


@router.delete("/{incident_id}/tickets/{ticket_id}")
def remove_ticket(incident_id: str, ticket_id: str, user=Depends(staff_only)):
    _run(incidents.unlink, get_repo(), user, incident_id, ticket_id)
    return incidents.view(get_repo(), incident_id)


@router.post("/{incident_id}/updates")
def post_update(incident_id: str, body: IncidentText, user=Depends(staff_only)):
    out = _run(incidents.post_update, get_repo(), user, incident_id, body.body)
    return {**incidents.view(get_repo(), incident_id), "people_told": out["people_told"]}


@router.post("/{incident_id}/resolve")
def resolve(incident_id: str, body: IncidentText, user=Depends(staff_only)):
    out = _run(incidents.resolve, get_repo(), user, incident_id, body.body)
    return {**incidents.view(get_repo(), incident_id), "tickets_resolved": out["tickets_resolved"], "people_told": out["people_told"]}
