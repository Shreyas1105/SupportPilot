"""Runtime configuration, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


def _b(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _host(value: str) -> str:
    """A host name only: drops 'imap://', 'https://', a trailing '/', a ':port', and any '# comment' that slipped into the value."""
    v = value.split("#")[0].strip()
    v = v.split("://")[-1].split("/")[0].strip()
    return v.split(":")[0] if v.count(":") == 1 else v


@dataclass
class Settings:
    app_name: str = "SupportPilot API"
    cors_origins: list[str] = field(default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()])

    # Storage: "supabase" if SUPABASE_URL + key are set, else local SQLite.
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "") or os.getenv("SUPABASE_KEY", "")
    sqlite_path: str = os.getenv("SQLITE_PATH", "").strip() or str(BACKEND_DIR / "data" / "supportpilot.db")

    # Models
    category_model_path: str = os.getenv("CATEGORY_MODEL_PATH", str(BACKEND_DIR / "ml" / "models" / "category_classifier.joblib"))
    priority_model_path: str = os.getenv("PRIORITY_MODEL_PATH", str(BACKEND_DIR / "severity_priority" / "priority_model.joblib"))
    category_min_confidence: float = float(os.getenv("CATEGORY_MIN_CONFIDENCE", "0.40"))

    # Retrieval / RAG
    top_k: int = int(os.getenv("RAG_TOP_K", "3"))
    chroma_path: str = os.getenv("SUPPORTPILOT_CHROMA_PATH", str(BACKEND_DIR / "semantic_search" / "chroma_db"))
    auto_resolve_min_confidence: float = float(os.getenv("AUTO_RESOLVE_MIN_CONFIDENCE", "0.50"))

    # Auth
    auth_secret: str = os.getenv("AUTH_SECRET", "")
    token_ttl_hours: int = int(os.getenv("TOKEN_TTL_HOURS", "12"))

    # Integrations. Real services only: an integration with missing settings is reported as "not configured"
    # and does nothing. It never pretends to have worked.
    jira_base_url: str = os.getenv("JIRA_BASE_URL", "").strip().rstrip("/")
    jira_email: str = os.getenv("JIRA_EMAIL", "").strip()
    jira_api_token: str = os.getenv("JIRA_API_TOKEN", "").strip()
    jira_project_key: str = os.getenv("JIRA_PROJECT_KEY", "SUP").strip()
    jira_issue_type: str = os.getenv("JIRA_ISSUE_TYPE", "Task").strip()

    smtp_host: str = _host(os.getenv("SMTP_HOST", ""))
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_security: str = os.getenv("SMTP_SECURITY", "").strip().lower()  # starttls | ssl | none ("" = ssl on 465, else starttls)
    smtp_user: str = os.getenv("SMTP_USER", "").strip()
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    email_from: str = os.getenv("EMAIL_FROM", "").strip()

    # Inbound email -> tickets
    imap_host: str = _host(os.getenv("IMAP_HOST", ""))
    imap_port: int = int(os.getenv("IMAP_PORT", "993"))
    imap_user: str = os.getenv("IMAP_USER", "").strip()
    imap_password: str = os.getenv("IMAP_PASSWORD", "")
    imap_folder: str = os.getenv("IMAP_FOLDER", "INBOX").strip()
    imap_security: str = os.getenv("IMAP_SECURITY", "ssl").strip().lower()  # ssl | none
    inbox_poll_seconds: int = int(os.getenv("INBOX_POLL_SECONDS", "60"))  # 0 = no background polling
    inbox_max_per_poll: int = int(os.getenv("INBOX_MAX_PER_POLL", "20"))
    inbox_require_auth: bool = _b("INBOX_REQUIRE_AUTH", "true")  # only accept mail the provider marked SPF/DKIM pass
    inbox_allowed_domains: list[str] = field(default_factory=lambda: [d.strip().lower() for d in os.getenv("INBOX_ALLOWED_DOMAINS", "").split(",") if d.strip()])
    inbox_accept_unknown: bool = _b("INBOX_ACCEPT_UNKNOWN", "false")  # false = only people with an account can open tickets by email
    # Ticket tracking (Milestone 4)
    app_url: str = os.getenv("APP_URL", "").strip().rstrip("/")             # frontend URL, used for links in emails
    require_email_verification: bool = _b("REQUIRE_EMAIL_VERIFICATION", "false")  # block sign-in until the email is verified (only enforced when SMTP works)
    verify_ttl_hours: int = int(os.getenv("VERIFY_TTL_HOURS", "48"))
    reset_ttl_minutes: int = int(os.getenv("RESET_TTL_MINUTES", "60"))
    max_attachment_mb: float = float(os.getenv("MAX_ATTACHMENT_MB", "2"))
    max_attachments_per_ticket: int = int(os.getenv("MAX_ATTACHMENTS_PER_TICKET", "5"))
    sla_warn_fraction: float = float(os.getenv("SLA_WARN_FRACTION", "0.75"))  # warn when this share of an SLA window has passed
    auto_close_hours: int = int(os.getenv("AUTO_CLOSE_HOURS", "72"))          # unconfirmed resolutions close after this long (0 = never)
    reopen_window_days: int = int(os.getenv("REOPEN_WINDOW_DAYS", "7"))       # how long after closing a requester can reopen
    auto_assign: bool = _b("AUTO_ASSIGN", "true")                             # escalated tickets go to the least-loaded support engineer
    allow_ai_suggestions: bool = _b("ALLOW_AI_SUGGESTIONS", "true")           # unverified AI suggestions when the KB has no match (low-risk only)
    sweep_seconds: int = int(os.getenv("SWEEP_SECONDS", "60"))                # SLA / auto-close check interval (0 = off)
    escalation_chain: bool = _b("ESCALATION_CHAIN", "true")                   # unanswered tickets move to another engineer, then to an admin
    report_enabled: bool = _b("REPORT_ENABLED", "false")                      # email the weekly summary to admins automatically
    report_weekday: int = int(os.getenv("REPORT_WEEKDAY", "0"))               # 0 = Monday ... 6 = Sunday (UTC)
    report_hour_utc: int = int(os.getenv("REPORT_HOUR_UTC", "4"))             # 4 UTC = 9:30 in India
    report_days: int = int(os.getenv("REPORT_DAYS", "7"))                     # length of the weekly report

    @property
    def verification_enforced(self) -> bool:
        return bool(self.require_email_verification and self.smtp_configured)

    @property
    def jira_configured(self) -> bool:
        return bool(self.jira_base_url and self.jira_email and self.jira_api_token and self.jira_project_key)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and (self.email_from or self.smtp_user))

    @property
    def sender_address(self) -> str:
        return self.email_from or self.smtp_user

    @property
    def imap_configured(self) -> bool:
        return bool(self.imap_host and self.imap_user and self.imap_password)


settings = Settings()
if not settings.auth_secret:
    import secrets as _s

    settings.auth_secret = _s.token_urlsafe(48)
    print("[auth] AUTH_SECRET is not set: using a random secret for this run. Everyone is signed out on restart. Set AUTH_SECRET in .env.")
