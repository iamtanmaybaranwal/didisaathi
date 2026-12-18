from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..agent.tools import common
from ..agent.tools.messaging import message_dict
from ..db.models import (Allocation, Approval, Ask, Buyer, Member, Message, Order, Payment, PayoutLine, ProgressEvent,
                         Product, QcCheck)


def iso(d):
    return d.isoformat() if d else None


def member_dict(m: Member) -> dict:
    return {"id": m.id, "name": m.name, "name_en": m.name_en, "role": m.role, "phone": m.phone, "channel": m.channel,
            "daily_capacity": m.daily_capacity, "reliability": m.reliability, "has_smartphone": m.has_smartphone,
            "autopilot": m.autopilot, "active": m.active and m.left_at is None, "consent_at": iso(m.consent_at),
            "unavailable_until": iso(m.unavailable_until), "upi_handle_mock": m.upi_handle_mock, "skills": m.skills,
            "left_at": iso(m.left_at), "language": m.language or "hi"}


def product_dict(p: Product | None) -> dict | None:
    if p is None:
        return None
    return {"id": p.id, "name_hi": p.name_hi, "name_hi_plural": p.name_hi_plural, "name_en": p.name_en,
            "material_cost_paise": p.material_cost_paise, "minutes_per_piece": p.minutes_per_piece,
            "overhead_paise": p.overhead_paise, "old_price_paise": p.old_price_paise,
            "reference_photo_url": p.reference_photo_url, "qc_checklist": p.qc_checklist, "aliases": p.aliases}


def approval_dict(s: Session, a: Approval) -> dict:
    names = {m.id: m.name for m in s.execute(select(Member).where(Member.id.in_(a.approvers or []))).scalars()}
    from ..agent.tools.approvals import tally

    o = s.get(Order, a.order_id) if a.order_id else None
    leader_id = None
    if o:
        leader_id = common.leader_of(s, common.group_of(s, o)).id
    t = tally(a, leader_id) if leader_id else {}
    return {"id": a.id, "order_id": a.order_id, "type": a.type, "payload": a.payload, "status": a.status,
            "quorum": a.quorum, "approvers": [{"id": i, "name": names.get(i, "?"), "is_leader": i == leader_id,
                                               "vote": (a.votes or {}).get(i, {}).get("vote")} for i in a.approvers or []],
            "tally": t, "created_at": iso(a.created_at), "decided_at": iso(a.decided_at),
            "order": order_brief(s, o) if o else None}


def order_brief(s: Session, o: Order) -> dict:
    p = common.product_of(s, o)
    b = s.get(Buyer, o.buyer_id)
    allocs = common.allocations(s, o.id, ("offered", "accepted", "done"))
    done = sum(a.qty_done for a in allocs)
    risks = [r for r in (o.risks or [])]
    recent = [r for r in risks if r.get("type") in ("behind", "silent", "deadline", "unavailable")]
    badge = "on_track"
    if o.stage == "in_production":
        if o.deadline and clock.now() > o.deadline:
            badge = "late"
        elif any(r.get("type") in ("deadline",) for r in recent) or any(
                r.get("type") in ("behind", "silent") and r.get("day", "") >= (clock.today() - timedelta(days=1)).isoformat()
                for r in recent):
            badge = "at_risk"
    pending = s.execute(select(Approval).where(Approval.order_id == o.id, Approval.status == "pending")).scalars().all()
    return {"id": o.id, "stage": o.stage, "substage": o.substage, "qty": o.qty, "done": done,
            "pct": round(100 * done / o.qty) if o.qty else 0, "product": product_dict(p),
            "buyer": {"id": b.id, "name": b.name} if b else None, "deadline": iso(o.deadline),
            "original_deadline": iso(o.original_deadline), "quoted_price_paise": o.quoted_price_paise,
            "created_at": iso(o.created_at), "risk": badge, "pending_approvals": len(pending),
            "is_demo_history": o.is_demo_history, "accepted_total": o.accepted_total}


def burnup(s: Session, o: Order) -> list[dict]:
    start = o.production_started_at or o.confirmed_at
    if not start or not o.deadline:
        return []
    allocs = common.allocations(s, o.id, ("accepted", "done", "offered"))
    per_day = sum(a.daily_target for a in allocs) or 1
    events = s.execute(select(ProgressEvent).where(ProgressEvent.order_id == o.id).order_by(ProgressEvent.at)).scalars().all()
    by_day = defaultdict(int)
    for e in events:
        by_day[e.at.date()] += e.qty
    out, cum = [], 0
    day = start.date()
    end = max(o.deadline.date(), clock.today())
    i = 0
    while day <= end and i < 90:
        cum += by_day.get(day, 0)
        out.append({"day": day.isoformat(), "planned": min(o.qty or 0, per_day * (i + 1)),
                    "done": cum if day <= clock.today() else None})
        day += timedelta(days=1)
        i += 1
    return out


