"""Dashboard API: orders, approvals, members/ledger, audit, group settings, products, trace."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, clock
from ..agent import graph
from ..agent.tools import common, rating, statement
from ..config import settings
from ..db.models import (Allocation, Approval, AuditLog, Buyer, Group, Member, Operator, Order, PayoutLine, Product,
                         TraceEvent)
from ..db.session import get_db
from ..voice import tts
from .deps import Actor, actor, run_event
from .serialize import approval_dict, member_dict, order_brief, order_detail, product_dict

router = APIRouter(prefix="/api")


def _group(s: Session) -> Group:
    g = s.execute(select(Group).order_by(Group.created_at)).scalars().first()
    if g is None:
        raise HTTPException(404, "no group yet: run the seed (Settings → Reset demo)")
    return g


# ---------- group & products ----------

@router.get("/group")
def get_group(s: Session = Depends(get_db)):
    g = _group(s)
    leader = common.leader_of(s, g)
    return {"id": g.id, "name": g.name, "village": g.village, "block": g.block, "district": g.district,
            "settings": common.gsettings(g), "group_fund_paise": g.group_fund_paise, "leader": member_dict(leader)}


class SettingsIn(BaseModel):
    wage_per_hour_paise: int | None = Field(None, ge=0, le=100000)
    margin: str | None = None
    group_fund_pct: str | None = None
    buffer_days: int | None = Field(None, ge=0, le=30)
    payout_quorum_members: int | None = Field(None, ge=0, le=20)
    checkin_hour: int | None = Field(None, ge=0, le=23)
    fairness_floor: int | None = Field(None, ge=0, le=100)
    capacity_wait_hours: float | None = Field(None, ge=0, le=72)


@router.put("/group/settings")
def put_settings(body: SettingsIn, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    g = _group(s)
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    for k in ("margin", "group_fund_pct"):
        if k in upd:
            try:
                f = float(upd[k])
            except ValueError:
                raise HTTPException(400, f"{k} must be a number like 0.10")
            if not 0 <= f <= 1:
                raise HTTPException(400, f"{k} must be between 0 and 1")
    g.settings = {**(g.settings or {}), **upd}
    audit.append(s, actor=who.kind, actor_id=who.id, action="group.settings", entity="group", entity_id=g.id, data=upd)
    return {"settings": common.gsettings(g)}


@router.get("/products")
def products(s: Session = Depends(get_db)):
    return [product_dict(p) for p in s.execute(select(Product).where(Product.active.is_(True))).scalars()]


class ProductIn(BaseModel):
    name_hi: str | None = None
    name_hi_plural: str | None = None
    name_en: str | None = None
    material_cost_paise: int | None = Field(None, ge=0)
    minutes_per_piece: int | None = Field(None, ge=0)
    overhead_paise: int | None = Field(None, ge=0)
    old_price_paise: int | None = Field(None, ge=0)
    qc_checklist: list[str] | None = None


@router.put("/products/{pid}")
def put_product(pid: str, body: ProductIn, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    p = s.get(Product, pid)
    if p is None:
        raise HTTPException(404, "product not found")
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    for k, v in upd.items():
        setattr(p, k, v)
    audit.append(s, actor=who.kind, actor_id=who.id, action="product.update", entity="product", entity_id=p.id, data=upd)
    return product_dict(p)


@router.post("/products/{pid}/photo")
def product_photo(pid: str, file: UploadFile = File(...), s: Session = Depends(get_db)):
    p = s.get(Product, pid)
    if p is None:
        raise HTTPException(404, "product not found")
    data = file.file.read()
    if len(data) > 8_000_000:
        raise HTTPException(413, "photo too large (max 8 MB)")
    ext = ".png" if (file.content_type or "").endswith("png") else ".jpg"
    d = settings.media_dir / "products"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{pid}_ref_{int(clock.real_now().timestamp())}{ext}"
    path.write_bytes(data)
    p.reference_photo_url = f"/media/products/{path.name}"
    return product_dict(p)


# ---------- orders ----------

@router.get("/orders")
def list_orders(include_history: bool = False, s: Session = Depends(get_db)):
    q = select(Order).order_by(Order.created_at.desc())
    if not include_history:
        q = q.where(Order.is_demo_history.is_(False))
    return [order_brief(s, o) for o in s.execute(q).scalars()]


@router.get("/orders/{oid}")
def get_order(oid: str, s: Session = Depends(get_db)):
    o = s.get(Order, oid)
    if o is None:
        raise HTTPException(404, "order not found")
    return order_detail(s, o)


class OrderIn(BaseModel):
    buyer_id: str | None = None
    product_id: str
    qty: int = Field(..., gt=0, le=100000)
    deadline: date
    delivery_place: str = ""
    specs: str = ""


@router.post("/orders")
def create_order(body: OrderIn, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    g = _group(s)
    if body.deadline <= clock.today():
        raise HTTPException(400, "deadline must be in the future")
    b = s.get(Buyer, body.buyer_id) if body.buyer_id else s.execute(select(Buyer).order_by(Buyer.created_at)).scalars().first()
    p = s.get(Product, body.product_id)
    if b is None or p is None:
        raise HTTPException(400, "unknown buyer or product")
    dl = datetime.combine(body.deadline, dtime(18, 0))
    o = Order(group_id=g.id, buyer_id=b.id, product_id=p.id, qty=body.qty, deadline=dl, original_deadline=dl,
              delivery_place=body.delivery_place, specs=body.specs, stage="intake", created_at=clock.now(),
              raw_request=f"(web) {body.qty} x {p.name_en} by {body.deadline.isoformat()}")
    s.add(o)
    s.flush()
    audit.append(s, actor=who.kind if who.kind != "leader" else "buyer", actor_id=who.id or b.id, action="order.created",
                 entity="order", entity_id=o.id, data=body.model_dump(mode="json"))
    s.commit()
    run_event({"type": "order_created", "order_id": o.id})
    return {"id": o.id}


class UiEvent(BaseModel):
    action: str
    payload: dict = {}


UI_ACTIONS = {"requote", "edit_split", "resubmit_split", "qc_decision", "mark_dispatched", "mark_paid",
              "recompute_payout", "run_payouts"}


@router.post("/orders/{oid}/events")
def order_event(oid: str, body: UiEvent, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    if body.action not in UI_ACTIONS:
        raise HTTPException(400, f"unknown action {body.action}")
    if s.get(Order, oid) is None:
        raise HTTPException(404, "order not found")
    if body.action == "mark_paid" and not settings.demo_mode:
        raise HTTPException(403, "mark_paid is a demo-only shortcut")
    s.close()
    run_event({"type": "ui", "order_id": oid, "action": body.action, "payload": body.payload,
               "actor": f"{who.kind}:{who.id or ''}"})
    return {"ok": True}


@router.get("/orders/{oid}/trace")
def order_trace(oid: str, kind: str | None = None, limit: int = 1500, s: Session = Depends(get_db)):
    q = select(TraceEvent).where(TraceEvent.order_id == oid)
    if kind:
        q = q.where(TraceEvent.kind == kind)
    rows = s.execute(q.order_by(TraceEvent.id.desc()).limit(min(limit, 5000))).scalars().all()
    return [{"id": t.id, "run_id": t.run_id, "at": t.at.isoformat(), "kind": t.kind, "name": t.name, "input": t.input,
             "output": t.output, "status": t.status, "duration_ms": t.duration_ms} for t in reversed(rows)]


@router.get("/graph")
def agent_graph():
    from ..agent.nodes import EDGES

    return {"mermaid": graph.mermaid(), "nodes": list(EDGES), "edges": EDGES}


# ---------- approvals ----------

@router.get("/approvals")
def list_approvals(status: str | None = "pending", s: Session = Depends(get_db)):
    q = select(Approval).order_by(Approval.created_at.desc())
    if status:
        q = q.where(Approval.status == status)
    return [approval_dict(s, a) for a in s.execute(q.limit(200)).scalars()]


class VoteIn(BaseModel):
    decision: str  # yes | no
    member_id: str | None = None  # defaults to the leader


@router.post("/approvals/{aid}/vote")
def vote(aid: str, body: VoteIn, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    a = s.get(Approval, aid)
    if a is None:
        raise HTTPException(404, "approval not found")
    g = _group(s)
    voter = body.member_id or (who.id if who.kind == "member" else common.leader_of(s, g).id)
    if who.kind == "member" and voter != who.id:
        raise HTTPException(403, "a member can only cast her own vote")
    if body.decision not in ("yes", "no"):
        raise HTTPException(400, "decision must be yes or no")
    s.close()
    run_event({"type": "vote", "approval_id": aid, "member_id": voter, "decision": body.decision, "via": "dashboard"})
    return {"ok": True}


# ---------- members / ledger ----------

@router.get("/members")
def members(s: Session = Depends(get_db)):
    g = _group(s)
    out = []
    earned = dict(s.execute(select(PayoutLine.member_id, func.sum(PayoutLine.amount_paise))
                            .where(PayoutLine.kind == "member").group_by(PayoutLine.member_id)).all())
    pieces = dict(s.execute(select(PayoutLine.member_id, func.sum(PayoutLine.pieces))
                            .where(PayoutLine.kind == "member").group_by(PayoutLine.member_id)).all())
    orders = dict(s.execute(select(Allocation.member_id, func.count(func.distinct(Allocation.order_id)))
                            .where(Allocation.status.in_(("accepted", "done"))).group_by(Allocation.member_id)).all())
    rows = s.execute(select(Member).where(Member.group_id == g.id).order_by(Member.created_at)).scalars()
    for m in sorted(rows, key=lambda m: m.role != "leader"):
        d = member_dict(m)
        d.update({"earned_paise": int(earned.get(m.id) or 0), "pieces": int(pieces.get(m.id) or 0),
                  "orders": int(orders.get(m.id) or 0)})
        out.append(d)
    return out


def _check_statement_access(s: Session, who: Actor, m: Member) -> None:
    if who.kind == "member" and who.id != m.id:
        raise HTTPException(403, "a member can only see her own record")
    if who.kind == "buyer":
        raise HTTPException(403, "buyers cannot see member records")
    if who.kind == "operator":
        op = s.get(Operator, who.id)
        if op is None or m.group_id not in (op.group_ids or []):
            raise HTTPException(403, "this operator is not assigned to her group")


@router.get("/members/{mid}/statement")
def member_statement(mid: str, format: str = "json", s: Session = Depends(get_db), who: Actor = Depends(actor)):
    m = s.get(Member, mid)
    if m is None:
        raise HTTPException(404, "member not found")
    _check_statement_access(s, who, m)
    if format == "pdf":
        from ..docs.statement import member_statement_pdf

        path = member_statement_pdf(s, m)
        return FileResponse(path, media_type="application/pdf", filename=path.name)
    text = statement.statement_text(s, m)
    if format == "audio":
        url, err = tts.synthesize(text)
        return {"text": text, "audio_url": url, "error": err}
    return {**statement.member_statement(s, m), "text": text, "member": member_dict(m)}


@router.get("/timeline")
def timeline(s: Session = Depends(get_db)):
    """Demo clock (with the days skipped) and where the current order stands against the buyer's date."""
    import math

    now, off = clock.now(), clock.offset()
    out: dict = {"now": now.isoformat(), "real_now": clock.real_now().isoformat(),
                 "skipped_hours": round(off.total_seconds() / 3600, 2), "order": None}
    g = s.execute(select(Group).order_by(Group.created_at)).scalars().first()
    if g is None:
        return out
    o = s.execute(select(Order).where(Order.group_id == g.id, Order.is_demo_history.is_(False),
                                      Order.deadline.is_not(None), Order.confirmed_at.is_not(None))
                  .order_by(Order.created_at.desc())).scalars().first()
    if o is None:
        return out
    start, deadline = o.confirmed_at, o.deadline
    finished = o.dispatched_at
    allocs = common.allocations(s, o.id, ("offered", "accepted", "done"))
    done = sum(a.qty_done for a in allocs)
    total_days = max(1, math.ceil((deadline - start).total_seconds() / 86400))
    ref = finished or now
    day = max(1, min(total_days + 30, math.floor((ref - start).total_seconds() / 86400) + 1))
    # projected finish: remaining pieces at the team's planned daily rate
    rate = sum(a.daily_target for a in allocs if a.status in ("accepted", "done") and a.qty_done < a.qty_assigned)
    remaining = max(0, (o.qty or 0) - done)
    projected = None
    if not finished and o.stage == "in_production":
        projected = (now + timedelta(days=math.ceil(remaining / rate))).isoformat() if rate and remaining else now.isoformat()
    if finished:
        diff = (deadline.date() - finished.date()).days
        status = "done_early" if diff > 0 else "done_on_time" if diff == 0 else "done_late"
    elif now > deadline:
        status, diff = "late", (deadline.date() - now.date()).days
    elif projected and datetime.fromisoformat(projected) > deadline:
        status, diff = "at_risk", (deadline.date() - now.date()).days
    else:
        status, diff = "on_track", (deadline.date() - now.date()).days
    p = common.product_of(s, o)
    out["order"] = {"id": o.id, "product": p.name_hi_plural or p.name_hi if p else "", "qty": o.qty, "done": done,
                    "stage": o.stage, "start": start.isoformat(), "deadline": deadline.isoformat(),
                    "original_deadline": (o.original_deadline or deadline).isoformat(),
                    "finished": finished.isoformat() if finished else None, "projected_finish": projected,
                    "day": day, "total_days": total_days, "days_left_or_early": diff, "status": status}
    return out


