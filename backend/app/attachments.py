from __future__ import annotations

import base64
import binascii
import re
from typing import Any, Optional

from .config import settings
from .db.repo import Repository, new_id, now_iso

TEXT_EXT = {"txt", "log"}
KINDS = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "pdf": "application/pdf", "txt": "text/plain", "log": "text/plain"}


class AttachmentError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def sniff(data: bytes, filename: str) -> Optional[str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"%PDF-"):
        return "pdf"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in TEXT_EXT and b"\x00" not in data:
        try:
            data.decode("utf-8")
            return "txt"
        except UnicodeDecodeError:
            return None
    return None


def safe_name(name: str, kind: str) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    base = re.sub(r"[^\w.\- ()]", "_", base).strip(" .")[:100] or f"file.{kind}"
    stem = base.rsplit(".", 1)[0] if "." in base else base
    return f"{stem}.{kind}" if kind != "txt" or not base.lower().endswith((".txt", ".log")) else base


def meta(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row.get(k) for k in ("attachment_id", "filename", "content_type", "size", "uploader_name", "created_at")}


def list_for(repo: Repository, ticket_id: str) -> list[dict[str, Any]]:
    rows = repo.list("ticket_attachments", {"ticket_id": ticket_id}, "created_at", desc=False, limit=100)
    return [meta(r) for r in rows if not r.get("removed_at")]


def add(repo: Repository, ticket: dict[str, Any], user: dict[str, Any], filename: str, data_b64: str) -> dict[str, Any]:
    if user["role"] == "employee" and ticket["status"] == "Closed":
        raise AttachmentError("This ticket is closed. Reopen it to add files.", 409)
    if len(list_for(repo, ticket["ticket_id"])) >= settings.max_attachments_per_ticket:
        raise AttachmentError(f"A ticket can have at most {settings.max_attachments_per_ticket} files.", 409)
    try:
        data = base64.b64decode(data_b64.split(",", 1)[-1], validate=True)
    except (binascii.Error, ValueError):
        raise AttachmentError("The file could not be read. Try attaching it again.")
    if not data:
        raise AttachmentError("The file is empty.")
    if len(data) > settings.max_attachment_mb * 1024 * 1024:
        raise AttachmentError(f"The file is larger than {settings.max_attachment_mb:g} MB.", 413)
    kind = sniff(data, filename)
    if not kind:
        raise AttachmentError("Only screenshots (PNG, JPG, GIF, WebP), PDF and .txt/.log files are allowed.")
    row = repo.insert("ticket_attachments", {"attachment_id": new_id("ATT"), "ticket_id": ticket["ticket_id"], "user_id": user["user_id"],
                                             "uploader_name": user["name"], "filename": safe_name(filename, kind), "content_type": KINDS[kind],
                                             "size": len(data), "created_at": now_iso(), "removed_at": None})
    repo.insert("attachment_blobs", {"attachment_id": row["attachment_id"], "data_b64": base64.b64encode(data).decode()})
    return meta(row)


def fetch(repo: Repository, ticket_id: str, attachment_id: str) -> dict[str, Any]:
    row = repo.get("ticket_attachments", attachment_id)
    if not row or row["ticket_id"] != ticket_id or row.get("removed_at"):
        raise AttachmentError("File not found.", 404)
    blob = repo.get("attachment_blobs", attachment_id) or {}
    return {**meta(row), "data_b64": blob.get("data_b64", "")}


def remove(repo: Repository, ticket_id: str, attachment_id: str, user: dict[str, Any]) -> None:
    row = repo.get("ticket_attachments", attachment_id)
    if not row or row["ticket_id"] != ticket_id or row.get("removed_at"):
        raise AttachmentError("File not found.", 404)
    if user["role"] == "employee" and row["user_id"] != user["user_id"]:
        raise AttachmentError("File not found.", 404)
    repo.update("ticket_attachments", attachment_id, {"removed_at": now_iso()})
    repo.update("attachment_blobs", attachment_id, {"data_b64": ""})  
