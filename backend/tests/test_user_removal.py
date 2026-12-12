from fastapi.testclient import TestClient

from app.auth import create_token
from app.main import app
from app import accounts


def headers(user):
    return {"Authorization": "Bearer " + create_token(user)}


def test_removal(repo, make_user):
    admin = make_user("admin")
    engineer = make_user("support_engineer")
    employee = make_user()
    uid = employee["user_id"]
    url = f"/api/v1/admin/users/{uid}/remove"
    email = {"email": employee["email"], "permanent": True}
    session = headers(employee)
    token = accounts.issue(repo, uid, "reset")
    repo.insert("tickets", {"ticket_id": "T1", "subject": "VPN issue", "description": "Unable to connect", "status": "Open", "user_id": uid})
    with TestClient(app) as client:
        for actor in (employee, engineer):
            assert client.post(url, headers=headers(actor), json=email).status_code == 403
        client.headers.update(headers(admin))
        assert client.post(url, json={"email": employee["email"]}).status_code == 409
        assert client.post(url.replace(uid, admin["user_id"]), json={**email, "email": admin["email"]}).status_code == 409
        assert client.post(url, json={**email, "email": "wrong@example.com"}).status_code == 409
        assert client.post(url, json=email).status_code == 200
        assert client.post(url, json=email).status_code == 404
        assert client.get("/api/v1/auth/me", headers=session).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": employee["email"], "password": "Passw0rd!x"}).status_code == 401
        assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": "Passw0rd!y"}).status_code == 400
        assert uid not in {u["user_id"] for u in client.get("/api/v1/admin/users").json()["items"]}
        assert repo.get("tickets", "T1")["user_id"] is None
        assert not repo.lookup("users", "user_id", "user_id", [uid])
        assert repo.count("auth_tokens", {"user_id": uid}) == 0
        replacement = make_user(email=employee["email"])
        assert replacement["user_id"] != uid
        assert client.get("/api/v1/tickets/T1", headers=headers(replacement)).status_code in (403, 404)
        assert repo.count("audit_log", {"action": "user_deleted", "target_id": uid}) == 1


def test_reassign_before_removing(repo, make_user):
    admin = make_user("admin")
    engineer = make_user("support_engineer")
    uid = engineer["user_id"]
    repo.insert("tickets", {"ticket_id": "T2", "subject": "VPN issue", "description": "Unable to connect", "status": "In Progress", "assigned_to": uid})
    assert repo.remove_user(admin["user_id"], uid, engineer["email"]) == "assigned_tickets"
    assert repo.get("users", uid)
    repo.update("tickets", "T2", {"assigned_to": None})
    assert repo.remove_user(admin["user_id"], uid, engineer["email"]) == "deleted"
    assert repo.get("users", uid) is None
