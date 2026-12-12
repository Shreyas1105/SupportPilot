"""Local stand-ins that speak the real protocols, so the production client code (HTTP, SMTP, IMAP) runs for real in tests.
They are test equipment only. The app itself has no mock mode."""
from __future__ import annotations

import base64
import imaplib
import json
import socketserver
import threading
from email import message_from_bytes, policy
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

JIRA_USER, JIRA_TOKEN = "jira-bot@example.com", "tok-123"
WORKFLOW = {"To Do": ["In Progress", "Done"], "In Progress": ["Done", "To Do"], "Done": ["To Do", "In Progress"]}


# ---------------- Jira Cloud REST v3 ----------------
class FakeJira:
    def __init__(self, project="SUP"):
        self.project, self.issues, self.comments, self.calls = project, {}, [], []
        self.fail_create = None          # e.g. 500 -> next create fails
        self.reject_priority = False     # projects where the Priority field is not on the create screen
        self.custom_workflow = None
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj=None):
                data = json.dumps(obj if obj is not None else {}).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _auth_ok(self):
                h = self.headers.get("Authorization", "")
                return h == "Basic " + base64.b64encode(f"{JIRA_USER}:{JIRA_TOKEN}".encode()).decode()

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")

            def do_GET(self):
                fake.calls.append(("GET", self.path))
                if not self._auth_ok():
                    return self._send(401, {"errorMessages": ["Unauthorized"]})
                p = self.path.split("?")[0]
                if p == "/rest/api/3/myself":
                    return self._send(200, {"displayName": "Jira Bot"})
                if p == f"/rest/api/3/project/{fake.project}":
                    return self._send(200, {"key": fake.project})
                parts = p.strip("/").split("/")
                if len(parts) >= 5 and parts[3] == "issue" and parts[4] in fake.issues:
                    issue = fake.issues[parts[4]]
                    if len(parts) == 5:
                        return self._send(200, {"key": parts[4], "fields": {"status": {"name": issue["status"]}}})
                    if parts[5] == "transitions":
                        flow = fake.custom_workflow or WORKFLOW
                        return self._send(200, {"transitions": [{"id": str(i), "name": f"Move to {n}", "to": {"name": n}}
                                                                for i, n in enumerate(flow.get(issue["status"], []))]})
                self._send(404, {"errorMessages": ["Issue does not exist"]})

            def do_POST(self):
                fake.calls.append(("POST", self.path))
                if not self._auth_ok():
                    return self._send(401, {"errorMessages": ["Unauthorized"]})
                body, p = self._body(), self.path
                if p == "/rest/api/3/issue":
                    if fake.fail_create:
                        return self._send(fake.fail_create, {"errorMessages": ["Boom"]})
                    f = body["fields"]
                    if f["project"]["key"] != fake.project:
                        return self._send(400, {"errors": {"project": "valid project is required"}})
                    if fake.reject_priority and "priority" in f:
                        return self._send(400, {"errors": {"priority": "Field 'priority' cannot be set."}})
                    key = f"{fake.project}-{len(fake.issues) + 1}"
                    fake.issues[key] = {"fields": f, "status": "To Do"}
                    return self._send(201, {"id": str(len(fake.issues)), "key": key})
                parts = p.strip("/").split("/")
                if len(parts) == 6 and parts[4] in fake.issues:
                    issue = fake.issues[parts[4]]
                    if parts[5] == "comment":
                        fake.comments.append((parts[4], body["body"]))
                        return self._send(201, {})
                    if parts[5] == "transitions":
                        flow = fake.custom_workflow or WORKFLOW
                        targets = flow.get(issue["status"], [])
                        idx = int(body["transition"]["id"])
                        issue["status"] = targets[idx]
                        return self._send(204)
                self._send(404, {"errorMessages": ["not found"]})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.issues.clear(); self.comments.clear(); self.calls.clear()
        self.fail_create, self.reject_priority, self.custom_workflow = None, False, None


# ---------------- SMTP ----------------
class FakeSMTP:
    def __init__(self):
        self.messages, self.refuse = [], False
        fake = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                w = lambda s: (self.wfile.write((s + "\r\n").encode()), self.wfile.flush())  # noqa: E731
                w("220 fake ESMTP")
                rcpt = []
                while True:
                    line = self.rfile.readline().decode(errors="replace").strip()
                    cmd = line.upper()
                    if not line or cmd.startswith("QUIT"):
                        w("221 bye")
                        return
                    if cmd.startswith(("EHLO", "HELO")):
                        w("250 fake")
                    elif cmd.startswith("MAIL FROM"):
                        rcpt = []
                        w("250 ok")
                    elif cmd.startswith("RCPT TO"):
                        if fake.refuse:
                            w("550 mailbox unavailable")
                        else:
                            rcpt.append(line.split(":", 1)[1].strip(" <>"))
                            w("250 ok")
                    elif cmd == "DATA":
                        w("354 go")
                        chunks = []
                        while True:
                            l = self.rfile.readline()
                            if l in (b".\r\n", b""):
                                break
                            chunks.append(l[1:] if l.startswith(b"..") else l)
                        fake.messages.append(message_from_bytes(b"".join(chunks), policy=policy.default))
                        w("250 queued")
                    elif cmd == "RSET" or cmd == "NOOP":
                        w("250 ok")
                    else:
                        w("502 not implemented")

        class S(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.server = S(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.messages.clear(); self.refuse = False


# ---------------- IMAP ----------------
class FakeMailbox:
    def __init__(self):
        self.messages, self.login_ok, self.reachable = [], True, True

    def reset(self):
        self.messages.clear(); self.login_ok = self.reachable = True

    def add(self, *, sender="Priya Nair <priya.nair@acme.com>", subject="Laptop will not power on", body="My laptop does not turn on even with the charger.",
            message_id=None, auth="mx.example.com; spf=pass smtp.mailfrom=acme.com; dkim=pass header.d=acme.com", headers=None, html=False):
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = sender, "support@helpdesk.example.com", subject
        m["Message-ID"] = message_id or f"<{len(self.messages) + 1}@acme.com>"
        if auth:
            m["Authentication-Results"] = auth
        for k, v in (headers or {}).items():
            m[k] = v
        if html:
            m.set_content(body, subtype="html")   # HTML-only mail, as many corporate clients send
        else:
            m.set_content(body)
        self.messages.append({"raw": m.as_bytes(), "seen": False})


class FakeIMAP:
    mailbox: FakeMailbox = None

    def __init__(self, host, port=993):
        if not self.mailbox.reachable:
            raise OSError("unreachable")

    def login(self, user, password):
        if not self.mailbox.login_ok:
            raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")

    def select(self, folder):
        return "OK", [b"1"]

    def search(self, charset, criterion):
        ids = [str(i + 1).encode() for i, m in enumerate(self.mailbox.messages) if not m["seen"]]
        return "OK", [b" ".join(ids)]

    def fetch(self, num, what):
        return "OK", [(b"1 (BODY[] {n})", self.mailbox.messages[int(num) - 1]["raw"]), b")"]

    def store(self, num, op, flag):
        self.mailbox.messages[int(num) - 1]["seen"] = True
        return "OK", []

    def logout(self):
        return "BYE", []
