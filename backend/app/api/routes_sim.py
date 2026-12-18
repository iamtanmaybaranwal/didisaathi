"""Phone Simulator, buyer page, JanAI Café operator mode and the TEST MODE payment page."""
from __future__ import annotations

import html
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, clock
from ..agent import events
from ..agent.tools import asks, common
from ..agent.tools.messaging import message_dict
from ..channels import ivr_mock
from ..config import settings
from ..db.models import Buyer, Group, Member, Message, Operator, Order, Payment, Product
from ..db.session import get_db, session_scope
from ..domain.money import fmt_inr
from ..voice.audio import ext_for
from .deps import Actor, actor, run_event
from .serialize import buyer_order, member_dict

router = APIRouter(prefix="/api")
public = APIRouter()

MAX_UPLOAD = 12_000_000


def _party(s: Session, key: str):
    try:
        ptype, pid = key.split(":", 1)
    except ValueError:
        raise HTTPException(400, "party must look like member:<id> or buyer:<id>")
    obj = s.get(Member, pid) if ptype == "member" else s.get(Buyer, pid) if ptype == "buyer" else None
    if obj is None:
        raise HTTPException(404, "unknown party")
    return ptype, obj


# ---------- simulator ----------

@router.get("/sim/phones")
def sim_phones(s: Session = Depends(get_db)):
    g = s.execute(select(Group).order_by(Group.created_at)).scalars().first()
    if g is None:
        return []
    out = []
    for m in common.active_members(s, g.id):
        pend = asks.latest_open(s, "member", m.id)
        out.append({"key": f"member:{m.id}", "type": "member", **member_dict(m),
                    "pending": {"id": pend.id, "kind": pend.kind} if pend else None})
    for b in s.execute(select(Buyer).order_by(Buyer.created_at)).scalars():
        pend = asks.latest_open(s, "buyer", b.id)
        out.append({"key": f"buyer:{b.id}", "type": "buyer", "id": b.id, "name": b.name, "name_en": "Buyer",
                    "role": "buyer", "channel": b.channel, "phone": b.phone, "autopilot": False,
                    "language": b.language or "hi",
                    "pending": {"id": pend.id, "kind": pend.kind} if pend else None})
    return out


@router.get("/sim/messages")
def sim_messages(party: str, limit: int = 60, s: Session = Depends(get_db)):
    ptype, obj = _party(s, party)
    col = Message.member_id if ptype == "member" else Message.buyer_id
    rows = s.execute(select(Message).where(col == obj.id).order_by(Message.at.desc(), Message.id.desc())
                     .limit(min(limit, 300))).scalars().all()
    return [message_dict(m) for m in reversed(rows)]


@router.post("/sim/inbound")
async def sim_inbound(party: str = Form(...), text: str = Form(""), button_id: str | None = Form(None),
                      browser_transcript: str | None = Form(None), ivr_digits: str | None = Form(None),
                      reply_to_ask: str | None = Form(None), audio: UploadFile | None = File(None),
                      image: UploadFile | None = File(None)):
    # read uploads here (async), then do all database work in a worker thread so a busy database
    # never blocks the event loop (which would freeze every other request)
    audio_data = await audio.read() if audio is not None else b""
    image_data = await image.read() if image is not None else b""
    return await run_in_threadpool(
        _sim_inbound_sync, party, text, button_id, browser_transcript, ivr_digits, reply_to_ask,
        audio_data, (audio.content_type if audio is not None else None),
        image_data, (image.content_type if image is not None else None))


def _sim_inbound_sync(party, text, button_id, browser_transcript, ivr_digits, reply_to_ask,
                      audio_data: bytes, audio_ctype, image_data: bytes, image_ctype):
    with session_scope() as s:
        out = _save_inbound(s, party, text, button_id, browser_transcript, ivr_digits, reply_to_ask,
                            audio_data, audio_ctype, image_data, image_ctype)
    events.submit({"type": "inbound", "message_id": out["id"]})
    return out


