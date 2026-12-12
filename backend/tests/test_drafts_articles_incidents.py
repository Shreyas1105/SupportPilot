import pytest
from fastapi import HTTPException

from app import audit, drafts
from app.routers import admin as admin_router, articles as ar, audit as audit_router, incidents as inc_router, tickets as tr
from app.schemas import ArticleSubmit, CommentCreate, IncidentCreate, IncidentText, IncidentTicket, StatusUpdate
from app.services.knowledge import get_knowledge
from tests.test_tracking import FakeLLM, PHISH, make

VPN = dict(subject="VPN keeps disconnecting every ten minutes", description="Cisco VPN client drops the connection every 10 minutes since this morning")
GOOD = "1. Open the VPN client settings.\n2. Turn on the option to reconnect automatically.\n3. Restart the client and test."


# ---------------------------------------------------------------- AI drafted replies
def test_draft_reply_uses_ai_when_connected_and_sends_nothing(repo, make_user, monkeypatch):
    emp, eng = make_user("employee", name="Priya Nair"), make_user("support_engineer", name="Eve Engineer")
    tid = make(emp, **VPN)["ticket"]["ticket_id"]
    class L(FakeLLM):
        def generate(self, system_prompt, user_prompt):
            return "Please try turning on automatic reconnect in the VPN client." if "friendly reply" in system_prompt else super().generate(system_prompt, user_prompt)
    monkeypatch.setattr(get_knowledge(), "llm", L(GOOD))
    before = repo.count("ticket_comments")
    out = tr.draft_reply(tid, eng)
    assert out["source"] == "ai" and out["draft"].startswith("Hi Priya,") and "Eve\nIT Support" in out["draft"]
    assert repo.count("ticket_comments") == before          # nothing was sent
    assert "ai_reply_drafted" in {a["action"] for a in repo.list("audit_log")}


def test_refusal_marker_from_the_model_is_not_pasted_as_a_draft(repo, make_user, monkeypatch):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **VPN)["ticket"]["ticket_id"]
    class Refuses(FakeLLM):
        def generate(self, system_prompt, user_prompt):
            return "UNSUPPORTED_BY_DOCUMENTATION: The available enterprise documents do not cover this."
    monkeypatch.setattr(get_knowledge(), "llm", Refuses(GOOD))
    out = tr.draft_reply(tid, eng)
    assert out["source"] == "template" and "UNSUPPORTED" not in out["draft"]


def test_draft_reply_without_ai_falls_back_to_article_template(repo, make_user, monkeypatch):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **VPN)["ticket"]["ticket_id"]
    monkeypatch.setattr(get_knowledge().llm, "provider", "offline", raising=False)
    out = tr.draft_reply(tid, eng)
    assert out["source"] == "template" and out["draft"].startswith("Hi ")


def test_security_tickets_only_get_a_holding_reply_even_with_ai(repo, make_user, monkeypatch):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = make(emp, **PHISH)["ticket"]["ticket_id"]
    llm = FakeLLM(GOOD)
    monkeypatch.setattr(get_knowledge(), "llm", llm)
    out = tr.draft_reply(tid, eng)
    assert out["source"] == "holding" and "personally" in out["draft"] and llm.suggest_calls == 0


def test_employees_cannot_draft(repo, make_user):
    emp = make_user("employee")
    tid = make(emp, **VPN)["ticket"]["ticket_id"]
    from app.auth import staff_only
    with pytest.raises(HTTPException):
        staff_only(emp)


# ---------------------------------------------------------------- ticket -> article
def _solved(repo, make_user, monkeypatch=None):
    emp, eng = make_user("employee", name="Priya Nair", email="priya@acme.com"), make_user("support_engineer", name="Eve Engineer")
    tid = make(emp, subject="VPN drops, call me on 9876543210", description="Priya Nair here (priya@acme.com), VPN at 10.1.2.3 drops every 10 min")["ticket"]["ticket_id"]
    tr.add_comment(tid, CommentCreate(body="Turn on Auto-reconnect in the VPN client settings. Then restart the client. Test by staying connected for 15 minutes."), eng)
    return emp, eng, tid


