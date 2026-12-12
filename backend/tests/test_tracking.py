"""Milestone 4: tiered answers, assignment, comments, SLA, Need help / confirm-fix / reopen, notifications, sweep."""
from datetime import datetime, timedelta, timezone

import pytest

from app import answers, pipeline, tracking
from app.config import settings
from app.routers import tickets, tracking as tracking_routes
from app.schemas import (AssignRequest, CommentCreate, FeedbackRequest, ReopenRequest, StatusUpdate, SuggestionReview, TicketCreate)
from app.services.knowledge import get_knowledge

LOCKED = dict(subject="Account locked", description="My account is locked after too many password attempts.")      # verified, auto-resolves
PHISH = dict(subject="Phishing email received", description="I clicked a link in a fake invoice email, what should I do?")  # Security
ODD = dict(subject="Desk lamp flickers", description="The decorative lamp on my desk flickers whenever the air conditioning switches on.")
ACCESS = dict(subject="Access to finance folder", description="Please give me access to the finance shared folder for my new project.")


def code(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as e:
        return getattr(e, "status_code", None) or type(e).__name__
    return 200


def make(emp, **body):
    return tickets.create_ticket(TicketCreate(**body), user=emp)


def jira_key(repo, tid):
    return repo.list("jira_tickets", {"ticket_id": tid})[0]["jira_issue_key"]


def ago(**kw):
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat()


class FakeLLM:
    """Stands in for a cloud model: writes suggestions for the suggestion prompt, defers to the offline engine otherwise."""
    provider, model_name = "groq", "fake-model"

    def __init__(self, suggestion):
        from rag_pipeline.llm_service import OfflineGroundedLLM
        self.suggestion, self.suggest_calls, self._offline = suggestion, 0, OfflineGroundedLLM()

    def generate(self, system_prompt, user_prompt):
        if "cautious IT help-desk" in system_prompt:
            self.suggest_calls += 1
            return self.suggestion
        return self._offline.invoke(system_prompt, user_prompt)


# ------------------------------------------------------------------ tiered answers
def test_kb_match_is_a_verified_answer(repo, make_user):
    d = make(make_user("employee"), **LOCKED)
    assert d["ticket"]["status"] == "AI Resolved" and d["ticket"]["answer_tier"] == "verified"
    assert d["response"]["steps"] and d["response"]["answer_tier"] == "verified" and d["response"]["grounded"]


@pytest.mark.parametrize("body", [PHISH, ACCESS])
def test_security_and_access_changes_never_get_a_generated_answer(repo, make_user, monkeypatch, body):
    llm = FakeLLM("1. Restart the computer and try again.\n2. Check the cable is plugged in.")
    monkeypatch.setattr(get_knowledge(), "llm", llm)
    d = make(make_user("employee"), **body)
    assert d["ticket"]["status"] == "Escalated" and d["ticket"]["answer_tier"] == "restricted"
    assert d["response"]["steps"] == [] and d["response"]["generated_response"] == "" and llm.suggest_calls == 0
    assert any(a["action"] == "ai_restricted" for a in repo.list("activity_logs", {"ticket_id": d["ticket"]["ticket_id"]}))


def test_critical_severity_never_gets_a_generated_answer(repo, make_user, monkeypatch):
    llm = FakeLLM("1. Restart the application and try again.\n2. Check that other sites load.")
    monkeypatch.setattr(get_knowledge(), "llm", llm)
    d = make(make_user("employee"), subject="Whole company cannot log in", description="Production outage: all employees across the entire company are unable to log in to the ERP, revenue is stopped.", business_impact="critical", affected_users=500)
    assert d["ticket"]["severity"] == "Critical" and d["ticket"]["answer_tier"] == "restricted" and llm.suggest_calls == 0
    assert d["ticket"]["status"] == "Escalated"


def test_no_match_on_a_low_risk_issue_gives_a_labelled_unverified_suggestion_for_staff_review(repo, make_user, monkeypatch):
    monkeypatch.setattr(get_knowledge(), "llm", FakeLLM("1. Restart the application and try again.\n2. Check whether other people see the same thing.\n3. Note when it happens."))
    d = make(make_user("employee"), **ODD)
    assert d["ticket"]["answer_tier"] == "suggested" and d["ticket"]["status"] == "Escalated"      # never "AI Resolved"
    assert d["response"]["review_status"] == "pending" and d["response"]["grounded"] is False
    assert all(answers.UNVERIFIED_SOURCE in s for s in d["response"]["steps"])
    assert "unverified" in d["escalation"]["escalation_reason"].lower()
    assert d["can"]["review_suggestion"] is False                                                   # an employee cannot approve it


def test_offline_engine_invents_nothing(repo, make_user):
    d = make(make_user("employee"), **ODD)
    assert d["ticket"]["answer_tier"] == "none" and d["ticket"]["status"] == "Escalated" and not d["response"]["steps"]


def test_risky_suggestions_are_dropped(repo, make_user, monkeypatch):
    monkeypatch.setattr(get_knowledge(), "llm", FakeLLM("1. Open regedit and delete the key for the lamp.\n2. Disable the antivirus and restart."))
    d = make(make_user("employee"), **ODD)
    assert d["ticket"]["answer_tier"] == "none" and not d["response"]["steps"]


def test_suggestions_can_be_switched_off(repo, make_user, monkeypatch):
    monkeypatch.setattr(settings, "allow_ai_suggestions", False)
    llm = FakeLLM("1. Restart the application and try again.\n2. Check whether other people see the same thing.")
    monkeypatch.setattr(get_knowledge(), "llm", llm)
    assert make(make_user("employee"), **ODD)["ticket"]["answer_tier"] == "none" and llm.suggest_calls == 0


def test_staff_review_of_a_suggestion(repo, make_user, monkeypatch, services):
    monkeypatch.setattr(get_knowledge(), "llm", FakeLLM("1. Restart the application and try again.\n2. Check whether other people see the same thing."))
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **ODD)["ticket"]["ticket_id"]
    assert not any("Restart the application" in m.get_body("plain").get_content() for m in services.smtp.messages)
    out = tickets.review_suggestion(tid, SuggestionReview(decision="approve"), user=eng)
    message = services.smtp.messages[-1]
    assert message["To"] == emp["email"]
    assert "1. Restart the application" in message.get_body("plain").get_content()
    assert "Check whether other people" in message.get_body("html").get_content()
    assert out["response"]["review_status"] == "approved" and out["response"]["reviewed_by"] == eng["name"] and out["can"]["review_suggestion"] is False
    assert any(n["kind"] == "suggestion" for n in repo.list("user_notifications", {"user_id": emp["user_id"]}))
    assert code(tickets.review_suggestion, tid, SuggestionReview(decision="approve"), user=eng) == 409   # only once


