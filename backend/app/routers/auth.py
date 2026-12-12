from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..auth import check_rate_limit, clear_failures, create_token, current_user, hash_password, record_failure, verify_password, _DUMMY_HASH, STAFF
from ..integrations.notifier import Notifier
from ..db.repo import get_repo, new_id, now_iso, public_user
from .. import accounts, audit
from ..config import settings
from ..schemas import EmailOnly, LoginRequest, ResetRequest, SignupRequest, TokenOnly

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/signup", status_code=201)
def signup(body: SignupRequest):
    repo = get_repo()
    email = body.email.lower()
    if repo.lookup("users", "email", "email", [email]):
        raise HTTPException(409, "An account with this email already exists. Sign in instead, or ask an admin if you have only emailed support so far.")
    try:
        user = repo.insert("users", {"user_id": new_id("USR"), "name": body.name, "email": email, "department": None,
                                     "role": "employee", "password_hash": hash_password(body.password), "created_at": now_iso(), "email_verified": False})
    except Exception as exc: 
        raise HTTPException(409, "An account with this email already exists. Sign in instead.") from exc
    pending = None
    if body.role in STAFF:
        repo.insert("role_requests", {"request_id": new_id("RRQ"), "user_id": user["user_id"], "requested_role": body.role,
                                      "status": "pending", "reviewed_by": None, "created_at": now_iso(), "reviewed_at": None})
        pending = body.role
        notifier = Notifier(repo)
        for admin in repo.list("users", {"role": "admin"}, limit=50):
            try:
                notifier.role_requested(admin["email"], user, body.role)
            except Exception: 
                pass
    audit.record(repo, user, "signup", "user", user["user_id"], {"requested_role": body.role})
    sent = False
    try:
        sent = accounts.send_verification(repo, user)
    except Exception: 
        pass
    return {"token": create_token(user), "user": public_user(user), "pending_role": pending, "verification_email_sent": sent}


@router.post("/login")
def login(body: LoginRequest):
    repo = get_repo()
    email = body.email.lower()
    check_rate_limit(email)
    rows = repo.list("users", {"email": email}, limit=1)
    user = rows[0] if rows else None
    stored = user.get("password_hash") if user else None
    ok = verify_password(body.password, stored or _DUMMY_HASH) and bool(stored)
    if not ok:
        record_failure(email)
        audit.record(repo, None, "login_failed", "user", user["user_id"] if user else None, {"email": email}, actor_name=email)
        raise HTTPException(401, "Invalid email or password.")
    if settings.verification_enforced and not user.get("email_verified"):
        raise HTTPException(403, "Please confirm your email first. Open the link we emailed you, or request a new one.")
    clear_failures(email)
    audit.record(repo, user, "login", "user", user["user_id"])
    return {"token": create_token(user), "user": public_user(user), "pending_role": pending_role(repo, user["user_id"])}


def pending_role(repo, user_id: str):
    rows = repo.list("role_requests", {"user_id": user_id, "status": "pending"}, limit=1)
    return rows[0]["requested_role"] if rows else None


@router.get("/me")
def me(user=Depends(current_user)):
    return {"user": user, "pending_role": pending_role(get_repo(), user["user_id"]), "email_available": settings.smtp_configured}


def _throttle(kind: str, email: str) -> None:
    """3 requests per 15 minutes per address, whether or not the account exists (so it reveals nothing)."""
    key = f"{kind}:{email}"
    check_rate_limit(key, limit=3)
    record_failure(key)


@router.post("/verify-email")
def verify_email(body: TokenOnly):
    repo = get_repo()
    user = accounts.consume(repo, body.token, "verify")
    repo.update("users", user["user_id"], {"email_verified": True})
    audit.record(repo, user, "email_verified", "user", user["user_id"])
    return {"verified": True}


@router.post("/resend-verification")
def resend_verification(body: EmailOnly):
    repo = get_repo()
    email = body.email.lower()
    _throttle("verify", email)
    rows = repo.list("users", {"email": email}, limit=1)
    if rows and not rows[0].get("email_verified"):
        try:
            accounts.send_verification(repo, rows[0])
        except Exception:
            pass
    return {"email_available": settings.smtp_configured, "message": "If that address has an unverified account, a new link was sent." if settings.smtp_configured else "This server cannot send email. Ask an admin to verify your address."}


@router.post("/forgot-password")
def forgot_password(body: EmailOnly):
    repo = get_repo()
    email = body.email.lower()
    _throttle("reset", email)
    rows = repo.list("users", {"email": email}, limit=1)
    if rows and settings.smtp_configured:
        try:
            if accounts.send_reset(repo, rows[0]):
                audit.record(repo, rows[0], "password_reset_requested", "user", rows[0]["user_id"])
        except Exception:
            pass
    return {"email_available": settings.smtp_configured,
            "message": "If that address has an account, we emailed a reset link." if settings.smtp_configured else "This server cannot send email. Ask an admin for a reset link."}


@router.post("/reset-password")
def reset_password(body: ResetRequest):
    repo = get_repo()
    user = accounts.consume(repo, body.token, "reset")
    accounts.set_password(repo, user, hash_password(body.password))
    repo.update("users", user["user_id"], {"email_verified": True})  # they received the link, so the address is theirs
    clear_failures(user["email"])
    audit.record(repo, user, "password_reset_done", "user", user["user_id"])
    return {"ok": True}