@router.get("/ranking")
def ranking(s: Session = Depends(get_db), who: Actor = Depends(actor)):
    """Star didi ranking. Leader, admin and the group's operator see everyone; a didi sees only her own rating
    and the names of the star didis; buyers see nothing."""
    g = _group(s)
    if who.kind == "buyer":
        raise HTTPException(403, "buyers cannot see member records")
    if who.kind == "operator":
        op = s.get(Operator, who.id)
        if op is None or g.id not in (op.group_ids or []):
            raise HTTPException(403, "this operator is not assigned to this group")
    rows = rating.group_ranking(s, g.id)
    stars = [{"member_id": x["member_id"], "name": x["name"], "name_en": x["name_en"]} for x in rating.stars(rows)]
    if who.kind == "member":
        rows = [x for x in rows if x["member_id"] == who.id]
    return {"members": rows, "stars": stars, "weights": rating.rating_dom.WEIGHTS, "last_orders": rating.LAST_N}


@router.get("/languages")
def languages():
    from .. import i18n

    return i18n.options()


class LanguageIn(BaseModel):
    language: str


@router.put("/buyers/{bid}/language")
def buyer_language(bid: str, body: LanguageIn, s: Session = Depends(get_db)):
    from .. import i18n

    b = s.get(Buyer, bid)
    if b is None:
        raise HTTPException(404, "buyer not found")
    if not i18n.valid(body.language):
        raise HTTPException(400, "unknown language")
    b.language = body.language
    return {"ok": True}


