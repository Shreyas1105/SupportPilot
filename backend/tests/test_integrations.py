"""Jira, SMTP and inbound email, exercised through the REAL client code against local servers that speak the real protocols."""
import pytest

from app import pipeline
from app.config import settings
from app.integrations import inbox
from app.integrations.errors import IntegrationError
from app.integrations.jira import JiraClient
from app.integrations.notifier import Notifier
from app.routers import ops

REQ = dict(requester_name="Priya Nair", requester_email="priya.nair@acme.com", department="Finance")
LOCKED = ("Account locked", "My account is locked after too many password attempts.")        # resolves automatically
PHISH = ("Phishing email received", "I clicked a link in a fake invoice email, what should I do?")  # always escalates


def ticket(repo, subj=LOCKED, **kw):
    return pipeline.process_ticket(repo, subject=subj[0], description=subj[1], **{**REQ, **kw})


# ------------------------------------------------------------------ Jira
def test_ticket_creates_a_real_jira_issue_and_follows_its_status(repo, services):
    d = ticket(repo)
    row = d["jira"]
    issue = services.jira.issues[row["jira_issue_key"]]
    assert row["jira_issue_key"] == "SUP-1" and row["mode"] == "jira-cloud" and row["jira_url"].endswith("/browse/SUP-1")
    assert issue["fields"]["summary"].startswith("[Access] Account locked")
    assert d["ticket"]["ticket_id"] in str(issue["fields"]["description"]) and issue["fields"]["priority"]["name"] in {"Highest", "High", "Medium", "Low"}
    assert issue["status"] == "Done" and row["jira_status"] == "Done"        # the stored status is what Jira says, not what we assumed
    assert any("Resolved automatically" in str(c[1]) for c in services.jira.comments)


def test_escalated_ticket_moves_issue_to_in_progress_with_reason(repo, services):
    d = ticket(repo, PHISH)
    assert d["ticket"]["status"] == "Escalated" and services.jira.issues[d["jira"]["jira_issue_key"]]["status"] == "In Progress"
    assert any("Escalated to" in str(c[1]) for c in services.jira.comments)


def test_jira_outage_never_breaks_a_ticket_and_can_be_synced_later(repo, services):
    services.jira.fail_create = 500
    d = ticket(repo)
    assert d["ticket"]["status"] == "AI Resolved" and d["jira"] is None
    assert any(a["action"] == "jira_sync_failed" for a in d["activity"])
    services.jira.fail_create = None
    assert JiraClient(repo).sync_missing() == {"created": 1, "failed": 0}
    assert repo.count("jira_tickets") == 1 and list(services.jira.issues.values())[0]["status"] == "Done"
    assert JiraClient(repo).sync_missing() == {"created": 0, "failed": 0}      # idempotent: no duplicate issues
    assert len(services.jira.issues) == 1


def test_wrong_credentials_give_a_helpful_error(repo, monkeypatch):
    monkeypatch.setattr(settings, "jira_api_token", "wrong")
    with pytest.raises(IntegrationError, match="401.*JIRA_API_TOKEN"):
        JiraClient(repo).create_issue({"ticket_id": "T1", "subject": "x", "description": "y"})
    res = JiraClient(repo).check()
    assert res["ok"] is False and "401" in res["message"]


def test_check_reports_success_and_bad_project(repo, monkeypatch):
    assert JiraClient(repo).check() == {"ok": True, "message": "Connected as Jira Bot."}
    monkeypatch.setattr(settings, "jira_project_key", "NOPE")
    assert JiraClient(repo).check()["ok"] is False


def test_projects_without_a_priority_field_still_work(repo, services):
    services.jira.reject_priority = True
    assert ticket(repo)["jira"]["jira_issue_key"] == "SUP-1"
    assert "priority" not in list(services.jira.issues.values())[0]["fields"]


def test_workflow_without_the_wanted_transition_is_reported_not_hidden(repo, services):
    services.jira.custom_workflow = {"To Do": ["In Progress"], "In Progress": ["To Do"]}      # no "Done" state at all
    d = ticket(repo)
    assert d["jira"]["jira_status"] == "To Do" and d["ticket"]["status"] == "AI Resolved"
    fails = [a for a in d["activity"] if a["action"] == "jira_sync_failed"]
    assert fails and "no transition to 'Done'" in fails[0]["details"]["error"] and "In Progress" in fails[0]["details"]["error"]