def test_article_draft_needs_a_solved_ticket_and_removes_personal_details(repo, make_user, monkeypatch):
    emp, eng, tid = _solved(repo, make_user)
    repo.update("tickets", tid, {"status": "In Progress"})
    with pytest.raises(HTTPException) as e:
        tr.article_draft(tid, eng)
    assert e.value.status_code == 409
    repo.update("tickets", tid, {"status": "Resolved"})
    monkeypatch.setattr(get_knowledge().llm, "provider", "offline", raising=False)
    d = tr.article_draft(tid, eng)
    blob = d["title"] + d["content"]
    for secret in ("priya@acme.com", "9876543210", "10.1.2.3", "Priya", "Nair", tid):
        assert secret not in blob
    assert "Auto-reconnect" in d["content"] and d["category"]
    assert drafts.has_personal_details(blob) is False


def test_staff_submit_admin_publishes_and_retrieval_uses_it(repo, make_user, monkeypatch):
    emp, eng, tid = _solved(repo, make_user)
    admin = make_user("admin")
    repo.update("tickets", tid, {"status": "Resolved"})
    art = ar.submit(ArticleSubmit(title="Zorblax printer spools stall", content="Problem: the Zorblax label printer stops after two labels.\n\nSteps:\n1. Power-cycle the Zorblax label printer.\n2. Clear the Zorblax spool queue.\n3. Print again.", category="Hardware", ticket_id=tid), eng)
    assert art["status"] == "pending"
    kb = get_knowledge()
    kb.refresh_approved()
    assert not any("Zorblax" in d.title for d in kb.search("Zorblax label printer stops after two labels"))
    with pytest.raises(HTTPException):
        ar.submit(ArticleSubmit(title="Duplicate attempt here", content="x" * 60, category="Hardware", ticket_id=tid), eng)   # one per ticket
    out = ar.publish(art["article_id"], None, admin)
    assert out["status"] == "published" and out["reviewed_by"] == admin["name"]
    assert any("Zorblax" in d.title for d in kb.search("Zorblax label printer stops after two labels"))
    assert any(a["title"].startswith("Zorblax") for a in kb.list_articles())
    with pytest.raises(HTTPException) as e:
        ar.publish(art["article_id"], None, admin)
    assert e.value.status_code == 409
    assert {"article_submitted", "article_published"} <= {a["action"] for a in repo.list("audit_log")}


def test_article_with_personal_details_is_refused(repo, make_user):
    eng = make_user("support_engineer")
    with pytest.raises(HTTPException) as e:
        ar.submit(ArticleSubmit(title="Contact me for the fix", content="Email priya@acme.com for the steps to fix this problem. " * 2, category="Software", ticket_id=None), eng)
    assert e.value.status_code == 422


def test_rejected_article_never_reaches_retrieval(repo, make_user):
    eng, admin = make_user("support_engineer"), make_user("admin")
    art = ar.submit(ArticleSubmit(title="Quuxwidget sync fails often", content="Problem: Quuxwidget does not sync.\n\nSteps:\n1. Restart the Quuxwidget agent.\n2. Sign in again to Quuxwidget.", category="Software", ticket_id=None), eng)
    ar.reject(art["article_id"], None, admin)
    kb = get_knowledge()
    kb.refresh_approved()
    assert not any("Quuxwidget" in d.title for d in kb.search("Quuxwidget does not sync"))


# ---------------------------------------------------------------- major incidents
def _three(repo, make_user):
    eng = make_user("support_engineer", name="Eve")
    users = [make_user("employee") for _ in range(2)]
    ids = [make(users[0], **VPN)["ticket"]["ticket_id"], make(users[0], **VPN)["ticket"]["ticket_id"], make(users[1], **VPN)["ticket"]["ticket_id"]]
    return eng, users, ids


