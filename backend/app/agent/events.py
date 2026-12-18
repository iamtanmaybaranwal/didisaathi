"""Event dispatcher. Inbound messages, scheduler ticks, dashboard clicks and payments all become
events; exactly one is processed at a time, each in its own DB transaction."""
from __future__ import annotations

import logging
import queue
import shutil
import threading

from .. import audit, clock
from ..bus import bus
from ..config import ASSETS_DIR, settings
from ..db import session as dbs
from ..db.models import Ask, Member, Message
from . import autopilot, graph, inbound
from .runtime import AGENT_LOCK, trace, use

log = logging.getLogger("didi.events")
_q: queue.Queue = queue.Queue()
_stop = threading.Event()


def submit(event: dict) -> None:
    _q.put(event)


def drain(limit: int = 10000) -> int:
    n = 0
    while n < limit:
        try:
            ev = _q.get_nowait()
        except queue.Empty:
            break
        dispatch(ev)
        n += 1
    return n


def dispatch(event: dict) -> dict:
    """Process one event synchronously. Returns {'ok': bool, 'error': str|None}."""
    with AGENT_LOCK:
        s = dbs.new_session()
        err = None
        try:
            with use(s, order_id=event.get("order_id")):
                handle(s, event)
            s.commit()
        except Exception as e:  # noqa: BLE001
            s.rollback()
            err = f"{type(e).__name__}: {e}"
            log.exception("event failed: %s", event.get("type"))
            try:
                with use(s, order_id=event.get("order_id")):
                    trace("error", f"event_failed:{event.get('type')}", {k: v for k, v in event.items() if k != "text"},
                          {"error": err}, status="error")
                    audit.append(s, actor="system", action="event.failed", entity="event",
                                 entity_id=event.get("order_id"), data={"event": event, "error": err})
                s.commit()
            except Exception:  # noqa: BLE001
                s.rollback()
        finally:
            s.close()
        bus.publish("changed", {"event": event.get("type"), "order_id": event.get("order_id")})
        return {"ok": err is None, "error": err}


def handle(s, event: dict) -> None:
    t = event.get("type")
    if t == "inbound":
        inbound.handle(s, event["message_id"])
    elif t == "job":
        handle_job(s, event)
    elif t == "vote":
        m = s.get(Member, event["member_id"])
        res = inbound.cast_vote(s, event["approval_id"], m, event["decision"], via=event.get("via", "dashboard"))
        if res.get("ignored"):
            raise ValueError(res["ignored"])
    elif t in ("ui", "order_created", "payment_paid", "progress", "unavailable", "qc_photo"):
        order_id = event["order_id"]
        ev = dict(event)
        ev.pop("order_id", None)
        if t == "order_created":
            ev = {"type": "start"}
        graph.run(order_id, ev)
    else:
        raise ValueError(f"unknown event type {t}")


def handle_job(s, event: dict) -> None:
    kind = event["job_kind"]
    payload = event.get("payload") or {}
    if kind == "autopilot_reply":
        m = s.get(Member, payload.get("member_id"))
        a = s.get(Ask, payload.get("ask_id"))
        if m is None or a is None or not m.autopilot:
            return  # switched to manual after the reply was scheduled: the person answers herself
        text = autopilot.compose_reply(s, m, a)
        if not text:
            return
        _fake_inbound(s, m, text=text, labels=["AUTOPILOT"], reply_to=a.id)
    elif kind == "autopilot_photo":
        m = s.get(Member, payload.get("member_id"))
        if m is None or not m.active or not m.autopilot or not autopilot.enabled():
            return
        src = ASSETS_DIR / "demo" / payload["photo"]
        dst_dir = settings.media_dir / "uploads"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f"auto_{event.get('job_id')}_{payload['photo']}"
        shutil.copyfile(src, dst)
        _fake_inbound(s, m, text="", image_url=f"/media/uploads/{dst.name}", labels=["AUTOPILOT"])
    elif kind == "script_event":
        from sqlalchemy import select

        m = s.execute(select(Member).where(Member.name_en == payload.get("member"))).scalars().first()
        if m is None or not m.active:
            return
        if payload.get("photo"):
            src = ASSETS_DIR / "demo" / payload["photo"]
            dst_dir = settings.media_dir / "uploads"
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / f"script_{event.get('job_id')}_{payload['photo']}"
            shutil.copyfile(src, dst)
            _fake_inbound(s, m, text=payload.get("text", ""), image_url=f"/media/uploads/{dst.name}",
                          labels=["DEMO SCRIPT"])
        elif payload.get("text"):
            _fake_inbound(s, m, text=payload["text"], labels=["DEMO SCRIPT"])
    elif kind == "star_timeout":
        from .tools import rating as rating_tool

        rating_tool.finish_leader_rating(s, event.get("order_id"), timed_out=True)
    elif event.get("order_id"):
        graph.run(event["order_id"], {"type": "job", "job_kind": kind, "payload": payload, "job_id": event.get("job_id")})


def _fake_inbound(s, m: Member, *, text: str = "", image_url: str | None = None, labels: list[str],
                  reply_to: str | None = None) -> None:
    msg = Message(direction="in", channel="simulator", party_type="member", member_id=m.id, phone=m.phone, text=text,
                  image_url=image_url, labels=labels, at=clock.now(),
                  entities={"reply_to_ask": reply_to} if reply_to else {})
    s.add(msg)
    s.flush()
    inbound.handle(s, msg.id)


def worker_loop() -> None:
    while not _stop.is_set():
        try:
            ev = _q.get(timeout=0.5)
        except queue.Empty:
            continue
        dispatch(ev)


def start() -> threading.Thread:
    _stop.clear()
    t = threading.Thread(target=worker_loop, name="didi-agent", daemon=True)
    t.start()
    return t


def stop() -> None:
    _stop.set()