def _save_inbound(s: Session, party, text, button_id, browser_transcript, ivr_digits, reply_to_ask,
                  audio_data: bytes, audio_ctype, image_data: bytes, image_ctype) -> dict:
    ptype, obj = _party(s, party)
    ents: dict = {}
    channel = "simulator"
    if ptype == "member" and obj.channel == "ivr":
        channel = "ivr"
    if ivr_digits:
        pend = asks.latest_open(s, ptype, obj.id)
        t, action = ivr_mock.digits_to_text(ivr_digits, pend.kind if pend else None)
        text = t
        if action and pend:
            button_id = f"ask:{pend.id}:{action}"
        channel = "ivr"
    if button_id:
        ents["button_id"] = button_id
    if browser_transcript:
        ents["browser_transcript"] = browser_transcript.strip()[:500]
    if reply_to_ask:
        ents["reply_to_ask"] = reply_to_ask
    audio_url = image_url = None
    d = settings.media_dir / "inbound"
    d.mkdir(parents=True, exist_ok=True)
    if audio_data:
        if len(audio_data) > MAX_UPLOAD:
            raise HTTPException(413, "voice note too large")
        mime = audio_ctype or "audio/webm"
        p = d / f"{uuid.uuid4().hex}{ext_for(mime) if ext_for(mime) != '.bin' else '.webm'}"
        p.write_bytes(audio_data)
        audio_url, ents["mime"] = f"/media/inbound/{p.name}", mime
    if image_data:
        if len(image_data) > MAX_UPLOAD:
            raise HTTPException(413, "photo too large")
        ext = ".png" if (image_ctype or "").endswith("png") else ".jpg"
        p = d / f"{uuid.uuid4().hex}{ext}"
        p.write_bytes(image_data)
        image_url = f"/media/inbound/{p.name}"
    if not (text.strip() or audio_url or image_url or button_id):
        raise HTTPException(400, "empty message")
    if button_id and not text:
        text = {"yes": "हाँ", "no": "नहीं"}.get(button_id.split(":")[-1], "") if button_id.startswith("ask:") else ""
        if button_id == "statement":
            text = "मेरा हिसाब"
        if ":num:" in button_id:
            text = button_id.rsplit(":", 1)[-1]
    m = Message(direction="in", channel=channel, party_type=ptype, member_id=obj.id if ptype == "member" else None,
                buyer_id=obj.id if ptype == "buyer" else None, phone=obj.phone, text=text.strip()[:2000],
                audio_url=audio_url, image_url=image_url, entities=ents, labels=["SIMULATOR"] if channel != "ivr" else
                [ivr_mock.LABEL], at=clock.now())
    s.add(m)
    s.flush()
    return message_dict(m)


class AutopilotIn(BaseModel):
    on: bool


@router.post("/sim/autopilot")
def sim_autopilot(body: AutopilotIn, s: Session = Depends(get_db)):
    """Switch the demo autopilot for every didi at once (the leader's approvals are never automatic)."""
    g = s.execute(select(Group).order_by(Group.created_at)).scalars().first()
    if g is None:
        raise HTTPException(404, "no group yet")
    n = 0
    for m in common.active_members(s, g.id):
        m.autopilot = body.on
        n += 1
    audit.append(s, actor="system", action="simulator.autopilot", entity="group", entity_id=g.id,
                 data={"on": body.on, "members": n})
    from ..bus import bus

    bus.publish("changed", {"event": "autopilot"})
    return {"on": body.on, "members": n}


# ---------- buyer page ----------

@router.get("/buyers")
def buyers(s: Session = Depends(get_db)):
    return [{"id": b.id, "name": b.name, "type": b.type, "channel": b.channel}
            for b in s.execute(select(Buyer).order_by(Buyer.created_at)).scalars()]


@router.get("/buyer/orders")
def buyer_orders(buyer_id: str, s: Session = Depends(get_db)):
    rows = s.execute(select(Order).where(Order.buyer_id == buyer_id, Order.is_demo_history.is_(False))
                     .order_by(Order.created_at.desc())).scalars()
    return [buyer_order(s, o) for o in rows]


class BuyerReply(BaseModel):
    action: str  # accept | decline | counter
    price_rupees: float | None = Field(None, gt=0, le=100000)