def order_detail(s: Session, o: Order) -> dict:
    d = order_brief(s, o)
    members = {m.id: m for m in s.execute(select(Member).where(Member.group_id == o.group_id)).scalars()}
    allocs = []
    for a in common.allocations(s, o.id):
        m = members.get(a.member_id)
        allocs.append({"id": a.id, "member_id": a.member_id, "name": m.name if m else "?", "name_en": m.name_en if m else "",
                       "qty_assigned": a.qty_assigned, "qty_done": a.qty_done, "qty_accepted": a.qty_accepted,
                       "daily_target": a.daily_target, "status": a.status, "rework_pending": a.rework_pending,
                       "reliability": m.reliability if m else None, "daily_capacity": m.daily_capacity if m else None,
                       "channel": m.channel if m else None,
                       "available": common.is_available(m) if m else False})
    qcs = [{"id": q.id, "member_id": q.member_id, "name": members[q.member_id].name if q.member_id in members else "?",
            "photo_url": q.photo_url, "verdict": q.verdict, "reasons": q.reasons, "reason_hi": q.reason_hi,
            "source": q.source, "attempt": q.attempt, "leader_decision": q.leader_decision, "leader_stars": q.leader_stars, "at": iso(q.at)}
           for q in s.execute(select(QcCheck).where(QcCheck.order_id == o.id).order_by(QcCheck.at.desc())).scalars()]
    approvals = [approval_dict(s, a) for a in s.execute(select(Approval).where(Approval.order_id == o.id)
                                                         .order_by(Approval.created_at)).scalars()]
    pays = [{"id": p.id, "amount_paise": p.amount_paise, "status": p.status, "link_url": p.link_url,
             "provider": p.provider, "simulated": p.simulated, "paid_at": iso(p.paid_at)}
            for p in s.execute(select(Payment).where(Payment.order_id == o.id)).scalars()]
    payout = [{"member_id": l.member_id, "name": members[l.member_id].name if l.member_id in members else None,
               "kind": l.kind, "pieces": l.pieces, "amount_paise": l.amount_paise, "txn_ref": l.txn_ref,
               "simulated": l.simulated, "paid_at": iso(l.paid_at)}
              for l in s.execute(select(PayoutLine).where(PayoutLine.order_id == o.id)).scalars()]
    msgs = [message_dict(m) for m in s.execute(select(Message).where(Message.order_id == o.id)
                                                .order_by(Message.at.desc()).limit(150)).scalars()]
    for m in msgs:
        pid = m["member_id"]
        m["party_name"] = members[pid].name if pid in members else (s.get(Buyer, m["buyer_id"]).name if m["buyer_id"] else "?")
    group = common.group_of(s, o)
    d.update({"costing": o.costing, "plan": o.plan, "risks": o.risks, "allocations": allocs, "qc": qcs,
              "approvals": approvals, "payments": pays, "payout_lines": payout, "messages": msgs,
              "burnup": burnup(s, o), "invoice_url": o.invoice_url, "raw_request": o.raw_request,
              "delivery_place": o.delivery_place, "specs": o.specs,
              "group": {"id": group.id, "name": group.name, "settings": common.gsettings(group)},
              "timestamps": {k: iso(getattr(o, k)) for k in ("created_at", "confirmed_at", "production_started_at",
                                                             "dispatched_at", "paid_at", "closed_at")}})
    return d


def buyer_order(s: Session, o: Order) -> dict:
    """What a buyer may see: the group, never a member's name or phone."""
    p = common.product_of(s, o)
    g = common.group_of(s, o)
    done = sum(a.qty_done for a in common.allocations(s, o.id, ("accepted", "done")))
    pay = s.execute(select(Payment).where(Payment.order_id == o.id).order_by(Payment.created_at.desc())).scalars().first()
    ask = s.execute(select(Ask).where(Ask.party_type == "buyer", Ask.party_id == o.buyer_id, Ask.order_id == o.id,
                                      Ask.resolved_at.is_(None)).order_by(Ask.created_at.desc())).scalars().first()
    return {"id": o.id, "group": g.name, "stage": o.stage, "product": p.name_hi if p else None,
            "product_en": p.name_en if p else None, "qty": o.qty, "deadline": iso(o.deadline),
            "price_paise": o.quoted_price_paise if o.substage != "awaiting_quote_approval" else None,
            "pct": round(100 * done / o.qty) if o.qty else 0, "invoice_url": o.invoice_url,
            "payment": {"id": pay.id, "link_url": pay.link_url, "status": pay.status, "amount_paise": pay.amount_paise,
                        "test_mode": True} if pay else None,
            "waiting_for_you": {"ask_id": ask.id, "kind": ask.kind} if ask else None}