def test_jira_not_configured_does_nothing_and_says_so(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "jira_base_url", "")
    d = ticket(repo)
    assert d["jira"] is None and repo.count("jira_tickets") == 0 and services.jira.calls == []
    info = ops.integrations(user={"role": "admin"})["jira"]
    assert info["configured"] is False and info["total"] == 0 and "Not configured" in JiraClient(repo).check()["message"]


def test_demo_tickets_never_reach_jira_or_email(repo, services):
    d = ticket(repo, source="demo", integrations=False)
    assert d["ticket"]["status"] == "AI Resolved" and services.jira.calls == [] and services.smtp.messages == [] and repo.count("notifications") == 0
    assert JiraClient(repo).sync_missing() == {"created": 0, "failed": 0}      # demo tickets are never back-filled either


# ------------------------------------------------------------------ SMTP
def test_emails_are_really_delivered_with_the_right_headers(repo, services):
    d = ticket(repo)
    subjects = [m["Subject"] for m in services.smtp.messages]
    assert len(subjects) == 2 and any("We received your request" in s for s in subjects) and any("Suggested fix" in s for s in subjects)
    m = services.smtp.messages[-1]
    assert m["To"] == "priya.nair@acme.com" and m["From"] == "support@helpdesk.example.com" and d["ticket"]["ticket_id"] in m["Subject"]
    assert m["Auto-Submitted"] == "auto-generated" and "1." in m.get_body("plain").get_content()
    html = m.get_body("html").get_content()
    assert "#6089C9" in html and "#462E25" in html and "#F7ECE6" in html
    from html import escape
    for step in d["response"]["steps"]:
        assert escape(" ".join(step.split())) in html
    assert {n["status"] for n in d["notifications"]} == {"sent"}


def test_ticket_mail_escapes_input_and_links_to_portal(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "app_url", "https://help.example.org")
    t = {"ticket_id": "TKT-123", "subject": "<b>Outlook</b>"}
    Notifier(repo).escalated(t, "employee@example.com", "IT", "Review needed", steps=["Check A & B", "Restart"])
    message = services.smtp.messages[-1]
    html = message.get_body("html").get_content()
    assert "&lt;b&gt;Outlook&lt;/b&gt;" in html and "Check A &amp; B" in html
    assert 'href="https://help.example.org/tickets/TKT-123"' in html
    assert "2. Restart" in message.get_body("plain").get_content()


def test_failed_email_is_recorded_truthfully_and_retried(repo, services):
    services.smtp.refuse = True
    d = ticket(repo)
    assert d["ticket"]["status"] == "AI Resolved" and d["notifications"] and all(n["status"].startswith("failed") for n in d["notifications"])
    assert services.smtp.messages == []
    services.smtp.refuse = False
    n = len(d["notifications"])
    assert Notifier(repo).retry_failed() == {"sent": n, "failed": 0} and len(services.smtp.messages) == n
    assert all(m.get_body("html") and m.get_body("plain") for m in services.smtp.messages)
    assert all(x["status"] == "sent" for x in repo.list("notifications"))


