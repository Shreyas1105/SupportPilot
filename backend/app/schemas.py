"""Request models with input validation (Milestone 1: validate ticket input)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

EMAIL_PATTERN = r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"


TicketCategory = Literal["Software", "Hardware", "Security", "Email", "Access", "Network", "VPN", "General IT"]


class TicketCreate(BaseModel):
    category: Optional[TicketCategory] = None
    subject: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    department: Optional[str] = Field(None, max_length=100)
    source: Literal["portal", "email", "service_desk", "voice"] = "portal"
    # Optional business context; inferred from the text when omitted.
    business_impact: Optional[Literal["critical", "high", "medium", "low"]] = None
    affected_users: Optional[int] = Field(None, ge=1, le=1_000_000)
    service_criticality: Optional[Literal["tier_1", "tier_2", "tier_3", "tier_4"]] = None
    run_agents: bool = True

    @field_validator("subject", "description")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split()) if "\n" not in v else v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class AnalyzeRequest(BaseModel):
    category: Optional[TicketCategory] = None
    subject: str = Field("", max_length=200)
    description: str = Field("", max_length=5000)
    business_impact: Optional[Literal["critical", "high", "medium", "low"]] = None
    affected_users: Optional[int] = Field(None, ge=1, le=1_000_000)
    service_criticality: Optional[Literal["tier_1", "tier_2", "tier_3", "tier_4"]] = None


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000)
    top_k: int = Field(3, ge=1, le=10)


class StatusUpdate(BaseModel):
    status: Literal["Open", "In Progress", "Escalated", "Awaiting Requester", "AI Resolved", "Resolved", "Closed"]
    note: Optional[str] = Field(None, max_length=1000)
    performed_by: str = "support_engineer"


class SignupRequest(BaseModel):
    """`role` is the role the person is *asking for*. Everyone starts as an employee; staff roles need admin approval."""
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., pattern=EMAIL_PATTERN, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["employee", "support_engineer", "admin"] = "employee"

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("must be at least 2 characters")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("must contain at least one letter and one number")
        return v


class LoginRequest(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN, max_length=200)
    password: str = Field(..., min_length=1, max_length=128)


class EmailOnly(BaseModel):
    email: str = Field(..., pattern=EMAIL_PATTERN, max_length=200)


class TokenOnly(BaseModel):
    token: str = Field(..., min_length=20, max_length=200)


class ResetRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)


class AttachmentUpload(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    data_b64: str = Field(..., min_length=4, max_length=12_000_000)


class SimilarRequest(BaseModel):
    subject: str = Field("", max_length=300)
    description: str = Field("", max_length=8000)


class ArticleSubmit(BaseModel):
    title: str = Field(..., min_length=5, max_length=120)
    content: str = Field(..., min_length=40, max_length=4000)
    category: str = Field(..., max_length=40)
    ticket_id: Optional[str] = Field(None, max_length=64)


class ArticleDecision(BaseModel):
    note: Optional[str] = Field(None, max_length=300)


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=150)
    description: str = Field("", max_length=2000)
    severity: Literal["Low", "Medium", "High", "Critical"] = "High"
    ticket_ids: list[str] = Field(default_factory=list, max_length=200)


class IncidentTicket(BaseModel):
    ticket_id: str = Field(..., min_length=3, max_length=64)


class IncidentText(BaseModel):
    body: str = Field(..., min_length=3, max_length=2000)


class CommentCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=5000)
    internal: bool = False
    request_info: bool = False  # staff only: ask the requester for details (status becomes "Awaiting Requester")


class AssignRequest(BaseModel):
    assignee_id: Optional[str] = Field(None, max_length=64)  # None = unassign; "me" = the caller


class FeedbackRequest(BaseModel):
    outcome: Literal["fixed", "need_help"]
    rating: Optional[int] = Field(None, ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=2000)


class ReopenRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=1000)


class SuggestionReview(BaseModel):
    decision: Literal["approve", "reject"]