def test_incident_links_tickets_updates_once_per_person_and_resolves_all(repo, make_user):
    eng, (u1, u2), ids = _three(repo, make_user)
    before = repo.count("user_notifications")
    inc = inc_router.create(IncidentCreate(title="VPN outage in Bengaluru", description="Gateway down", severity="Critical", ticket_ids=ids), eng)
    assert len(inc["tickets"]) == 3 and repo.count("user_notifications") >= before + 3
    # requesters see it on their own ticket
    d = tr.get_ticket(ids[0], u1)
    assert d["incident"]["title"] == "VPN outage in Bengaluru" and any("Linked to major incident" in e["text"] for e in d["timeline"])
    n0 = repo.count("user_notifications")
    out = inc_router.post_update(inc["incident_id"], IncidentText(body="Vendor is rebuilding the gateway. Next update in 30 minutes."), eng)
    assert out["people_told"] == 2 and repo.count("user_notifications") == n0 + 2     # two people, three tickets
    assert tr.get_ticket(ids[2], u2)["incident"]["last_update"].startswith("Vendor")
    repo.update("tickets", ids[0], {"status": "In Progress"})       # one is being worked on, the others were already answered
    res = inc_router.resolve(inc["incident_id"], IncidentText(body="Gateway replaced and tested."), eng)
    assert res["status"] == "resolved" and res["tickets_resolved"] == 1 and repo.get("tickets", ids[0])["status"] == "Resolved"
    assert all(repo.get("tickets", i)["status"] in {"Resolved", "AI Resolved"} for i in ids)
    with pytest.raises(HTTPException) as e:
        inc_router.post_update(inc["incident_id"], IncidentText(body="more news"), eng)
    assert e.value.status_code == 409


def test_incident_rules(repo, make_user):
    eng, (u1, u2), ids = _three(repo, make_user)
    a = inc_router.create(IncidentCreate(title="Wi-Fi down on floor 2", ticket_ids=[ids[0]]), eng)
    b = inc_router.create(IncidentCreate(title="Second incident here", ticket_ids=[]), eng)
    with pytest.raises(HTTPException) as e:
        inc_router.add_ticket(b["incident_id"], IncidentTicket(ticket_id=ids[0]), eng)      # already in another incident
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:
        inc_router.add_ticket(b["incident_id"], IncidentTicket(ticket_id="TKT-NOPE"), eng)
    assert e.value.status_code == 404
    assert inc_router.remove_ticket(a["incident_id"], ids[0], eng)["tickets"] == []
    assert repo.get("tickets", ids[0]).get("incident_id") is None
    # a short incident title still finds the open tickets about it, and never offers one that is already linked
    inc3 = inc_router.create(IncidentCreate(title="VPN outage in Bengaluru", description="Gateway dropping connections", ticket_ids=[ids[1]]), eng)
    sug = {x["ticket_id"] for x in inc_router.suggestions(inc3["incident_id"], eng)["items"]}
    assert ids[2] in sug and ids[1] not in sug


def test_demo_tickets_in_an_incident_are_never_notified(repo, make_user):
    eng, (u1, _), ids = _three(repo, make_user)
    repo.update("tickets", ids[0], {"source": "demo"})
    before = len([n for n in repo.list("user_notifications") if n["ticket_id"] == ids[0]])
    inc_router.create(IncidentCreate(title="VPN outage demo check", ticket_ids=[ids[0]]), eng)
    assert len([n for n in repo.list("user_notifications") if n["ticket_id"] == ids[0]]) == before


# ---------------------------------------------------------------- audit log
def test_audit_log_is_admin_only_and_records_key_actions(repo, make_user):
    admin, eng, emp = make_user("admin"), make_user("support_engineer"), make_user("employee")
    from app.auth import admin_only
    for who in (eng, emp):
        with pytest.raises(HTTPException) as e:
            admin_only(who)
        assert e.value.status_code == 403
    tid = make(emp, **VPN)["ticket"]["ticket_id"]
    tr.update_status(tid, StatusUpdate(status="In Progress"), eng)
    out = audit_router.list_audit(None, None, None, 100, 0, admin)
    actions = {r["action"] for r in out["items"]}
    assert {"signup", "ticket.status_changed"} <= actions and "ticket.status_changed" in out["actions"]
    only = audit_router.list_audit("ticket.status_changed", None, None, 100, 0, admin)
    assert only["total"] >= 1 and all(r["action"] == "ticket.status_changed" for r in only["items"])


def test_audit_csv_neutralises_spreadsheet_formulas(repo, make_user):
    admin = make_user("admin")
    audit.record(repo, None, "login_failed", actor_name="=HYPERLINK(\"http://evil\")")
    body = audit.to_csv(audit.search(repo)["items"])
    assert "'=HYPERLINK" in body and ",=HYPERLINK" not in body


def test_failed_login_is_audited_without_the_password(repo):
    from app.routers import auth as ar2
    from app.schemas import LoginRequest
    with pytest.raises(HTTPException):
        ar2.login(LoginRequest(email="ghost@gmail.com", password="SuperSecret!1"))
    rows = [r for r in repo.list("audit_log") if r["action"] == "login_failed"]
    assert rows and "SuperSecret" not in str(rows)
