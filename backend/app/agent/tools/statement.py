"""get_member_statement: a member's own record, on demand ("मेरा हिसाब")."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.models import Allocation, Member, Order, PayoutLine
from ...domain.money import fmt_inr
from ...templates import render
from . import common


def member_statement(s: Session, m: Member) -> dict:
    lines = list(s.execute(select(PayoutLine).where(PayoutLine.member_id == m.id, PayoutLine.kind == "member")
                           .order_by(PayoutLine.paid_at.desc())).scalars())
    orders = []
    for pl in lines:
        o = s.get(Order, pl.order_id)
        p = common.product_of(s, o) if o else None
        orders.append({"order_id": pl.order_id, "product": p.name_hi if p else "—", "pieces": pl.pieces,
                       "amount_paise": pl.amount_paise, "txn_ref": pl.txn_ref, "simulated": pl.simulated,
                       "date": pl.paid_at.isoformat() if pl.paid_at else None})
    active = []
    for a in s.execute(select(Allocation).join(Order, Order.id == Allocation.order_id)
                       .where(Allocation.member_id == m.id, Allocation.status.in_(("offered", "accepted", "done")),
                              Order.stage.notin_(("closed", "cancelled")), Order.is_demo_history.is_(False))).scalars():
        o = s.get(Order, a.order_id)
        p = common.product_of(s, o)
        rate = common.est_labour_per_piece_paise(s, o)
        active.append({"order_id": o.id, "product": p.name_hi if p else "—", "assigned": a.qty_assigned,
                       "done": a.qty_done, "daily_target": a.daily_target, "status": a.status,
                       "estimate_paise": a.qty_done * rate})
    from .rating import group_ranking

    mine = next((x for x in group_ranking(s, m.group_id) if x["member_id"] == m.id), None)
    return {
        "member_id": m.id, "name": m.name, "reliability": m.reliability, "rating": mine,
        "total_earned_paise": sum(l.amount_paise for l in lines),
        "total_pieces": sum(l.pieces for l in lines),
        "orders": orders, "active": active,
    }


def statement_text(s: Session, m: Member) -> str:
    d = member_statement(s, m)
    total = fmt_inr(d["total_earned_paise"])
    if d["active"]:
        a = d["active"][0]
        return render("statement_active", name=m.name, assigned=a["assigned"], done=a["done"],
                      estimate=fmt_inr(a["estimate_paise"]), total=total)
    if d["orders"]:
        o = d["orders"][0]
        return render("statement_idle", name=m.name, n=o["pieces"], amount=fmt_inr(o["amount_paise"]), total=total)
    return render("statement_none", name=m.name)
