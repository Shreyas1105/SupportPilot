from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol

PRIMARY_KEYS = {
    "users": "user_id", "tickets": "ticket_id", "ticket_responses": "response_id",
    "knowledge_base": "article_id", "escalations": "escalation_id", "jira_tickets": "jira_id",
    "activity_logs": "log_id", "agent_runs": "run_id", "notifications": "notification_id", "role_requests": "request_id", "inbound_emails": "message_id",
    "ticket_comments": "comment_id", "ticket_feedback": "feedback_id", "user_notifications": "notif_id", "report_runs": "run_id",
    "audit_log": "audit_id", "auth_tokens": "token_hash", "ticket_attachments": "attachment_id", "attachment_blobs": "attachment_id",
    "kb_articles": "article_id", "incidents": "incident_id", "incident_updates": "update_id",
}
JSON_COLUMNS = {
    "ticket_responses": {"steps", "sources", "retrieved"},
    "activity_logs": {"details"}, "agent_runs": {"input", "output"}, "report_runs": {"recipients", "summary"}, "audit_log": {"details"},
}
BOOL_COLUMNS = {"users": {"email_verified"}, "ticket_responses": {"grounded"}, "ticket_comments": {"is_internal"}, "user_notifications": {"is_read"}}

TICKET_EXTRA_COLUMNS = {
    "source": "TEXT DEFAULT 'portal'",
    "assigned_to": "TEXT", "assigned_name": "TEXT", "assigned_at": "TEXT", "first_response_at": "TEXT",
    "response_due_at": "TEXT", "resolution_due_at": "TEXT", "answer_tier": "TEXT", "reopen_count": "INTEGER DEFAULT 0",
    "closed_at": "TEXT", "feedback_outcome": "TEXT", "rating": "INTEGER", "sla_warned": "INTEGER DEFAULT 0", "sla_breach_notified": "INTEGER DEFAULT 0", "escalation_level": "INTEGER DEFAULT 0", "incident_id": "TEXT",
}
USER_EXTRA_COLUMNS = {"email_verified": "INTEGER DEFAULT 1", "pw_changed_at": "INTEGER", "deleted_at": "TEXT"}
RESPONSE_EXTRA_COLUMNS = {"answer_tier": "TEXT", "review_status": "TEXT", "reviewed_by": "TEXT", "reviewed_at": "TEXT"}

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, name TEXT, email TEXT UNIQUE, department TEXT, role TEXT DEFAULT 'employee', password_hash TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS tickets (ticket_id TEXT PRIMARY KEY, user_id TEXT, subject TEXT NOT NULL, description TEXT NOT NULL, ticket_text TEXT,
  category TEXT, category_confidence REAL, priority TEXT, priority_confidence REAL, severity TEXT, severity_score INTEGER,
  business_impact TEXT, affected_users INTEGER, service_tier TEXT, sla_response TEXT, sla_resolution TEXT,
  status TEXT DEFAULT 'New', source TEXT DEFAULT 'portal', resolution_type TEXT, created_at TEXT, updated_at TEXT, resolved_at TEXT);
CREATE TABLE IF NOT EXISTS ticket_responses (response_id TEXT PRIMARY KEY, ticket_id TEXT, generated_response TEXT, steps TEXT, sources TEXT, retrieved TEXT,
  confidence_score REAL, grounded INTEGER, provider TEXT, model TEXT, processing_time_ms REAL, generated_at TEXT);