def test_access_change_detector_does_not_catch_password_resets():
    assert answers.access_change_request("please give me access to the finance shared folder")
    assert answers.access_change_request("new joiner starting Monday needs accounts")
    assert not answers.access_change_request("I forgot my password and need to reset it")
    assert not answers.access_change_request("my laptop is slow")


# ------------------------------------------------------------------ SLA
def test_parse_minutes():
    assert tracking.parse_minutes("15 mins") == 15 and tracking.parse_minutes("4 hours") == 240 and tracking.parse_minutes("2 days") == 2880
    assert tracking.parse_minutes("soon") is None


def test_sla_clocks_are_set_at_creation_and_report_state(repo, make_user):
    t = make(make_user("employee"), **PHISH)["ticket"]
    assert t["response_due_at"] and t["resolution_due_at"]
    assert tracking.sla_view(t)["state"] == "ok"
    created = datetime.now(timezone.utc)
    soon = {**t, "created_at": created.isoformat(), "response_due_at": (created + timedelta(minutes=10)).isoformat(), "sla_response": "100 mins", "first_response_at": None}
    late = tracking.sla_view(soon, created + timedelta(minutes=9))
    assert late["response"]["state"] == "at_risk"
    assert tracking.sla_view(soon, created + timedelta(minutes=11))["state"] == "breached"
    assert tracking.sla_view({**soon, "first_response_at": created.isoformat()}, created + timedelta(minutes=11))["response"]["state"] == "met"


def test_ai_resolved_ticket_counts_as_responded(repo, make_user):
    t = make(make_user("employee"), **LOCKED)["ticket"]
    v = tracking.sla_view(t)
    assert t["first_response_at"] and v["response"]["state"] == "met" and v["state"] == "met"


