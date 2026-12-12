import base64

import pytest
from fastapi import HTTPException

from app import attachments, similar
from app.routers import tickets as tr
from app.schemas import AttachmentUpload, SimilarRequest
from tests.test_tracking import PHISH, make

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731


def _t(emp):
    return make(emp, **PHISH)["ticket"]["ticket_id"]


def test_employee_attaches_screenshot_and_staff_can_open_it(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = _t(emp)
    out = tr.upload_attachment(tid, AttachmentUpload(filename="C:\\Users\\me\\error screen.PNG", data_b64=b64(PNG)), emp)
    a = out["attachment"]
    assert a["content_type"] == "image/png" and a["filename"] == "error screen.png" and a["size"] == len(PNG)
    got = tr.download_attachment(tid, a["attachment_id"], eng)
    assert base64.b64decode(got["data_b64"]) == PNG
    assert tr.get_ticket(tid, emp)["attachments"][0]["filename"] == "error screen.png"
    assert any(e["text"].startswith("Attached") for e in tr.get_ticket(tid, emp)["timeline"])
    assert "attachment_added" in {x["action"] for x in repo.list("audit_log")}


def test_another_employee_cannot_see_or_fetch(repo, make_user):
    emp, other = make_user("employee"), make_user("employee")
    tid = _t(emp)
    a = tr.upload_attachment(tid, AttachmentUpload(filename="a.png", data_b64=b64(PNG)), emp)["attachment"]
    for call in (lambda: tr.download_attachment(tid, a["attachment_id"], other), lambda: tr.upload_attachment(tid, AttachmentUpload(filename="b.png", data_b64=b64(PNG)), other)):
        with pytest.raises(HTTPException) as e:
            call()
        assert e.value.status_code == 404


@pytest.mark.parametrize("name,data", [("x.svg", b"<svg onload=alert(1)>"), ("x.html", b"<html><script>1</script>"), ("x.exe", b"MZ\x90\x00"), ("fake.png", b"<html>not a png</html>"), ("x.txt", b"\xff\xfe\x00bad")])
def test_dangerous_or_fake_files_are_refused(repo, make_user, name, data):
    emp = make_user("employee")
    with pytest.raises(HTTPException) as e:
        tr.upload_attachment(_t(emp), AttachmentUpload(filename=name, data_b64=b64(data)), emp)
    assert e.value.status_code == 422


def test_png_named_as_exe_is_accepted_by_content_but_renamed(repo, make_user):
    emp = make_user("employee")
    a = tr.upload_attachment(_t(emp), AttachmentUpload(filename="evil.exe", data_b64=b64(PNG)), emp)["attachment"]
    assert a["filename"].endswith(".png") and a["content_type"] == "image/png"


def test_size_and_count_limits(repo, make_user, monkeypatch):
    emp = make_user("employee")
    tid = _t(emp)
    monkeypatch.setattr(attachments.settings, "max_attachment_mb", 0.0001)
    with pytest.raises(HTTPException) as e:
        tr.upload_attachment(tid, AttachmentUpload(filename="big.png", data_b64=b64(PNG + b"0" * 500)), emp)
    assert e.value.status_code == 413
    monkeypatch.setattr(attachments.settings, "max_attachment_mb", 2)
    monkeypatch.setattr(attachments.settings, "max_attachments_per_ticket", 1)
    tr.upload_attachment(tid, AttachmentUpload(filename="a.png", data_b64=b64(PNG)), emp)
    with pytest.raises(HTTPException) as e:
        tr.upload_attachment(tid, AttachmentUpload(filename="b.png", data_b64=b64(PNG)), emp)
    assert e.value.status_code == 409


def test_remove_erases_content_and_only_owner_or_staff_can(repo, make_user):
    emp, other, eng = make_user("employee"), make_user("employee"), make_user("support_engineer")
    tid = _t(emp)
    a = tr.upload_attachment(tid, AttachmentUpload(filename="a.png", data_b64=b64(PNG)), emp)["attachment"]
    with pytest.raises(HTTPException):
        tr.delete_attachment(tid, a["attachment_id"], other)
    assert tr.delete_attachment(tid, a["attachment_id"], emp)["attachments"] == []
    assert repo.get("attachment_blobs", a["attachment_id"])["data_b64"] == ""
    with pytest.raises(HTTPException):
        tr.download_attachment(tid, a["attachment_id"], eng)


def test_staff_are_told_when_employee_attaches(repo, make_user):
    emp, eng = make_user("employee"), make_user("support_engineer")
    tid = _t(emp)
    repo.update("tickets", tid, {"assigned_to": eng["user_id"], "assigned_name": eng["name"]})
    tr.upload_attachment(tid, AttachmentUpload(filename="a.png", data_b64=b64(PNG)), emp)
    assert any(n["kind"] == "attachment" for n in repo.list("user_notifications", {"user_id": eng["user_id"]}))


# ---------------------------------------------------------------- duplicate warning
def test_similar_shows_own_ticket_and_only_counts_others(repo, make_user):
    a, b = make_user("employee"), make_user("employee")
    mine = make(a, subject="VPN keeps disconnecting every ten minutes", description="Cisco VPN client drops the connection every 10 minutes since this morning")["ticket"]["ticket_id"]
    make(b, subject="VPN disconnects every ten minutes", description="The VPN connection drops every 10 minutes, started today")
    make(b, subject="Printer on floor 3 is jammed", description="The office printer shows a paper jam error")
    res = tr.similar_tickets(SimilarRequest(subject="VPN keeps disconnecting", description="my VPN drops the connection every ten minutes"), a)
    assert [x["ticket_id"] for x in res["own"]] == [mine] and res["others"] == 1 and res["matches"] == []
    assert "subject" not in str(res["others"])
    unrelated = tr.similar_tickets(SimilarRequest(subject="Need a new monitor", description="please order a second monitor for my desk"), a)
    assert unrelated["own"] == [] and unrelated["others"] == 0


def test_similar_ignores_closed_demo_and_short_text(repo, make_user):
    a, eng = make_user("employee"), make_user("support_engineer")
    t1 = make(a, subject="Email not syncing on phone", description="Outlook on my phone stopped syncing email since Monday")["ticket"]["ticket_id"]
    repo.update("tickets", t1, {"status": "Closed"})
    t2 = make(a, subject="Email not syncing on phone", description="Outlook on my phone stopped syncing email since Monday")["ticket"]["ticket_id"]
    repo.update("tickets", t2, {"source": "demo"})
    q = SimilarRequest(subject="Email not syncing on phone", description="Outlook on my phone stopped syncing email")
    assert tr.similar_tickets(q, a) == {"own": [], "others": 0, "matches": []}
    assert tr.similar_tickets(SimilarRequest(subject="hi", description=""), a)["own"] == []


def test_staff_see_matching_tickets(repo, make_user):
    a, eng = make_user("employee"), make_user("support_engineer")
    make(a, subject="Cannot open shared drive", description="The shared drive Z: says access denied every time I open it")
    res = tr.similar_tickets(SimilarRequest(subject="Shared drive Z not opening", description="shared drive Z: access denied error"), eng)
    assert len(res["matches"]) == 1