CREATE TABLE IF NOT EXISTS knowledge_base (article_id TEXT PRIMARY KEY, title TEXT, content TEXT, category TEXT, source TEXT, embedding_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS escalations (escalation_id TEXT PRIMARY KEY, ticket_id TEXT, assigned_team TEXT, escalation_reason TEXT, status TEXT DEFAULT 'Open', priority TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS jira_tickets (jira_id TEXT PRIMARY KEY, ticket_id TEXT, jira_issue_key TEXT, jira_status TEXT, jira_url TEXT, mode TEXT, last_updated TEXT);
CREATE TABLE IF NOT EXISTS activity_logs (log_id TEXT PRIMARY KEY, ticket_id TEXT, action TEXT, performed_by TEXT, details TEXT, timestamp TEXT);
CREATE TABLE IF NOT EXISTS agent_runs (run_id TEXT PRIMARY KEY, ticket_id TEXT, agent_name TEXT, status TEXT, input TEXT, output TEXT, duration_ms REAL, started_at TEXT);
CREATE TABLE IF NOT EXISTS role_requests (request_id TEXT PRIMARY KEY, user_id TEXT, requested_role TEXT, status TEXT DEFAULT 'pending', reviewed_by TEXT, created_at TEXT, reviewed_at TEXT);
CREATE TABLE IF NOT EXISTS notifications (notification_id TEXT PRIMARY KEY, ticket_id TEXT, recipient TEXT, subject TEXT, body TEXT, channel TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS inbound_emails (message_id TEXT PRIMARY KEY, ticket_id TEXT, sender TEXT, subject TEXT, outcome TEXT, received_at TEXT);
CREATE TABLE IF NOT EXISTS ticket_comments (comment_id TEXT PRIMARY KEY, ticket_id TEXT, author_id TEXT, author_name TEXT, author_role TEXT, body TEXT, is_internal INTEGER DEFAULT 0, via TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS ticket_feedback (feedback_id TEXT PRIMARY KEY, ticket_id TEXT, user_id TEXT, outcome TEXT, rating INTEGER, comment TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS user_notifications (notif_id TEXT PRIMARY KEY, user_id TEXT, ticket_id TEXT, kind TEXT, title TEXT, body TEXT, is_read INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS report_runs (run_id TEXT PRIMARY KEY, period_start TEXT, period_end TEXT, days INTEGER, recipients TEXT, status TEXT, summary TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log (audit_id TEXT PRIMARY KEY, at TEXT, actor_id TEXT, actor_name TEXT, actor_role TEXT, action TEXT, target_type TEXT, target_id TEXT, details TEXT, ip TEXT);
CREATE TABLE IF NOT EXISTS auth_tokens (token_hash TEXT PRIMARY KEY, user_id TEXT, kind TEXT, expires_at TEXT, used_at TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS ticket_attachments (attachment_id TEXT PRIMARY KEY, ticket_id TEXT, user_id TEXT, uploader_name TEXT, filename TEXT, content_type TEXT, size INTEGER, created_at TEXT, removed_at TEXT);
CREATE TABLE IF NOT EXISTS attachment_blobs (attachment_id TEXT PRIMARY KEY, data_b64 TEXT);
CREATE TABLE IF NOT EXISTS kb_articles (article_id TEXT PRIMARY KEY, title TEXT, content TEXT, category TEXT, source_ticket_id TEXT, status TEXT, drafted_by TEXT, drafted_name TEXT, reviewed_by TEXT, review_note TEXT, created_at TEXT, reviewed_at TEXT);
CREATE TABLE IF NOT EXISTS incidents (incident_id TEXT PRIMARY KEY, title TEXT, description TEXT, severity TEXT, status TEXT DEFAULT 'open', created_by TEXT, created_by_name TEXT, created_at TEXT, resolved_at TEXT, last_update TEXT, last_update_at TEXT);
CREATE TABLE IF NOT EXISTS incident_updates (update_id TEXT PRIMARY KEY, incident_id TEXT, author_name TEXT, body TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_audit_at ON audit_log(at);
CREATE INDEX IF NOT EXISTS idx_attach_ticket ON ticket_attachments(ticket_id);
CREATE INDEX IF NOT EXISTS idx_comments_ticket ON ticket_comments(ticket_id);
CREATE INDEX IF NOT EXISTS idx_unotif_user ON user_notifications(user_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_created ON tickets(created_at);
CREATE INDEX IF NOT EXISTS idx_logs_ticket ON activity_logs(ticket_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def public_user(user: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not user:
        return None
    return {k: v for k, v in user.items() if k != "password_hash"}


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def new_ticket_id() -> str:
    return f"TKT-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


class Repository(Protocol):
    backend: str
    def remove_user(self, actor: str, target: str, email: str) -> str: ...
    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]: ...
    def get(self, table: str, key: str) -> Optional[dict[str, Any]]: ...
    def update(self, table: str, key: str, patch: dict[str, Any]) -> Optional[dict[str, Any]]: ...
    def list(self, table: str, where: Optional[dict[str, Any]] = None, order_by: Optional[str] = None,
             desc: bool = True, limit: Optional[int] = None, offset: int = 0) -> list[dict[str, Any]]: ...
    def count(self, table: str, where: Optional[dict[str, Any]] = None) -> int: ...
    def ticket_page(self, where: dict, limit: int, offset: int) -> tuple[list[dict], int]: ...
    def lookup(self, table: str, key: str, columns: str, ids: list[str]) -> dict[str, dict]: ...


class SQLiteRepository:
    backend = "sqlite"

    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.executescript(SQLITE_SCHEMA)
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(users)")}
            if "password_hash" not in cols: 
                self._conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
            for table, extra in (("tickets", TICKET_EXTRA_COLUMNS), ("ticket_responses", RESPONSE_EXTRA_COLUMNS), ("users", USER_EXTRA_COLUMNS)):
                have = {r[1] for r in self._conn.execute(f"PRAGMA table_info({table})")}
                for col, typ in extra.items():
                    if col not in have:
                        self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            self._conn.commit()
            if self._conn.execute("SELECT 1 FROM tickets WHERE source = 'demo' LIMIT 1").fetchone():
                migration = Path(__file__).resolve().parents[3] / "supabase/migrations/008_remove_seeded_tickets.sql"
                with self._conn:
                    self._conn.executescript("BEGIN IMMEDIATE;\n" + migration.read_text(encoding="utf-8") + "\nCOMMIT;")

    @staticmethod
    def _encode(table: str, row: dict[str, Any]) -> dict[str, Any]:
        out = dict(row)
        for c in JSON_COLUMNS.get(table, ()):
            if c in out and not isinstance(out[c], str) and out[c] is not None:
                out[c] = json.dumps(out[c])
        for c in BOOL_COLUMNS.get(table, ()):
            if c in out and out[c] is not None:
                out[c] = int(bool(out[c]))
        return out

    @staticmethod
    def _decode(table: str, row: sqlite3.Row | None) -> Optional[dict[str, Any]]:
        if row is None:
            return None
        out = dict(row)
        for c in JSON_COLUMNS.get(table, ()):
            if isinstance(out.get(c), str):
                try:
                    out[c] = json.loads(out[c])
                except json.JSONDecodeError:
                    pass
        for c in BOOL_COLUMNS.get(table, ()):
            if out.get(c) is not None:
                out[c] = bool(out[c])
        return out

    def insert(self, table, row):
        row = self._encode(table, row)
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        with self._lock:
            self._conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(row.values()))
            self._conn.commit()
        return self.get(table, row[PRIMARY_KEYS[table]])

    def get(self, table, key):
        with self._lock:
            cur = self._conn.execute(f"SELECT * FROM {table} WHERE {PRIMARY_KEYS[table]} = ?", (key,))
            row = self._decode(table, cur.fetchone())
            return None if table == "users" and row and row.get("deleted_at") else row

    def remove_user(self, actor, target, email):
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            admin = self.get("users", actor)
            user = self.get("users", target)
            if not admin or admin["role"] != "admin":
                return "forbidden"
            if actor == target:
                return "self"
            if not user:
                return "missing"
            if target in {"USR-DEMO-ADMIN", "USR-DEMO-ENGINEER", "USR-DEMO-EMPLOYEE"}:
                return "demo"
            if user["email"].lower() != email.lower():
                return "confirmation"
            execute = self._conn.execute
            if execute("SELECT 1 FROM tickets WHERE assigned_to=? AND status NOT IN ('Resolved','AI Resolved','Closed') LIMIT 1", (target,)).fetchone():
                return "assigned_tickets"
            now = now_iso()
            execute("UPDATE tickets SET user_id=NULL WHERE user_id=?", (target,))
            execute("UPDATE tickets SET assigned_to=NULL, assigned_name=NULL, assigned_at=NULL WHERE assigned_to=?", (target,))
            execute("DELETE FROM auth_tokens WHERE user_id=?", (target,))
            execute("DELETE FROM role_requests WHERE user_id=?", (target,))
            execute("DELETE FROM user_notifications WHERE user_id=?", (target,))
            execute("UPDATE notifications SET status='cancelled: recipient account deleted' WHERE recipient=? AND (status='queued' OR status LIKE 'failed%')", (user["email"],))
            execute("DELETE FROM users WHERE user_id=?", (target,))
            execute("""INSERT INTO audit_log(audit_id,at,actor_id,actor_name,actor_role,action,target_type,target_id,details)
                       VALUES(?,?,?,?,'admin','user_deleted','user',?,?)""",
                    (new_id("AUD"), now, actor, admin["name"], target, json.dumps({"permanent": True, "ticket_history_retained": True})))
            return "deleted"

    def update(self, table, key, patch):
        patch = self._encode(table, patch)
        if not patch:
            return self.get(table, key)
        sets = ", ".join(f"{c} = ?" for c in patch)
        with self._lock:
            self._conn.execute(f"UPDATE {table} SET {sets} WHERE {PRIMARY_KEYS[table]} = ?", [*patch.values(), key])
            self._conn.commit()
        return self.get(table, key)

    def _where(self, table, where):
        where = where or {}
        conditions = [f"{c} = ?" for c in where]
        if table == "users":
            conditions.append("deleted_at IS NULL")
        return (" WHERE " + " AND ".join(conditions) if conditions else ""), list(where.values())

    def list(self, table, where=None, order_by=None, desc=True, limit=None, offset=0):
        clause, params = self._where(table, where)
        sql = f"SELECT * FROM {table}{clause}"
        if order_by:
            sql += f" ORDER BY {order_by} {'DESC' if desc else 'ASC'}"
        if limit is not None:
            sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
        with self._lock:
            return [self._decode(table, r) for r in self._conn.execute(sql, params).fetchall()]

    def count(self, table, where=None):
        clause, params = self._where(table, where)
        with self._lock:
            return int(self._conn.execute(f"SELECT COUNT(*) FROM {table}{clause}", params).fetchone()[0])

    def ticket_page(self, where, limit, offset):
        with self._lock:
            return self.list("tickets", where, "created_at", True, limit, offset), self.count("tickets", where)

    def lookup(self, table, key, columns, ids):
        # The ticket route caps a page at 500, below SQLite's bound-parameter limit.
        if not ids:
            return {}
        marks = ", ".join("?" for _ in ids)
        with self._lock:
            rows = self._conn.execute(f"SELECT {columns} FROM {table} WHERE {key} IN ({marks})", ids)
            return {r[key]: dict(r) for r in rows}


class SupabaseRepository:
    """Supabase (PostgREST) backend. Use the service-role key on the server only."""
    backend = "supabase"

    def __init__(self, url: str, key: str):
        from supabase import create_client 

        self._sb = create_client(url, key)

    def insert(self, table, row):
        return self._sb.table(table).insert(row).execute().data[0]

    def get(self, table, key):
        data = self._sb.table(table).select("*").eq(PRIMARY_KEYS[table], key).limit(1).execute().data
        if table == "users" and data and data[0].get("deleted_at"):
            return None
        return data[0] if data else None

    def remove_user(self, actor, target, email):
        return self._sb.rpc("sp_permanently_remove_user", {"p_actor": actor, "p_user": target, "p_email": email}).execute().data

    def update(self, table, key, patch):
        data = self._sb.table(table).update(patch).eq(PRIMARY_KEYS[table], key).execute().data
        return data[0] if data else None

    def list(self, table, where=None, order_by=None, desc=True, limit=None, offset=0):
        q = self._sb.table(table).select("*")
        if table == "users":
            q = q.is_("deleted_at", "null")
        for c, v in (where or {}).items():
            q = q.eq(c, v)
        if order_by:
            q = q.order(order_by, desc=desc)
        if limit is not None:
            q = q.range(offset, offset + int(limit) - 1)
        return q.execute().data

    def count(self, table, where=None):
        q = self._sb.table(table).select("*", count="exact", head=True)
        if table == "users":
            q = q.is_("deleted_at", "null")
        for c, v in (where or {}).items():
            q = q.eq(c, v)
        return int(q.execute().count or 0)

    def ticket_page(self, where, limit, offset):
        query = self._sb.table("tickets").select("*", count="exact")
        for key, value in where.items():
            query = query.eq(key, value)
        try:
            result = query.order("created_at", desc=True).order("ticket_id").range(offset, offset + limit - 1).execute()
        except Exception as exc:
            # PostgREST can return 416 when a page disappears after a deletion.
            if getattr(exc, "code", None) == "PGRST103":
                return [], self.count("tickets", where)
            raise
        return result.data, result.count

    def lookup(self, table, key, columns, ids):
        result = {}
        for start in range(0, len(ids), 80):
            rows = self._sb.table(table).select(columns).in_(key, ids[start:start + 80]).execute().data
            result.update((row[key], row) for row in rows)
        return result


_repo: Optional[Repository] = None


def get_repo() -> Repository:
    global _repo
    if _repo is None:
        from ..config import settings

        if settings.supabase_url and settings.supabase_key:
            _repo = SupabaseRepository(settings.supabase_url, settings.supabase_key)
        else:
            _repo = SQLiteRepository(settings.sqlite_path)
    return _repo


def set_repo(repo: Optional[Repository]) -> None:
    global _repo
    _repo = repo