@router.post("/buyer/orders/{oid}/reply")
def buyer_reply(oid: str, body: BuyerReply, s: Session = Depends(get_db)):
    o = s.get(Order, oid)
    if o is None:
        raise HTTPException(404, "order not found")
    ask = asks.latest_open(s, "buyer", o.buyer_id)
    if ask is None or ask.order_id != o.id:
        raise HTTPException(400, "nothing is waiting for your answer")
    ents: dict = {}
    if body.action == "accept":
        text, ents["button_id"] = "हाँ", f"ask:{ask.id}:yes"
    elif body.action == "decline":
        text, ents["button_id"] = "नहीं", f"ask:{ask.id}:no"
    elif body.action == "counter" and body.price_rupees:
        text = f"₹{body.price_rupees:g} प्रति पीस में दो"
    else:
        raise HTTPException(400, "action must be accept, decline or counter (with price_rupees)")
    m = Message(direction="in", channel="web", party_type="buyer", buyer_id=o.buyer_id, text=text, entities=ents,
                labels=["BUYER PAGE"], at=clock.now())
    s.add(m)
    s.commit()
    run_event({"type": "inbound", "message_id": m.id})
    return {"ok": True}


# ---------- operator (JanAI Café) ----------

@router.get("/operators")
def operators(s: Session = Depends(get_db)):
    return [{"id": o.id, "name": o.name, "cafe": o.cafe, "group_ids": o.group_ids, "actions_count": o.actions_count}
            for o in s.execute(select(Operator)).scalars()]


def _operator(s: Session, who: Actor, operator_id: str | None) -> Operator:
    oid = operator_id or (who.id if who.kind == "operator" else None)
    op = s.get(Operator, oid) if oid else None
    if op is None:
        raise HTTPException(403, "operator login needed")
    return op


@router.post("/operator/members")
def operator_onboard(operator_id: str = Form(...), name: str = Form(...), phone: str = Form(...),
                           name_en: str = Form(""), daily_capacity: int = Form(10), has_smartphone: bool = Form(True),
                           skills: str = Form("silai"), consent_audio: UploadFile | None = File(None),
                           s: Session = Depends(get_db), who: Actor = Depends(actor)):
    op = _operator(s, who, operator_id)
    g = s.get(Group, (op.group_ids or [None])[0])
    if g is None:
        raise HTTPException(400, "operator has no group")
    phone = "".join(ch for ch in phone if ch.isdigit())
    if len(phone) == 10:
        phone = "91" + phone
    if len(phone) != 12:
        raise HTTPException(400, "phone must be a 10-digit Indian mobile number")
    if s.execute(select(Member).where(Member.phone == phone, Member.left_at.is_(None))).scalars().first():
        raise HTTPException(409, "this phone is already registered")
    consent_url = None
    if consent_audio is not None:
        data = consent_audio.file.read()
        if data:
            d = settings.media_dir / "consent"
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"consent_{uuid.uuid4().hex}{ext_for(consent_audio.content_type or 'audio/webm')}"
            p.write_bytes(data)
            consent_url = f"/media/consent/{p.name}"
    m = Member(group_id=g.id, name=name.strip()[:100], name_en=name_en.strip()[:100], phone=phone, role="member",
               channel="simulator" if has_smartphone else "ivr", has_smartphone=has_smartphone, autopilot=False,
               created_at=clock.now())
    if consent_url:  # anything beyond name and phone is stored only after recorded consent
        m.consent_at, m.consent_audio_url = clock.now(), consent_url
        m.daily_capacity = max(0, min(daily_capacity, 500))
        m.skills = [x.strip() for x in skills.split(",") if x.strip()][:10]
        m.upi_handle_mock = f"{(name_en or 'didi').split()[0].lower()}{phone[-4:]}@upi-mock"
    s.add(m)
    op.actions_count += 1
    s.flush()
    audit.append(s, actor="operator", actor_id=op.id, action="member.onboarded", entity="member", entity_id=m.id,
                 data={"consent_recorded": bool(consent_url), "has_smartphone": has_smartphone})
    return member_dict(m)


class OperatorProgress(BaseModel):
    operator_id: str
    member_id: str
    qty: int = Field(..., ge=0, le=1000)


