from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import accounts, audit
from ..auth import admin_only
from ..db.repo import get_repo, now_iso, public_user
from ..integrations.notifier import Notifier
from ..schemas import EmailOnly

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _with_user(repo, req: dict) -> dict:
    u = public_user(repo.get("users", req["user_id"])) or {}
    return {**req, "name": u.get("name"), "email": u.get("email"), "current_role": u.get("role")}


@router.get("/role-requests")
def list_requests(status: str = Query("pending", pattern="^(pending|approved|rejected|all)$"), admin=Depends(admin_only)):
    repo = get_repo()
    rows = repo.list("role_requests", None if status == "all" else {"status": status}, order_by="created_at", limit=200)
    return {"items": [_with_user(repo, r) for r in rows], "pending": repo.count("role_requests", {"status": "pending"})}


def _decide(request_id: str, approve: bool, admin: dict) -> dict:
    repo = get_repo()
    req = repo.get("role_requests", request_id)
    if not req:
        raise HTTPException(404, "Request not found.")
    if req["status"] != "pending":
        raise HTTPException(409, f"This request was already {req['status']}.")
    user = repo.get("users", req["user_id"])
    if not user:
        raise HTTPException(404, "The user no longer exists.")
    if approve:
        repo.update("users", user["user_id"], {"role": req["requested_role"]})
    req = repo.update("role_requests", request_id, {"status": "approved" if approve else "rejected",
                                                    "reviewed_by": admin["email"], "reviewed_at": now_iso()})
    audit.record(repo, admin, "role_approved" if approve else "role_rejected", "user", user["user_id"], {"role": req["requested_role"], "user": user["email"]})
    try:
        Notifier(repo).role_decided(user["email"], req["requested_role"], approve)
    except Exception:
        pass
    return _with_user(repo, req)


@router.post("/role-requests/{request_id}/approve")
def approve(request_id: str, admin=Depends(admin_only)):
    return _decide(request_id, True, admin)


@router.post("/role-requests/{request_id}/reject")
def reject(request_id: str, admin=Depends(admin_only)):
    return _decide(request_id, False, admin)


@router.get("/users")
def list_users(admin=Depends(admin_only)):
    rows = get_repo().list("users", None, "created_at", True, limit=1000)
    return {"items": [{k: u.get(k) for k in ("user_id", "name", "email", "role", "email_verified", "created_at")} for u in rows]}


class PermanentRemoval(EmailOnly):
    permanent: bool = False


@router.post("/users/{user_id}/remove")
def remove_user(user_id: str, body: PermanentRemoval, admin=Depends(admin_only)):
    if not body.permanent:
        raise HTTPException(409, "Refresh the page and confirm permanent deletion.")
    result = get_repo().remove_user(admin["user_id"], user_id, body.email)
    if result == "deleted":
        return {"ok": True}
    errors = {
        "forbidden": (403, "Only an active administrator can remove users."),
        "self": (409, "You cannot remove your own account."),
        "missing": (404, "This user is no longer active."),
        "demo": (409, "This account is protected."),
        "last_admin": (409, "The last administrator cannot be removed."),
        "confirmation": (409, "The email has changed. Refresh the list and try again."),
        "assigned_tickets": (409, "Reassign this user's open tickets before removing them."),
        "assigned_assets": (409, "Reassign this user's assets before removing them."),
    }
    status, message = errors.get(result, (500, "Could not confirm removal. Refresh the list."))
    raise HTTPException(status, message)


@router.post("/users/{user_id}/reset-link")
def reset_link(user_id: str, admin=Depends(admin_only)):
    repo = get_repo()
    user = repo.get("users", user_id)
    if not user:
        raise HTTPException(404, "User not found.")
    link = accounts.link_for("reset", accounts.issue(repo, user_id, "reset"))
    audit.record(repo, admin, "reset_link_created", "user", user_id, {"user": user["email"]})
    return {"link": link, "expires_minutes": accounts.settings.reset_ttl_minutes}


@router.post("/users/{user_id}/verify")
def mark_verified(user_id: str, admin=Depends(admin_only)):
    repo = get_repo()
    user = repo.get("users", user_id)
    if not user:
        raise HTTPException(404, "User not found.")
    repo.update("users", user_id, {"email_verified": True})
    audit.record(repo, admin, "email_marked_verified", "user", user_id, {"user": user["email"]})
    return {"ok": True}
