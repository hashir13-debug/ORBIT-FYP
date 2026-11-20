"""HTTP API: authentication, roles enforced on the server, validation."""
import pytest
from fastapi.testclient import TestClient

from orbit.main import app
from orbit.models import User
from orbit.security import hash_password

H = {"X-ORBIT": "1"}


@pytest.fixture()
def client(db):
    from orbit import security
    security._fail.clear()
    for name, role in (("boss", "admin"), ("pm", "manager"), ("dir", "viewer")):
        db.add(User(username=name, full_name=name, role=role, password_hash=hash_password("Passw0rd!")))
    db.commit()
    with TestClient(app) as c:
        yield c


def login(c, u):
    r = c.post("/api/auth/login", json={"username": u, "password": "Passw0rd!"})
    assert r.status_code == 200, r.text
    return c


def test_requires_login(client):
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/session").json() == {"user": None}


def test_wrong_password_and_throttle(client):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "pm", "password": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "pm", "password": "Passw0rd!"}).status_code == 429


def test_csrf_header_required(client):
    login(client, "pm")
    assert client.post("/api/alerts/read-all").status_code == 403
    assert client.post("/api/alerts/read-all", headers=H).status_code == 200


@pytest.mark.parametrize("user,method,path,body,code", [
    ("dir", "post", "/api/tasks", {"title": "x"}, 403),
    ("dir", "post", "/api/emails/simulate", {"subject": "x", "body": "y"}, 403),
    ("pm", "post", "/api/tasks", {"title": "x"}, 200),
    ("pm", "put", "/api/settings", {"org_name": "x"}, 403),
    ("pm", "get", "/api/users", None, 403),
    ("pm", "get", "/api/audit", None, 403),
    ("boss", "put", "/api/settings", {"org_name": "x"}, 200),
])
def test_roles(client, user, method, path, body, code):
    login(client, user)
    r = getattr(client, method)(path, json=body, headers=H) if body is not None else getattr(client, method)(path, headers=H)
    assert r.status_code == code, r.text


def test_last_admin_cannot_be_demoted(client):
    login(client, "boss")
    me = client.get("/api/me").json()
    r = client.patch(f"/api/users/{me['id']}", json={"role": "viewer"}, headers=H)
    assert r.status_code == 409


def test_role_change_takes_effect_immediately(client, db):
    c2 = TestClient(app)
    login(c2, "pm")
    login(client, "boss")
    pm = db.query(User).filter_by(username="pm").one()
    client.patch(f"/api/users/{pm.id}", json={"role": "viewer"}, headers=H)
    assert c2.get("/api/dashboard").status_code == 401  # old session ended


def test_new_user_must_change_password(client):
    login(client, "boss")
    r = client.post("/api/users", json={"username": "new.user", "password": "Start1234", "role": "manager"}, headers=H)
    assert r.status_code == 200
    c2 = TestClient(app)
    assert c2.post("/api/auth/login", json={"username": "new.user", "password": "Start1234"}).status_code == 200
    assert c2.get("/api/dashboard").status_code == 428
    bad = c2.post("/api/auth/change-password", json={"current_password": "Start1234", "new_password": "short"}, headers=H)
    assert bad.status_code == 400
    ok = c2.post("/api/auth/change-password", json={"current_password": "Start1234", "new_password": "MyNewPass99"}, headers=H)
    assert ok.status_code == 200 and c2.get("/api/dashboard").status_code == 200


def test_validation_messages(client):
    login(client, "pm")
    assert client.post("/api/meetings", json={"title": "x"}, headers=H).status_code == 400
    r = client.post("/api/meetings", json={"title": "x", "start_at": "2026-12-01T10:00", "end_at": "2026-12-01T09:00"}, headers=H)
    assert r.status_code == 400 and "before" in r.json()["detail"]
    assert client.post("/api/inputs", json={"title": "x", "departments": ["Nope"]}, headers=H).status_code == 400
    assert client.patch("/api/tasks/999", json={"status": "done"}, headers=H).status_code == 404


def test_simulated_email_end_to_end(client):
    login(client, "pm")
    r = client.post("/api/emails/simulate", headers=H, json={
        "subject": "Review meeting", "sender_email": "director.pmo@agency.example",
        "body": "A review meeting will be held on 30 Nov 2026 at 10:00 AM in Committee Room 2.\n\nAgenda:\n1. Budget\n2. Risks"})
    assert r.status_code == 200
    links = r.json()["links"]
    assert links and links[0]["type"] == "meeting"
    m = client.get(f"/api/meetings/{links[0]['id']}").json()
    assert m["agenda"] == ["Budget", "Risks"] and m["venue"] == "Committee Room 2"
    ics = client.get(f"/api/meetings/{m['id']}/ics")
    assert ics.status_code == 200 and "BEGIN:VEVENT" in ics.text


def test_excel_export(client):
    login(client, "dir")
    r = client.get("/api/export/excel")
    assert r.status_code == 200 and r.content[:2] == b"PK"


def test_secrets_never_returned(client):
    login(client, "boss")
    client.put("/api/settings", json={"claude_api_key": "sk-secret", "imap": {"password": "p@ss"}}, headers=H)
    s = client.get("/api/settings").json()
    assert s["claude_api_key"] == "" and s["claude_api_key_set"] is True
    assert s["imap"]["password"] == "" and s["imap"]["password_set"] is True
    client.put("/api/settings", json={"claude_api_key": "", "imap": {"host": "mail.x"}}, headers=H)  # blank keeps
    s = client.get("/api/settings").json()
    assert s["claude_api_key_set"] is True and s["imap"]["password_set"] is True
