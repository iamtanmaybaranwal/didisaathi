"""Agent tools that wrap the pure money logic and the order records.

The LLM never computes any of these numbers."""
from __future__ import annotations

import uuid
from datetime import datetime, time as dtime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import clock
from ...db.models import Allocation, Member, Order, PayoutLine, ProgressEvent, Product
from ...domain import allocation as alloc_dom
from ...domain import payout as payout_dom
from ...domain import pricing
from ...nlu import intents
from ..runtime import tool
from . import approvals, common


@tool("extract_order_spec")
def extract_order_spec(s: Session, o: Order, text: str) -> dict:
    products = list(s.execute(select(Product).where(Product.group_id == o.group_id, Product.active.is_(True))).scalars())
    plist = [{"id": p.id, "name_hi": p.name_hi, "name_en": p.name_en, "aliases": [p.name_hi_plural, *(p.aliases or [])]}
             for p in products]
    spec = intents.extract_order(text, clock.today(), plist)
    if not spec.get("product_id") and len(products) == 1 and spec.get("qty"):
        spec["product_id"] = products[0].id
        spec["product_assumed"] = True
    if spec.get("product_id") and not o.product_id:
        o.product_id = spec["product_id"]
    if spec.get("qty") and not o.qty:
        o.qty = int(spec["qty"])
    if spec.get("deadline") and not o.deadline:
        o.deadline = datetime.combine(spec["deadline"], dtime(18, 0))
    if spec.get("delivery_place") and not o.delivery_place:
        o.delivery_place = spec["delivery_place"]
    if spec.get("specs"):
        o.specs = spec["specs"]
    return {**spec, "deadline": spec["deadline"].isoformat() if spec.get("deadline") else None}


@tool("compute_price")
def compute_price(s: Session, o: Order, price_override_paise: int | None = None) -> dict:
    p = common.product_of(s, o)
    g = common.group_of(s, o)
    st = common.gsettings(g)
    return pricing.compute(
        material_paise=p.material_cost_paise, minutes_per_piece=p.minutes_per_piece,
        wage_per_hour_paise=int(st["wage_per_hour_paise"]), overhead_paise=p.overhead_paise, margin=st["margin"],
        old_price_paise=p.old_price_paise, qty=o.qty or 0, price_override_paise=price_override_paise,
    )


@tool("plan_allocation")
def plan_allocation(s: Session, o: Order, members: list[dict], working_days: int, floor: int,
                    stretch: bool = True) -> dict:
    caps = [alloc_dom.MemberCap(m["member_id"], m["daily_capacity"], str(m["reliability"]), m.get("available_days"),
                                m.get("willing", True)) for m in members]
    return alloc_dom.plan(o.qty or 0, caps, working_days, floor, stretch=stretch)


@tool("reallocate")
def reallocate(s: Session, o: Order, pieces: int, candidates: list[dict], stretch: bool = True) -> dict:
    return alloc_dom.reallocate(pieces, [alloc_dom.Candidate(c["member_id"], c["spare"], str(c["reliability"]),
                                                             c.get("weight"))
                                         for c in candidates], stretch=stretch)


@tool("record_progress")
def record_progress(s: Session, o: Order, a: Allocation, qty: int, source: str, message_id: str | None = None,
                    operator_id: str | None = None) -> dict:
    if message_id and s.execute(select(ProgressEvent).where(ProgressEvent.message_id == message_id)).scalars().first():
        return {"added": 0, "duplicate": True, "done": a.qty_done, "assigned": a.qty_assigned}
    qty = max(0, int(qty))
    add = max(0, min(qty, a.qty_assigned - a.qty_done))
    a.qty_done += add
    if o.deadline is None or clock.now() <= o.deadline:
        a.qty_on_time += add
    s.add(ProgressEvent(allocation_id=a.id, order_id=o.id, member_id=a.member_id, qty=add, source=source,
                        message_id=message_id, operator_id=operator_id, at=clock.now()))
    if a.qty_assigned > 0 and a.qty_done >= a.qty_assigned:
        a.status = "done"
    return {"added": add, "over": qty - add, "done": a.qty_done, "assigned": a.qty_assigned}


@tool("compute_payout")
def compute_payout(s: Session, o: Order, received_paise: int) -> dict:
    p = common.product_of(s, o)
    g = common.group_of(s, o)
    st = common.gsettings(g)
    lines = []
    for a in common.allocations(s, o.id):
        if a.qty_accepted > 0:
            lines.append({"member_id": a.member_id, "pieces": a.qty_accepted, "minutes_per_piece": p.minutes_per_piece})
    accepted = sum(l["pieces"] for l in lines)
    res = payout_dom.split(received_paise=received_paise, material_paise=accepted * p.material_cost_paise,
                           expenses_paise=accepted * p.overhead_paise, group_fund_pct=st["group_fund_pct"], lines=lines)
    names = {m.id: m.name for m in s.execute(select(Member).where(Member.id.in_([l["member_id"] for l in lines]))).scalars()}
    for l in res["lines"]:
        l["name"] = names.get(l["member_id"], "?")
    res["group_fund_pct"] = str(st["group_fund_pct"])
    return res


@tool("send_payout")
def send_payout(s: Session, o: Order, member: Member, amount_paise: int, pieces: int) -> dict:
    """SIMULATED UPI payout. Refuses to run without an approved payout approval."""
    apr = approvals.require_approved(s, o.id, "payout")
    existing = s.execute(select(PayoutLine).where(PayoutLine.order_id == o.id, PayoutLine.member_id == member.id,
                                                  PayoutLine.kind == "member")).scalars().first()
    if existing:
        return {"txn_ref": existing.txn_ref, "duplicate": True}
    txn = f"SIMULATED-UPI-{uuid.uuid4().hex[:10].upper()}"
    s.add(PayoutLine(order_id=o.id, member_id=member.id, kind="member", pieces=pieces, amount_paise=amount_paise,
                     txn_ref=txn, simulated=True, paid_at=clock.now()))
    return {"txn_ref": txn, "approval_id": apr.id, "to": member.upi_handle_mock or "mock-upi", "simulated": True}