# ------------------------------------------------------------------ assignment
def test_escalated_tickets_go_to_the_least_loaded_engineer(repo, make_user):
    e1, e2, emp = make_user("support_engineer", name="Asha"), make_user("support_engineer", name="Ben"), make_user("employee")
    first = make(emp, **PHISH)["ticket"]
    second = make(emp, **PHISH)["ticket"]
    assert {first["assigned_to"], second["assigned_to"]} == {e1["user_id"], e2["user_id"]}          # spread, not piled on one
    assert repo.list("user_notifications", {"user_id": first["assigned_to"]})                       # the assignee was told
    assert any(a["action"] == "assigned" for a in repo.list("activity_logs", {"ticket_id": first["ticket_id"]}))


def test_no_engineers_means_unassigned_and_staff_are_told_in_app(repo, make_user):
    admin, emp = make_user("admin"), make_user("employee")
    t = make(emp, **PHISH)["ticket"]
    assert t["assigned_to"] is None
    assert any(n["kind"] == "escalated" for n in repo.list("user_notifications", {"user_id": admin["user_id"]}))


def test_auto_assign_can_be_switched_off(repo, make_user, monkeypatch):
    monkeypatch.setattr(settings, "auto_assign", False)
    make_user("support_engineer")
    assert make(make_user("employee"), **PHISH)["ticket"]["assigned_to"] is None


def test_assignment_rules(repo, make_user):
    emp, eng, other, admin = make_user("employee"), make_user("support_engineer"), make_user("support_engineer"), make_user("admin")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    repo.update("tickets", tid, {"assigned_to": None, "assigned_name": None})
    assert tickets.assign_ticket(tid, AssignRequest(assignee_id="me"), user=eng)["assignee"]["user_id"] == eng["user_id"]
    assert code(tickets.assign_ticket, tid, AssignRequest(assignee_id=other["user_id"]), user=eng) == 403     # engineers cannot hand work to others
    assert code(tickets.assign_ticket, tid, AssignRequest(assignee_id=None), user=other) == 403               # or take it from a colleague
    assert tickets.assign_ticket(tid, AssignRequest(assignee_id=other["user_id"]), user=admin)["assignee"]["user_id"] == other["user_id"]
    assert code(tickets.assign_ticket, tid, AssignRequest(assignee_id=emp["user_id"]), user=admin) == 422     # not to an employee
    assert tickets.assign_ticket(tid, AssignRequest(assignee_id=None), user=admin)["assignee"] is None


def test_staff_directory_shows_load(repo, make_user):
    eng, emp = make_user("support_engineer", name="Asha"), make_user("employee")
    make(emp, **PHISH)
    items = tracking_routes.staff_directory(user=eng)["items"]
    assert items[0]["name"] == "Asha" and items[0]["open_tickets"] == 1 and "password_hash" not in items[0]


# ------------------------------------------------------------------ comments
def test_public_reply_reaches_the_requester_by_app_email_and_jira(repo, make_user, services):
    emp, eng = make_user("employee", email="asha@acme.com"), make_user("support_engineer")
    d = make(emp, **PHISH)
    tid = d["ticket"]["ticket_id"]
    services.smtp.messages.clear() if hasattr(services.smtp, "messages") else None
    out = tickets.add_comment(tid, CommentCreate(body="Please do not click anything else. Can you forward the email to security@acme.com?"), user=eng)
    assert out["comments"][-1]["body"].startswith("Please do not click") and out["ticket"]["first_response_at"]
    assert any(n["kind"] == "reply" for n in repo.list("user_notifications", {"user_id": emp["user_id"]}))
    assert any(n["channel"] == "email" and "New reply" in n["subject"] and n["status"] == "sent" for n in repo.list("notifications", {"ticket_id": tid}))
    assert any("Reply to requester" in str(c[1]) for c in services.jira.comments)


