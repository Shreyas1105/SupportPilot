from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .. import tracking
from ..auth import current_user, staff_only
from ..db.repo import get_repo, public_user

router = APIRouter(prefix="/api/v1", tags=["tracking"])


@router.get("/staff")
def staff_directory(user=Depends(staff_only)):
    repo = get_repo()
    return {"items": [{**public_user(u), "open_tickets": tracking.open_load(repo, u["user_id"])} for u in tracking.staff_users(repo)]}


@router.get("/me/notifications")
def my_notifications(limit: int = 30, user=Depends(current_user)):
    return tracking.list_notifications(get_repo(), user["user_id"], max(1, min(limit, 100)))


@router.post("/me/notifications/read")
def read_all(user=Depends(current_user)):
    return {"marked": tracking.mark_read(get_repo(), user["user_id"])}


@router.post("/me/notifications/{notif_id}/read")
def read_one(notif_id: str, user=Depends(current_user)):
    row = get_repo().get("user_notifications", notif_id)
    if not row or row["user_id"] != user["user_id"]:
        raise HTTPException(404, "Notification not found")
    return {"marked": tracking.mark_read(get_repo(), user["user_id"], notif_id)}


@router.post("/tracking/sweep")
def run_sweep(user=Depends(staff_only)):
    return tracking.sweep(get_repo())