def test_smtp_not_configured_sends_and_records_nothing(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    d = ticket(repo)
    assert d["notifications"] == [] and services.smtp.messages == [] and "Not configured" in Notifier(repo).check()["message"]
    assert ops.integrations(user={"role": "admin"})["email"]["configured"] is False


def test_smtp_check(repo, monkeypatch):
    assert Notifier(repo).check()["ok"] is True
    monkeypatch.setattr(settings, "smtp_port", 1)
    assert Notifier(repo).check()["ok"] is False


# This module exercises the optional mode that accepts authenticated mail from new senders.
@pytest.fixture(autouse=True)
def accept_new_email_senders(monkeypatch):
    monkeypatch.setattr(settings, "inbox_accept_unknown", True)


def test_unregistered_sender_in_account_only_mode(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "inbox_accept_unknown", False)
    services.mailbox.add()
    assert inbox.poll_once(repo)["skipped"] == 1
    assert repo.count("tickets") == 0


# ------------------------------------------------------------------ inbound email
def test_email_becomes_a_ticket_through_the_full_pipeline(repo, services):
    services.mailbox.add(subject="Laptop will not power on", body="My laptop does not turn on even with the charger connected.")
    res = inbox.poll_once(repo)
    assert (res["tickets"], res["failed"]) == (1, 0)
    t = repo.list("tickets")[0]
    assert t["source"] == "email" and t["subject"] == "Laptop will not power on" and t["category"] == "Hardware"
    u = repo.get("users", t["user_id"])
    assert u["email"] == "priya.nair@acme.com" and u["name"] == "Priya Nair" and u["role"] == "employee" and not u.get("password_hash")
    d = pipeline.get_ticket_detail(repo, t["ticket_id"])
    assert d["response"] and d["jira"] and d["agent_runs"]                                   # same pipeline as the portal
    assert any("Suggested fix" in m["Subject"] or "Escalated" in m["Subject"] for m in services.smtp.messages)
    assert services.mailbox.messages[0]["seen"] and repo.count("inbound_emails") == 1


def test_one_email_is_never_two_tickets(repo, services):
    services.mailbox.add(message_id="<same@acme.com>")
    inbox.poll_once(repo)
    services.mailbox.add(message_id="<same@acme.com>")                                      # provider delivers it again
    res = inbox.poll_once(repo)
    assert res["duplicates"] == 1 and res["tickets"] == 0 and repo.count("tickets") == 1


@pytest.mark.parametrize("kwargs,why", [
    (dict(auth=None), "not verified"),
    (dict(auth="mx.example.com; spf=fail; dkim=fail"), "not verified"),
    (dict(headers={"Auto-Submitted": "auto-replied"}), "automatic"),
    (dict(headers={"Precedence": "bulk"}), "automatic"),
    (dict(headers={"List-Id": "<news.acme.com>"}), "automatic"),
    (dict(subject="Automatic reply: out of office"), "automatic"),
    (dict(sender="MAILER-DAEMON@acme.com", subject="Undeliverable: hello"), "automatic"),
    (dict(sender="support@helpdesk.example.com"), "own address"),
])
def test_unsafe_or_automatic_mail_never_opens_tickets(repo, services, kwargs, why):
    services.mailbox.add(**kwargs)
    res = inbox.poll_once(repo)
    assert res["tickets"] == 0 and res["skipped"] == 1 and repo.count("tickets") == 0 and why in res["details"][0]["outcome"]
    assert services.mailbox.messages[0]["seen"]                                              # skipped mail is not re-read forever


def test_domain_allow_list(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "inbox_allowed_domains", ["acme.com"])
    services.mailbox.add(sender="Eve <eve@evil.example>")
    services.mailbox.add(sender="Priya <priya.nair@acme.com>", message_id="<2@acme.com>")
    res = inbox.poll_once(repo)
    assert res["tickets"] == 1 and res["skipped"] == 1


def test_auth_check_can_be_turned_off_for_providers_that_add_no_headers(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "inbox_require_auth", False)
    services.mailbox.add(auth=None)
    assert inbox.poll_once(repo)["tickets"] == 1


def test_html_only_mail_and_quoted_history(repo, services):
    services.mailbox.add(html=True, subject="Re: Printer offline",
                         body="<html><style>p{}</style><body><p>The printer on floor 3 is offline.</p><div>Nothing prints.</div>"
                              "<p>On Mon, 3 Nov 2026 at 10:00, IT wrote:</p><p>&gt; old quoted text</p></body></html>")
    inbox.poll_once(repo)
    t = repo.list("tickets")[0]
    assert t["subject"] == "Printer offline" and "floor 3" in t["description"] and "Nothing prints" in t["description"]
    assert "quoted" not in t["description"] and "p{}" not in t["description"]


def test_reply_to_an_ai_answer_hands_the_ticket_to_a_human(repo, services):
    d = ticket(repo)
    tid = d["ticket"]["ticket_id"]
    assert d["ticket"]["status"] == "AI Resolved"
    services.mailbox.add(subject=f"Re: [{tid}] Suggested fix: Account locked", body="I tried the steps and it is still locked.")
    res = inbox.poll_once(repo)
    assert res["replies"] == 1 and res["tickets"] == 0 and repo.count("tickets") == 1
    after = pipeline.get_ticket_detail(repo, tid)
    assert after["ticket"]["status"] == "Escalated" and after["escalation"]["status"] == "Open"
    assert services.jira.issues[after["jira"]["jira_issue_key"]]["status"] == "In Progress"
    assert any(a["action"] == "feedback" for a in after["activity"])
    assert any("still locked" in c["body"] for c in repo.list("ticket_comments", {"ticket_id": tid}))


def test_reply_from_a_stranger_is_ignored_and_other_replies_are_just_logged(repo, services):
    tid = ticket(repo, PHISH)["ticket"]["ticket_id"]                                          # already Escalated
    services.mailbox.add(sender="Mallory <mallory@evil.example>", subject=f"Re: [{tid}] hi", body="hello")
    services.mailbox.add(subject=f"Re: [{tid}] hi", body="Any news?", message_id="<2@acme.com>")
    res = inbox.poll_once(repo)
    assert res["skipped"] == 1 and res["replies"] == 1 and repo.count("tickets") == 1
    comments = repo.list("ticket_comments", {"ticket_id": tid})
    assert len(comments) == 1 and comments[0]["via"] == "email" and comments[0]["body"] == "Any news?"


def test_a_failure_leaves_the_message_unread_for_the_next_poll(repo, services, monkeypatch):
    services.mailbox.add()
    real = pipeline.process_ticket
    monkeypatch.setattr(pipeline, "process_ticket", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down")))
    res = inbox.poll_once(repo)
    assert res["failed"] == 1 and not services.mailbox.messages[0]["seen"] and repo.count("inbound_emails") == 0
    monkeypatch.setattr(pipeline, "process_ticket", real)
    assert inbox.poll_once(repo)["tickets"] == 1


def test_poll_is_capped_per_run(repo, services, monkeypatch):
    monkeypatch.setattr(settings, "inbox_max_per_poll", 3)
    for i in range(5):
        services.mailbox.add(message_id=f"<m{i}@acme.com>", subject=f"Cannot connect to VPN {i}")
    assert inbox.poll_once(repo)["tickets"] == 3 and inbox.poll_once(repo)["tickets"] == 2


def test_mailbox_errors_are_explained(repo, services, monkeypatch):
    services.mailbox.login_ok = False
    with pytest.raises(IntegrationError, match="login failed"):
        inbox.poll_once(repo)
    services.mailbox.login_ok, services.mailbox.reachable = True, False
    with pytest.raises(IntegrationError, match="Could not reach"):
        inbox.poll_once(repo)
    monkeypatch.setattr(settings, "imap_host", "")
    with pytest.raises(IntegrationError, match="not configured"):
        inbox.poll_once(repo)
    assert inbox.check()["ok"] is False


def test_admin_routes(repo, services):
    services.mailbox.add()
    out = ops.poll_inbox(user={"role": "admin"})
    assert out["tickets"] == 1
    info = ops.integrations(user={"role": "admin"})
    assert info["inbox"]["configured"] and info["inbox"]["tickets_created"] == 1 and info["inbox"]["last_result"]["tickets"] == 1
    assert info["inbox"]["recent"][0]["outcome"] == "ticket created" and info["jira"]["configured"] and info["email"]["failed"] == 0
    assert ops.check_integrations(user={"role": "admin"}) == {
        "jira": {"ok": True, "message": "Connected as Jira Bot."},
        "email": {"ok": True, "message": "Connected to 127.0.0.1 as anonymous."},
        "inbox": {"ok": True, "message": "Connected to imap.example.com as support@helpdesk.example.com."}}
    assert ops.retry_integrations(user={"role": "admin"}) == {"jira": {"created": 0, "failed": 0}, "email": {"sent": 0, "failed": 0}}
    monkeypatch_status = None  # noqa: F841
    services.mailbox.login_ok = False
    with pytest.raises(Exception) as e:
        ops.poll_inbox(user={"role": "admin"})
    assert getattr(e.value, "status_code", None) == 502 and ops.integrations(user={"role": "admin"})["inbox"]["last_error"]