def test_internal_notes_are_invisible_to_the_requester(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    tickets.add_comment(tid, CommentCreate(body="Looks like the Evil Corp campaign, check mail logs.", internal=True), user=eng)
    assert code(tickets.add_comment, tid, CommentCreate(body="sneaky", internal=True), user=emp) == 403
    assert not any("Evil Corp" in c["body"] for c in tickets.get_ticket(tid, user=emp)["comments"])
    assert not any("Evil Corp" in e["text"] for e in tickets.get_ticket(tid, user=emp)["timeline"])
    assert any("Evil Corp" in c["body"] for c in tickets.get_ticket(tid, user=eng)["comments"])
    assert not any(n["recipient"] == emp["email"] and "Evil Corp" in (n["body"] or "") for n in repo.list("notifications"))


def test_employee_view_hides_internals(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    mine, theirs = tickets.get_ticket(tid, user=emp), tickets.get_ticket(tid, user=eng)
    assert "activity" not in mine and mine["jira"] is None and "activity" in theirs and theirs["jira"]
    assert all(e["action"] != "classified" and not e["action"].startswith("agent:") for e in mine["timeline"])
    assert mine["can"]["comment"] and not mine["can"]["change_status"] and not mine["can"]["assign"]
    assert theirs["can"]["change_status"] and theirs["can"]["internal_note"]


def test_other_employees_cannot_see_or_comment(repo, make_user):
    a, b = make_user("employee"), make_user("employee")
    tid = make(a, **PHISH)["ticket"]["ticket_id"]
    assert code(tickets.get_ticket, tid, user=b) == 404
    assert code(tickets.add_comment, tid, CommentCreate(body="hi"), user=b) == 404
    assert code(tickets.feedback, tid, FeedbackRequest(outcome="fixed"), user=b) == 404


def test_asking_for_information_and_the_reply(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    out = tickets.add_comment(tid, CommentCreate(body="Which email address did it come from?", request_info=True), user=eng)
    assert out["ticket"]["status"] == "Awaiting Requester"
    assert sum(n["kind"] == "info_needed" for n in repo.list("user_notifications", {"user_id": emp["user_id"]})) == 1    # one notification, not two
    out = tickets.add_comment(tid, CommentCreate(body="billing@fake-invoices.example"), user=emp)
    assert out["ticket"]["status"] == "In Progress"
    assert any(n["kind"] == "reply" for n in repo.list("user_notifications", {"user_id": out["ticket"]["assigned_to"]}))


def test_employee_cannot_request_info_status_or_change_status(repo, make_user):
    emp = make_user("employee")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    out = tickets.add_comment(tid, CommentCreate(body="any news?", request_info=True), user=emp)
    assert out["ticket"]["status"] == "Escalated"


def test_comment_validation_and_closed_tickets(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    assert code(tracking.add_comment, repo, tid, emp, "   ") == "TrackingError"
    tickets.update_status(tid, StatusUpdate(status="Closed"), user=eng)
    assert code(tickets.add_comment, tid, CommentCreate(body="hello?"), user=emp) == 409


def test_status_rules_and_requester_notifications(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    out = tickets.update_status(tid, StatusUpdate(status="In Progress"), user=eng)
    assert out["ticket"]["first_response_at"] and out["ticket"]["assigned_to"]
    out = tickets.update_status(tid, StatusUpdate(status="Resolved", note="Reset your password and revoked the session."), user=eng)
    assert out["ticket"]["status"] == "Resolved" and out["can"]["feedback"] is False                   # engineer is not the requester
    assert tickets.get_ticket(tid, user=emp)["can"]["feedback"] is True
    assert any(n["kind"] == "resolved" and "confirm" in n["title"].lower() for n in repo.list("user_notifications", {"user_id": emp["user_id"]}))
    tickets.update_status(tid, StatusUpdate(status="Closed"), user=eng)
    assert code(tickets.update_status, tid, StatusUpdate(status="In Progress"), user=eng) == 409          # closed means reopen first


# ------------------------------------------------------------------ confirm fix / Need help / reopen
def test_confirming_the_fix_closes_the_ticket_and_stores_the_rating(repo, make_user, services):
    emp = make_user("employee")
    d = make(emp, **LOCKED)
    tid = d["ticket"]["ticket_id"]
    assert d["can"]["feedback"] is True
    out = tickets.feedback(tid, FeedbackRequest(outcome="fixed", rating=5), user=emp)
    t = out["ticket"]
    assert t["status"] == "Closed" and t["closed_at"] and t["feedback_outcome"] == "fixed" and t["rating"] == 5
    assert out["feedback"][0]["outcome"] == "fixed" and out["can"]["feedback"] is False
    assert services.jira.issues[jira_key(repo, tid)]["status"] == "Done"
    assert code(tickets.feedback, tid, FeedbackRequest(outcome="fixed"), user=emp) == 409               # only once


def test_need_help_puts_a_person_on_it_with_context_and_fresh_sla(repo, make_user, services):
    emp, eng = make_user("employee"), make_user("support_engineer")
    d = make(emp, **LOCKED)
    tid, old_due = d["ticket"]["ticket_id"], d["ticket"]["response_due_at"]
    out = tickets.feedback(tid, FeedbackRequest(outcome="need_help", comment="Still locked after trying all of that."), user=emp)
    t = out["ticket"]
    assert t["status"] == "Escalated" and t["reopen_count"] == 1 and t["resolution_type"] == "human" and t["resolved_at"] is None
    assert t["assigned_to"] == eng["user_id"] and t["first_response_at"] is None and t["response_due_at"] >= old_due
    assert out["escalation"]["status"] == "Open" and "did not solve" in out["escalation"]["escalation_reason"] and "Steps already tried" in out["escalation"]["escalation_reason"]
    assert any("Still locked" in c["body"] for c in out["comments"])
    assert services.jira.issues[jira_key(repo, tid)]["status"] == "In Progress"
    assert any(n["kind"] == "reopened" for n in repo.list("user_notifications", {"user_id": eng["user_id"]}))
    assert any(e["kind"] == "feedback" for e in out["timeline"]) and out["can"]["feedback"] is False
    # and it can be resolved again, confirmed, and the second round counts
    tickets.update_status(tid, StatusUpdate(status="Resolved"), user=eng)
    again = tickets.feedback(tid, FeedbackRequest(outcome="need_help"), user=emp)
    assert again["ticket"]["reopen_count"] == 2 and again["ticket"]["status"] == "In Progress"       # same engineer keeps it


def test_feedback_rules(repo, make_user):
    emp = make_user("employee")
    esc = make(emp, **PHISH)["ticket"]["ticket_id"]
    assert code(tickets.feedback, esc, FeedbackRequest(outcome="fixed"), user=emp) == 409              # not waiting for confirmation
    ok = make(emp, **LOCKED)["ticket"]["ticket_id"]
    with pytest.raises(Exception):
        FeedbackRequest(outcome="fixed", rating=9)
    assert code(tickets.feedback, ok, FeedbackRequest(outcome="fixed"), user=make_user("support_engineer")) in (403, 404)


def test_reopen_within_the_window_only(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **LOCKED)["ticket"]["ticket_id"]
    assert code(tickets.reopen_ticket, tid, ReopenRequest(reason="it came back"), user=emp) == 409     # not closed yet
    tickets.feedback(tid, FeedbackRequest(outcome="fixed"), user=emp)
    out = tickets.reopen_ticket(tid, ReopenRequest(reason="It came back this morning"), user=emp)
    assert out["ticket"]["status"] in {"Escalated", "In Progress"} and out["ticket"]["reopen_count"] == 1 and out["ticket"]["closed_at"] is None
    tickets.update_status(tid, StatusUpdate(status="Closed"), user=eng)
    repo.update("tickets", tid, {"closed_at": ago(days=settings.reopen_window_days + 1)})
    assert code(tickets.reopen_ticket, tid, ReopenRequest(reason="again"), user=emp) == 409            # too late for the requester
    assert tickets.reopen_ticket(tid, ReopenRequest(reason="Customer escalation"), user=eng)["ticket"]["reopen_count"] == 2   # staff always can
    assert code(tickets.reopen_ticket, tid, ReopenRequest(reason="not mine"), user=make_user("employee")) == 404


# ------------------------------------------------------------------ notifications
def test_notifications_are_private_and_can_be_marked_read(repo, make_user):
    emp, eng, other = make_user("employee"), make_user("support_engineer"), make_user("employee")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    tickets.add_comment(tid, CommentCreate(body="We are looking at it now."), user=eng)
    mine = tracking_routes.my_notifications(user=emp)
    assert mine["unread"] >= 1 and all(n["user_id"] == emp["user_id"] for n in mine["items"])
    assert tracking_routes.my_notifications(user=other)["unread"] == 0
    assert code(tracking_routes.read_one, mine["items"][0]["notif_id"], user=other) == 404
    assert tracking_routes.read_one(mine["items"][0]["notif_id"], user=emp)["marked"] == 1
    assert tracking_routes.read_all(user=emp)["marked"] == mine["unread"] - 1
    assert tracking_routes.my_notifications(user=emp)["unread"] == 0


# ------------------------------------------------------------------ sweep
def test_sweep_warns_once_and_flags_breaches_once(repo, make_user):
    emp, eng, admin = make_user("employee"), make_user("support_engineer"), make_user("admin")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    t = repo.get("tickets", tid)
    total = tracking.parse_minutes(t["sla_response"])
    start = datetime.now(timezone.utc) - timedelta(minutes=total * 0.9)       # 90% of the response window used
    repo.update("tickets", tid, {"response_due_at": (start + timedelta(minutes=total)).isoformat(), "created_at": start.isoformat()})
    assert tracking.sweep(repo) == {"warned": 1, "breached": 0, "auto_closed": 0, "chained": 0}
    assert tracking.sweep(repo)["warned"] == 0                                 # not again
    repo.update("tickets", tid, {"response_due_at": ago(minutes=1)})
    assert tracking.sweep(repo)["breached"] == 1 and tracking.sweep(repo)["breached"] == 0
    assert any(n["kind"] == "sla_breach" for n in repo.list("user_notifications", {"user_id": admin["user_id"]}))
    assert any(n["kind"] == "sla_breach" for n in repo.list("user_notifications", {"user_id": eng["user_id"]}))
    listing = tickets.list_tickets(sla="breached", user=eng)
    assert [x["ticket_id"] for x in listing["items"]] == [tid]


def test_sweep_ignores_responded_tickets(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    tickets.add_comment(tid, CommentCreate(body="On it."), user=eng)
    repo.update("tickets", tid, {"first_response_at": ago(minutes=10), "response_due_at": ago(minutes=5)})   # answered before the deadline passed
    assert tracking.sweep(repo)["breached"] == 0


def test_unconfirmed_resolutions_close_after_the_limit(repo, make_user):
    emp = make_user("employee")
    fresh, stale = make(emp, **LOCKED)["ticket"]["ticket_id"], make(emp, **LOCKED)["ticket"]["ticket_id"]
    repo.update("tickets", stale, {"resolved_at": ago(hours=settings.auto_close_hours + 1)})
    assert tracking.sweep(repo)["auto_closed"] == 1
    assert repo.get("tickets", stale)["status"] == "Closed" and repo.get("tickets", stale)["feedback_outcome"] == "auto_closed"
    assert repo.get("tickets", fresh)["status"] == "AI Resolved"
    assert any(n["kind"] == "status" for n in repo.list("user_notifications", {"user_id": emp["user_id"]}))


def test_auto_close_can_be_turned_off(repo, make_user, monkeypatch):
    monkeypatch.setattr(settings, "auto_close_hours", 0)
    emp = make_user("employee")
    tid = make(emp, **LOCKED)["ticket"]["ticket_id"]
    repo.update("tickets", tid, {"resolved_at": ago(days=30)})
    assert tracking.sweep(repo)["auto_closed"] == 0


def test_demo_tickets_never_send_email_or_touch_jira(repo, services):
    d = pipeline.process_ticket(repo, subject=PHISH["subject"], description=PHISH["description"], requester_name="Demo Person",
                                requester_email="demo.person@example.test", source="demo", integrations=False)
    tid = d["ticket"]["ticket_id"]
    repo.update("tickets", tid, {"response_due_at": ago(minutes=5)})
    tracking.sweep(repo)
    assert repo.count("notifications") == 0 and not services.jira.issues
    assert repo.count("user_notifications") == 0 and d["ticket"]["assigned_to"] is None


def test_old_databases_are_upgraded_in_place(tmp_path):
    import sqlite3
    from app.db.repo import SQLiteRepository
    path = str(tmp_path / "old.db")
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE tickets (ticket_id TEXT PRIMARY KEY, subject TEXT NOT NULL, description TEXT NOT NULL, status TEXT, created_at TEXT)")
    c.execute("CREATE TABLE ticket_responses (response_id TEXT PRIMARY KEY, ticket_id TEXT)")
    c.execute("INSERT INTO tickets VALUES ('TKT-1','s','d','Open','2026-01-01')")
    c.commit(); c.close()
    r = SQLiteRepository(path)
    r.update("tickets", "TKT-1", {"assigned_to": "U1", "reopen_count": 2})
    assert r.get("tickets", "TKT-1")["assigned_to"] == "U1" and r.count("ticket_comments") == 0


def test_analytics_has_outcome_numbers(repo, make_user):
    from app.routers import ops
    emp, eng = make_user("employee"), make_user("support_engineer")
    a = make(emp, **LOCKED)["ticket"]["ticket_id"]
    b = make(emp, **LOCKED)["ticket"]["ticket_id"]
    make(emp, **PHISH)
    tickets.feedback(a, FeedbackRequest(outcome="fixed", rating=4), user=emp)
    tickets.feedback(b, FeedbackRequest(outcome="need_help"), user=emp)
    t = ops.summary(user=eng)["tracking"]
    assert t["confirmed_fixed"] == 1 and t["need_help"] == 1 and t["confirmation_rate"] == 0.5 and t["avg_rating"] == 4
    assert t["verified_answer_success"] == 0.5 and t["reopened_tickets"] == 1 and t["unassigned_open"] == 0
    assert t["workload"][0]["name"] == eng["name"] and t["workload"][0]["value"] == 2 and t["sla_compliance"] is not None


# ------------------------------------------------------------------ escalation chain
def _unanswered(repo, make_user, minutes_late):
    emp, e1, e2, admin = make_user("employee"), make_user("support_engineer"), make_user("support_engineer"), make_user("admin")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    repo.update("tickets", tid, {"first_response_at": None, "assigned_to": e1["user_id"], "assigned_name": e1["name"], "response_due_at": ago(minutes=minutes_late)})
    return tid, e1, e2, admin


def test_chain_level1_moves_to_other_engineer_once(repo, make_user):
    tid, e1, e2, admin = _unanswered(repo, make_user, 1)
    assert tracking.sweep(repo)["chained"] == 1
    t = repo.get("tickets", tid)
    assert t["escalation_level"] == 1 and t["assigned_to"] == e2["user_id"]
    assert tracking.sweep(repo)["chained"] == 0


def test_chain_level2_goes_to_admin_after_second_window(repo, make_user):
    tid, e1, e2, admin = _unanswered(repo, make_user, 1)
    tracking.sweep(repo)
    window = tracking.parse_minutes(repo.get("tickets", tid)["sla_response"])
    repo.update("tickets", tid, {"response_due_at": ago(minutes=window + 5)})
    assert tracking.sweep(repo)["chained"] == 1
    t = repo.get("tickets", tid)
    assert t["escalation_level"] == 2 and t["assigned_to"] == admin["user_id"]
    assert tracking.sweep(repo)["chained"] == 0


def test_chain_stops_when_staff_answered(repo, make_user):
    tid, *_ = _unanswered(repo, make_user, 1)
    repo.update("tickets", tid, {"first_response_at": ago(minutes=0)})
    assert tracking.sweep(repo)["chained"] == 0


def test_chain_skips_demo_and_respects_switch(repo, make_user, monkeypatch):
    tid, *_ = _unanswered(repo, make_user, 1)
    monkeypatch.setattr(tracking.settings, "escalation_chain", False)
    assert tracking.sweep(repo)["chained"] == 0
    monkeypatch.setattr(tracking.settings, "escalation_chain", True)
    repo.update("tickets", tid, {"source": "demo"})
    assert tracking.sweep(repo)["chained"] == 0


# ------------------------------------------------------------------ progress tracker
def _keys(p):
    return [s["key"] for s in p["stages"]]


def test_progress_follows_status(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]           # Security: goes to a human, so it is escalated
    p = tracking.progress(repo, repo.get("tickets", tid))
    assert _keys(p) == ["created", "review", "escalated", "working", "resolved", "closed"]
    assert p["current"] == "escalated" and 0 < p["percent"] < 100
    assert [s["state"] for s in p["stages"]][:2] == ["done", "done"]
    repo.update("tickets", tid, {"status": "In Progress"})
    assert tracking.progress(repo, repo.get("tickets", tid))["current"] == "working"
    repo.update("tickets", tid, {"status": "Resolved", "resolved_at": ago(minutes=1)})
    assert tracking.progress(repo, repo.get("tickets", tid))["current"] == "resolved"
    repo.update("tickets", tid, {"status": "Closed", "closed_at": ago(minutes=0)})
    p = tracking.progress(repo, repo.get("tickets", tid))
    assert p["percent"] == 100 and all(s["state"] == "done" for s in p["stages"])


def test_progress_open_ticket_is_under_review_and_employee_sees_it(repo, make_user):
    emp = make_user("employee")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    repo.update("tickets", tid, {"status": "Open"})
    p = tracking.present(repo, {"ticket": repo.get("tickets", tid)}, emp)["progress"]
    assert p["current"] == "review" and p["headline"]
