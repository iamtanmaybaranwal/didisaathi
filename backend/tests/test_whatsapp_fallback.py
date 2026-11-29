"""An expired WhatsApp token must not slow the agent down: the first 401 pauses WhatsApp and every
message goes to the simulator at once, without more calls to Meta."""
import httpx

from app.agent.runtime import use
from app.agent.tools import messaging
from app.channels import whatsapp
from app.config import settings
from app.db import session as dbs
from tests.helpers import fresh, member


class _Resp:
    status_code = 401
    text = '{"error":{"message":"Error validating access token","code":190}}'

    def json(self):
        return {}


def test_expired_token_pauses_whatsapp_and_falls_back(monkeypatch):
    fresh()
    calls = []

    def fake_post(*a, **k):
        calls.append(a[0] if a else k.get("url"))
        return _Resp()

    monkeypatch.setattr(settings, "whatsapp_token", "expired")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "123")
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(whatsapp, "_auth_failed_until", 0.0)
    with dbs.session_scope() as s, use(s):
        kiran = member(s, "Kiran Devi")
        kiran.channel, kiran.phone = "whatsapp", "919999900001"
        m1 = messaging.send(s, kiran, "पहला संदेश", voice=False)
        assert m1.channel == "simulator" and m1.status == "fallback"
        n = len(calls)
        assert n == 1, "no retries on an auth error"
        m2 = messaging.send(s, kiran, "दूसरा संदेश", voice=False)
        assert m2.channel == "simulator"
        assert any("token expired" in l for l in m2.labels)
        assert len(calls) == n, "WhatsApp is paused: no more calls to Meta"
    monkeypatch.setattr(whatsapp, "_auth_failed_until", 0.0)
