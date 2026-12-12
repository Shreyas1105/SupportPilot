import pytest
from pydantic import ValidationError

from app.routers import tickets
from app.schemas import AnalyzeRequest, TicketCreate


@pytest.mark.parametrize("category,subject,expected", [
    ("Software", "VPN connection failed", "Software"),
    ("Security", "VPN connection failed", "Security"),
    ("Email", "Suspected phishing email", "Security"),
])
def test_category_preview_matches_saved_ticket(repo, make_user, category, subject, expected):
    user = make_user("employee")
    fields = dict(category=category, subject=subject, description="I need assistance with this issue.")
    preview = tickets.analyze_ticket(AnalyzeRequest(**fields), user=user)
    assert preview["classification"]["category"] == expected
    created = tickets.create_ticket(TicketCreate(**fields), user=user)
    assert repo.get("tickets", created["ticket"]["ticket_id"])["category"] == expected


@pytest.mark.parametrize("model", [AnalyzeRequest, TicketCreate])
def test_unknown_category_rejected(model):
    with pytest.raises(ValidationError):
        model(category="Unknown", subject="Cannot log in", description="Password reset failed.")