@router.put("/group/language")
def group_language(body: LanguageIn, s: Session = Depends(get_db)):
    """Set every didi (and the buyers) to one language at once."""
    from .. import i18n

    if not i18n.valid(body.language):
        raise HTTPException(400, "unknown language")
    g = _group(s)
    for m in s.execute(select(Member).where(Member.group_id == g.id)).scalars():
        m.language = body.language
    for b in s.execute(select(Buyer)).scalars():
        b.language = body.language
    return {"ok": True}


class MemberPatch(BaseModel):
    language: str | None = None
    autopilot: bool | None = None
    channel: str | None = None
    phone: str | None = None
    daily_capacity: int | None = Field(None, ge=0, le=500)


@router.patch("/members/{mid}")
def patch_member(mid: str, body: MemberPatch, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    m = s.get(Member, mid)
    if m is None:
        raise HTTPException(404, "member not found")
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "language" in upd:
        from .. import i18n

        if not i18n.valid(upd["language"]):
            raise HTTPException(400, "unknown language")
    if "channel" in upd and upd["channel"] not in ("simulator", "whatsapp", "ivr"):
        raise HTTPException(400, "channel must be simulator, whatsapp or ivr")
    for k, v in upd.items():
        setattr(m, k, v)
    audit.append(s, actor=who.kind, actor_id=who.id, action="member.update", entity="member", entity_id=m.id, data=upd)
    return member_dict(m)


@router.post("/members/{mid}/leave")
def member_leave(mid: str, s: Session = Depends(get_db), who: Actor = Depends(actor)):
    """Right to leave: personal fields are blanked; ledger lines stay for the group's accounts."""
    m = s.get(Member, mid)
    if m is None:
        raise HTTPException(404, "member not found")
    if m.role == "leader":
        raise HTTPException(400, "choose a new leader before the leader leaves")
    if who.kind == "member" and who.id != m.id:
        raise HTTPException(403, "only she (or the leader/operator) can ask for this")
    if m.consent_audio_url:
        try:
            (settings.media_dir / m.consent_audio_url.removeprefix("/media/")).unlink(missing_ok=True)
        except OSError:
            pass
    m.name, m.name_en, m.phone, m.upi_handle_mock, m.consent_audio_url = "पूर्व सदस्य", "Former member", None, None, None
    m.active, m.left_at, m.skills = False, clock.now(), []
    audit.append(s, actor=who.kind, actor_id=who.id, action="member.left", entity="member", entity_id=m.id,
                 data={"blanked": ["name", "phone", "upi", "consent_audio"]})
    return member_dict(m)


# ---------- audit ----------

@router.get("/audit")
def audit_list(limit: int = 300, action: str | None = None, entity_id: str | None = None, actor_kind: str | None = None,
               s: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        q = q.where(AuditLog.action.contains(action))
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if actor_kind:
        q = q.where(AuditLog.actor == actor_kind)
    rows = s.execute(q.limit(min(limit, 2000))).scalars().all()
    total = s.execute(select(func.count()).select_from(AuditLog)).scalar()
    return {"total": total, "entries": [{"id": r.id, "at": r.at.isoformat(), "actor": r.actor, "actor_id": r.actor_id,
                                         "action": r.action, "entity": r.entity, "entity_id": r.entity_id, "data": r.data,
                                         "prev_hash": r.prev_hash, "hash": r.hash} for r in rows]}


@router.post("/audit/verify")
def audit_verify(s: Session = Depends(get_db)):
    return audit.verify(s)


# ---------- lazy voice for simulator bubbles ----------

@router.get("/messages/{mid}/audio")
def message_audio(mid: str, s: Session = Depends(get_db)):
    from ..db.models import Message

    m = s.get(Message, mid)
    if m is None:
        raise HTTPException(404, "message not found")
    if m.audio_url:
        return {"audio_url": m.audio_url}
    if m.direction != "out":
        raise HTTPException(404, "no audio")
    url, err = tts.synthesize(m.text)
    if not url:
        return {"audio_url": None, "error": err, "fallback": "browser"}
    m.audio_url = url
    return {"audio_url": url}