@router.post("/operator/progress")
def operator_progress(body: OperatorProgress, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    op = _operator(s, who, body.operator_id)
    m = s.get(Member, body.member_id)
    if m is None or m.group_id not in (op.group_ids or []):
        raise HTTPException(403, "member is not in this operator's groups")
    o = common.active_order_for_member(s, m.id)
    if o is None:
        raise HTTPException(400, "she has no running order")
    op.actions_count += 1
    audit.append(s, actor="operator", actor_id=op.id, action="operator.progress", entity="member", entity_id=m.id,
                 data={"qty": body.qty, "order_id": o.id})
    s.commit()
    run_event({"type": "progress", "order_id": o.id, "member_id": m.id, "qty": body.qty, "source": "operator",
               "operator_id": op.id})
    return {"ok": True, "order_id": o.id}


# ---------- payments (TEST MODE page when Razorpay keys are not set) ----------

@router.post("/payments/{pid}/mock-pay")
def mock_pay(pid: str, s: Session = Depends(get_db)):
    p = s.get(Payment, pid)
    if p is None:
        raise HTTPException(404, "payment not found")
    if p.status == "paid":
        return {"ok": True, "already": True}
    s.close()
    run_event({"type": "payment_paid", "order_id": p.order_id, "payment_id": pid})
    return {"ok": True}


@public.get("/pay/{pid}", response_class=HTMLResponse)
def pay_page(pid: str, s: Session = Depends(get_db)):
    p = s.get(Payment, pid)
    if p is None:
        raise HTTPException(404, "payment not found")
    o = s.get(Order, p.order_id)
    g = s.get(Group, o.group_id)
    prod = s.get(Product, o.product_id)
    paid = p.status == "paid"
    amount = html.escape(fmt_inr(p.amount_paise))
    body = f"""<!doctype html><html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>भुगतान · TEST MODE</title><style>
:root{{--pink:#db2777;--ink:#3b0a24;--bg:#fdf2f8}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);font-family:'Noto Sans','Noto Sans Devanagari',system-ui,sans-serif;color:var(--ink);display:grid;place-items:center;min-height:100vh;padding:16px}}
.card{{background:#fff;border-radius:20px;max-width:420px;width:100%;box-shadow:0 10px 30px #db277722;overflow:hidden}}
.top{{background:linear-gradient(135deg,#db2777,#be185d);color:#fff;padding:20px}}.badge{{display:inline-block;background:#fff3;border:1px solid #fff8;border-radius:99px;padding:3px 10px;font-size:12px;letter-spacing:.06em}}
.amt{{font-size:40px;font-weight:700;margin:8px 0 0}}.body{{padding:20px}}button{{width:100%;border:0;border-radius:14px;padding:16px;font-size:18px;background:var(--pink);color:#fff;font-weight:700;cursor:pointer}}
button:disabled{{background:#9ca3af}}.muted{{color:#9d4b73;font-size:14px}}.ok{{background:#dcfce7;color:#166534;border-radius:12px;padding:12px;margin-top:12px;font-weight:600}}</style></head>
<body><div class="card"><div class="top"><span class="badge">TEST MODE · असली पैसा नहीं</span><div class="amt">{amount}</div>
<div>{html.escape(g.name)}</div></div><div class="body"><p>{o.accepted_total} × {html.escape(prod.name_hi if prod else '')}<br>
<span class="muted">{html.escape(prod.name_en if prod else '')}</span></p>
<button id="b" {'disabled' if paid else ''} onclick="pay()">{'भुगतान हो चुका ✓' if paid else 'भुगतान करें (TEST MODE)'}</button>
<div id="r" class="ok" style="display:{'block' if paid else 'none'}">भुगतान मिल गया। धन्यवाद! (SIMULATED)</div>
<p class="muted">This is a simulated payment page for the Didi Saathi prototype. No real money moves.</p></div></div>
<script>async function pay(){{const b=document.getElementById('b');b.disabled=true;b.textContent='...';
const r=await fetch('/api/payments/{pid}/mock-pay',{{method:'POST'}});if(r.ok){{b.textContent='भुगतान हो चुका ✓';document.getElementById('r').style.display='block'}}else{{b.disabled=false;b.textContent='फिर से कोशिश करें'}}}}</script></body></html>"""
    return HTMLResponse(body)
