import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.db.repo import SQLiteRepository
from app.main import app
from app.routers.assistant import interpret


def test_assistant_ticket_lifecycle_and_access(repo, make_user):
    owner, stranger, engineer = (make_user(role) for role in ("employee", "employee", "support_engineer"))
    with TestClient(app) as client:
        def headers(user):
            login = client.post("/api/v1/auth/login", json={"email": user["email"], "password": "Passw0rd!x"})
            return {"Authorization": "Bearer " + login.json()["token"]}

        mine, other, staff = map(headers, (owner, stranger, engineer))

        def chat(message, h=mine, focus=None):
            return client.post("/api/v1/assistant", headers=h, json={"message": message, "focus": focus})

        assert client.post("/api/v1/assistant", json={"message": "show my tickets"}).status_code == 401
        assert chat("show my tickets").json()["tickets"] == []
        assert chat("Create a ticket").json()["next_input"] == "issue"
        draft = client.post("/api/v1/assistant", headers=mine, json={
            "message": "My VPN disconnects every morning", "next_input": "issue"}).json()["action"]
        assert draft.pop("kind") == "create"
        assert repo.count("tickets") == 0
        result = client.post("/api/v1/tickets", headers=mine, json=draft)
        tid = result.json()["ticket"]["ticket_id"]
        assert chat("List my tickets").json()["tickets"][0]["ticket_id"] == tid
        assert chat("List all tickets", other).json()["tickets"] == []
        assert chat("Check " + tid, other).status_code == 404
        assert chat("Reply: Still failing", other, tid).status_code == 404
        assert chat("Set it to Resolved", mine, tid).status_code == 403
        assert chat("Check " + tid).json()["focus"] == tid
        reply = chat("Reply: Still failing", mine, tid).json()["action"]
        assert repo.count("ticket_comments") == 0
        assert client.post(f"/api/v1/tickets/{tid}/comments", headers=mine, json={"body": reply["body"]}).status_code == 201
        action = chat(f"Mark {tid} as Resolved", staff).json()["action"]
        assert action["status"] == "Resolved"
        assert client.patch(f"/api/v1/tickets/{tid}/status", headers=staff, json={"status": action["status"]}).status_code == 200
        assert chat("Check its status", mine, tid).json()["tickets"][0]["status"] == "Resolved"
        assert chat("VPN keeps disconnecting").json()["source"]


def test_cloud_intents_are_validated_and_fall_back():
    provider = SimpleNamespace(provider="groq", generate=lambda *_: json.dumps({"action": "list", "scope": "assigned"}))
    assert interpret("What's on my work queue?", None, provider).scope == "assigned"
    provider.generate = lambda *_: (_ for _ in ()).throw(AssertionError("unexpected cloud request"))
    assert interpret("Show my tickets", None, provider).scope == "mine"
    assert interpret("Create a ticket", None, provider).action == "create"
    provider.generate = lambda *_: '{"action":"delete"}'
    assert interpret("Outlook is stuck", None, provider).action == "search"


def test_cleanup_and_restart_keep_real_records(tmp_path):
    path = str(tmp_path / "legacy.sqlite")
    old = SQLiteRepository(path)
    for uid, email in (("seed", "asha.rao@acme.com"), ("real", "real@example.com")):
        old.insert("users", {"user_id": uid, "email": email, "role": "employee"})
    for tid, uid, source in (("demo", "seed", "demo"), ("actual", "real", "portal"), ("sample", "real", "demo")):
        old.insert("tickets", {"ticket_id": tid, "user_id": uid, "source": source, "subject": "Same subject", "description": "Same text"})
        old.insert("ticket_comments", {"comment_id": tid, "ticket_id": tid, "body": "reply"})
        old.insert("ticket_attachments", {"attachment_id": tid, "ticket_id": tid})
        old.insert("attachment_blobs", {"attachment_id": tid, "data_b64": "dGVzdA=="})
    old._conn.close()
    for _ in range(2):
        db = SQLiteRepository(path)
        for table in ("tickets", "ticket_comments", "attachment_blobs", "ticket_attachments"):
            assert db.count(table) == 1 and db.get(table, "actual")
        assert db.get("users", "real") and not db.get("users", "seed")
        db._conn.close()
