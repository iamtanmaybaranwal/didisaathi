"""Clearing all chats and orders needs the admin password, checked on the server."""
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


def test_reset_is_disabled_without_a_configured_password(monkeypatch):
    monkeypatch.setattr(settings, "admin_password", "")
    assert client.post("/api/admin/reset", headers={"X-Admin-Password": "anything"}).status_code == 403


def test_reset_needs_the_right_password(monkeypatch):
    monkeypatch.setattr(settings, "admin_password", "s3cret-test")
    assert client.post("/api/admin/reset").status_code == 401
    assert client.post("/api/admin/reset", headers={"X-Admin-Password": "wrong"}).status_code == 401
    assert client.post("/api/admin/seed", headers={"X-Admin-Password": "wrong"}).status_code == 401
    r = client.post("/api/admin/reset", headers={"X-Admin-Password": "s3cret-test"})
    assert r.status_code == 200 and r.json()["seeded"] is True
    # time-warp stays open for the demo
    assert client.post("/api/admin/time-warp?hours=0.01").status_code == 200
