"""Health, live stream, demo admin (seed/reset/time-warp/failure drills) and webhooks."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import clock, scheduler, seed
from ..agent import events
from ..agent.runtime import AGENT_LOCK
from ..bus import bus
from ..channels import whatsapp
from ..config import drills, settings
from ..db import session as dbs
from ..db.models import Job, Message, Payment
from ..db.session import get_db
from ..integrations import llm, payments
from ..voice import tts

log = logging.getLogger("didi.api")
router = APIRouter(prefix="/api")
hooks = APIRouter()


def _demo_only():
    if not settings.demo_mode:
        raise HTTPException(403, "demo mode is off")


def _require_admin(request: Request) -> None:
    """Destructive admin actions need ADMIN_PASSWORD (sent as X-Admin-Password). Never stored in code."""
    if not settings.admin_password:
        raise HTTPException(403, "Admin password is not set on this server (ADMIN_PASSWORD in .env)")
    given = request.headers.get("x-admin-password", "")
    if not hmac.compare_digest(given.encode("utf-8"), settings.admin_password.encode("utf-8")):
        time.sleep(1.0)  # slow down guessing
        raise HTTPException(401, "गलत पासवर्ड · wrong admin password")


@router.get("/health")
def health():
    return {
        "ok": True, "demo_mode": settings.demo_mode, "autopilot": settings.autopilot,
        "now": clock.now().isoformat(), "offset_hours": round(clock.offset().total_seconds() / 3600, 2),
        "integrations": {
            "gemini": {"configured": settings.gemini_enabled, "model": settings.gemini_model},
            "sarvam": {"configured": settings.sarvam_enabled},
            "whatsapp": {"configured": settings.whatsapp_enabled and not whatsapp.auth_paused(),
                         "problem": whatsapp.auth_status()},
            "razorpay": {"configured": settings.razorpay_enabled},
        },
        "drills": {k: getattr(drills, k) for k in ("stt_off", "tts_off", "llm_off", "whatsapp_off")},
        "public_base_url": settings.public_base_url,
    }


@router.get("/health/deep")
def health_deep():
    return {"gemini": llm.health(), "sarvam": tts.health(), "whatsapp": whatsapp.health(), "razorpay": payments.health()}


@router.get("/stream")
async def stream(request: Request):
    q = bus.subscribe()

    async def gen():
        try:
            yield "retry: 2000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------- demo admin ----------

@router.post("/admin/seed")
def admin_seed(request: Request):
    _demo_only()
    _require_admin(request)
    with AGENT_LOCK, dbs.session_scope() as s:
        return seed.seed(s)


@router.post("/admin/reset")
def admin_reset(request: Request):
    _demo_only()
    _require_admin(request)
    with AGENT_LOCK:
        while True:  # drop anything queued for the old data
            try:
                events._q.get_nowait()
            except Exception:  # noqa: BLE001
                break
        res = seed.reset_all()
    bus.publish("reset", {})
    return res


@router.post("/admin/time-warp")
def admin_time_warp(hours: float = Query(..., gt=0, le=24 * 30)):
    _demo_only()
    res = scheduler.time_warp(hours)
    bus.publish("changed", {"event": "time_warp"})
    return res


@router.get("/admin/clock")
def admin_clock(s: Session = Depends(get_db)):
    nxt = s.execute(select(Job).where(Job.status == "pending").order_by(Job.due_at).limit(15)).scalars().all()
    return {"now": clock.now().isoformat(), "offset_hours": round(clock.offset().total_seconds() / 3600, 2),
            "next_jobs": [{"id": j.id, "kind": j.kind, "due_at": j.due_at.isoformat(), "order_id": j.order_id}
                          for j in nxt]}


class DrillsIn(BaseModel):
    stt_off: bool | None = None
    tts_off: bool | None = None
    llm_off: bool | None = None
    whatsapp_off: bool | None = None


@router.post("/admin/drills")
def admin_drills(body: DrillsIn):
    _demo_only()
    for k, v in body.model_dump().items():
        if v is not None:
            setattr(drills, k, v)
    bus.publish("changed", {"event": "drills"})
    return {k: getattr(drills, k) for k in ("stt_off", "tts_off", "llm_off", "whatsapp_off")}


# ---------- WhatsApp webhook ----------

@hooks.get("/webhooks/whatsapp")
def wa_verify(mode: str = Query(None, alias="hub.mode"), token: str = Query(None, alias="hub.verify_token"),
              challenge: str = Query(None, alias="hub.challenge")):
    if mode == "subscribe" and token == settings.whatsapp_verify_token:
        return PlainTextResponse(challenge or "")
    raise HTTPException(403, "verify token mismatch")


@hooks.post("/webhooks/whatsapp")
async def wa_inbound(request: Request):
    body = await request.body()
    if not whatsapp.verify_signature(body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(401, "bad signature")
    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        return {"ok": True}
    # database work runs in a worker thread so a busy database never freezes the server
    return await run_in_threadpool(_store_wa_messages, payload)


def _store_wa_messages(payload: dict) -> dict:
    accepted = 0
    for im in whatsapp.parse_inbound(payload):
        ents = {"wa_media_id": im.media_id, "mime": im.media_mime} if im.media_id else {}
        if im.button_id:
            ents["button_id"] = im.button_id
        ctx_id = (im.raw.get("context") or {}).get("id")
        if ctx_id:
            ents["wa_context_id"] = ctx_id
        s = dbs.new_session()
        try:
            m = Message(direction="in", channel="whatsapp", party_type="unknown", phone=im.from_phone, text=im.text,
                        external_id=im.external_id, entities=ents, at=clock.now())
            s.add(m)
            s.commit()  # unique external_id: a duplicate delivery fails here and is ignored
            events.submit({"type": "inbound", "message_id": m.id})
            accepted += 1
        except IntegrityError:
            s.rollback()
        finally:
            s.close()
    return {"ok": True, "accepted": accepted}


# ---------- Razorpay webhook (test mode) ----------

@hooks.post("/webhooks/razorpay")
async def rzp_webhook(request: Request):
    body = await request.body()
    if not payments.verify_webhook(body, request.headers.get("x-razorpay-signature")):
        raise HTTPException(401, "bad signature (set RAZORPAY_WEBHOOK_SECRET)")
    j = json.loads(body or b"{}")
    if j.get("event") != "payment_link.paid":
        return {"ok": True, "ignored": j.get("event")}
    ref = (((j.get("payload") or {}).get("payment_link") or {}).get("entity") or {}).get("reference_id")
    return await run_in_threadpool(_mark_rzp_paid, ref)


def _mark_rzp_paid(ref: str | None) -> dict:
    with dbs.session_scope() as s:
        p = s.get(Payment, ref) if ref else None
        if p is None or p.status == "paid":
            return {"ok": True}
        events.submit({"type": "payment_paid", "order_id": p.order_id, "payment_id": p.id})
    return {"ok": True}


def poll_razorpay_once() -> int:
    """Local dev has no public webhook URL, so we also poll test-mode links."""
    if not settings.razorpay_enabled:
        return 0
    n = 0
    with dbs.session_scope() as s:
        for p in s.execute(select(Payment).where(Payment.status == "created", Payment.provider == "razorpay_test")).scalars():
            try:
                if payments.fetch_status(p.provider_ref) == "paid":
                    events.submit({"type": "payment_paid", "order_id": p.order_id, "payment_id": p.id})
                    n += 1
            except Exception as e:  # noqa: BLE001
                log.warning("razorpay poll failed: %s", e)
    return n
