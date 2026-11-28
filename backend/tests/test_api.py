"""API-level checks: privacy rules, buyer payloads, webhook dedupe, pay page, simulator round trip."""
import json

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.agent import events
from app.db import session as dbs
from app.db.models import Message, Order
from app.main import app
from tests.helpers import buyer, fresh, member
from tests.test_agent_flows import start_order_to_production

client = TestClient(app)  # no lifespan: we drain the event queue ourselves


def test_member_cannot_fetch_another_members_statement():
    fresh()
    with dbs.session_scope() as s:
        reena, meena = member(s, "Reena").id, member(s, "Meena").id
    r = client.get(f"/api/members/{meena}/statement", headers={"X-Actor": f"member:{reena}"})
    assert r.status_code == 403
    r = client.get(f"/api/members/{reena}/statement", headers={"X-Actor": f"member:{reena}"})
    assert r.status_code == 200 and r.json()["member_id"] == reena and "रीना" in r.json()["text"]
    with dbs.session_scope() as s:
        bid = buyer(s).id
    assert client.get(f"/api/members/{reena}/statement", headers={"X-Actor": f"buyer:{bid}"}).status_code == 403
    assert client.get(f"/api/members/{reena}/statement?format=pdf").headers["content-type"] == "application/pdf"


def test_buyer_payloads_never_contain_member_names_or_phones():
    fresh()
    order_id, _, _ = start_order_to_production()
    with dbs.session_scope() as s:
        bid = buyer(s).id
        from app.db.models import Member

        secrets = []
        for m in s.execute(select(Member)).scalars():
            secrets += [m.name, m.phone]
    body = json.dumps(client.get(f"/api/buyer/orders?buyer_id={bid}").json(), ensure_ascii=False)
    assert order_id in body
    for sec in secrets:
        assert sec and sec not in body, sec


def test_duplicate_whatsapp_delivery_is_ignored():
    fresh()
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "919999900001", "id": "wamid.TEST1", "type": "text", "text": {"body": "नमस्ते"}}]}}]}]}
    r1 = client.post("/webhooks/whatsapp", json=payload)
    r2 = client.post("/webhooks/whatsapp", json=payload)
    assert r1.json()["accepted"] == 1 and r2.json()["accepted"] == 0
    events.drain()
    with dbs.session_scope() as s:
        n = s.execute(select(func.count()).select_from(Message).where(Message.external_id == "wa:wamid.TEST1")).scalar()
        assert n == 1


def test_webhook_verify_token():
    assert client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "wrong",
                                                    "hub.challenge": "x"}).status_code == 403
    r = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "didisaathi",
                                                 "hub.challenge": "abc123"})
    assert r.status_code == 200 and r.text == "abc123"


def test_simulator_voice_text_round_trip_and_core_endpoints():
    fresh()
    with dbs.session_scope() as s:
        bid = buyer(s).id
    r = client.post("/api/sim/inbound", data={"party": f"buyer:{bid}", "text": "300 थैले चाहिए 12 दिन में"})
    assert r.status_code == 200
    events.drain()
    orders = client.get("/api/orders").json()
    assert orders and orders[0]["qty"] == 300 and orders[0]["stage"] == "quoting"
    detail = client.get(f"/api/orders/{orders[0]['id']}").json()
    assert detail["costing"]["price_paise"] == 7400
    appr = client.get("/api/approvals").json()
    assert appr and appr[0]["type"] == "quote"
    assert client.post(f"/api/approvals/{appr[0]['id']}/vote", json={"decision": "yes"}).status_code == 200
    phones = client.get("/api/sim/phones").json()
    assert len([p for p in phones if p["type"] == "member"]) == 12
    msgs = client.get("/api/sim/messages", params={"party": f"buyer:{bid}"}).json()
    assert any("₹74" in m["text"] for m in msgs if m["direction"] == "out")
    assert client.post("/api/audit/verify").json()["ok"] is True
    assert client.get(f"/api/orders/{orders[0]['id']}/trace").json()
    assert "route" in client.get("/api/graph").json()["mermaid"]
    assert client.get("/api/health").json()["ok"]


def test_order_form_and_ui_validation():
    fresh()
    prod = client.get("/api/products").json()[0]
    r = client.post("/api/orders", json={"product_id": prod["id"], "qty": 100, "deadline": "2000-01-01"})
    assert r.status_code == 400
    from app import clock

    dl = (clock.today().toordinal() + 9)
    from datetime import date

    r = client.post("/api/orders", json={"product_id": prod["id"], "qty": 100, "deadline": date.fromordinal(dl).isoformat()})
    assert r.status_code == 200
    oid = r.json()["id"]
    r = client.post(f"/api/orders/{oid}/events", json={"action": "edit_split", "payload": {"lines": []}})
    assert r.status_code == 400  # not allowed before a split exists
    r = client.post(f"/api/orders/{oid}/events", json={"action": "drop_tables"})
    assert r.status_code == 400


def test_member_leave_blanks_personal_fields_but_keeps_ledger():
    fresh()
    with dbs.session_scope() as s:
        mid = member(s, "Shobha").id
    before = client.get(f"/api/members/{mid}/statement").json()["total_earned_paise"]
    r = client.post(f"/api/members/{mid}/leave")
    assert r.status_code == 200 and r.json()["phone"] is None and r.json()["name"] == "पूर्व सदस्य"
    assert client.get(f"/api/members/{mid}/statement").json()["total_earned_paise"] == before > 0


def test_pay_page_and_mock_pay():
    fresh()
    with dbs.session_scope() as s:
        from app.db.models import Payment

        p = s.execute(select(Payment)).scalars().first()
        pid = p.id
    r = client.get(f"/pay/{pid}")
    assert r.status_code == 200 and "TEST MODE" in r.text
