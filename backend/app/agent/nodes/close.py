from __future__ import annotations

from sqlalchemy import func, select

from ... import audit, clock, scheduler
from ...db.models import Allocation, AuditLog, Member, Order
from ...domain.money import fmt_inr
from ...templates import render
from ..runtime import tool
from ..tools import asks, common, messaging
from ..tools.rating import start_leader_rating
from ._util import EV, ORDER, S, done


@tool("update_reliability")
def update_reliability(s, o) -> dict:
    """reliability = on-time pieces / assigned pieces over the member's last 5 closed orders (default 0.8)."""
    out = {}
    for a in common.allocations(s, o.id):
        m = s.get(Member, a.member_id)
        rows = s.execute(
            select(Allocation).join(Order, Order.id == Allocation.order_id)
            .where(Allocation.member_id == m.id, Order.stage == "closed", Allocation.qty_assigned > 0)
            .order_by(Order.closed_at.desc()).limit(5)
        ).scalars().all()
        assigned = sum(r.qty_assigned for r in rows)
        on_time = sum(min(r.qty_on_time, r.qty_assigned) for r in rows)
        if assigned:
            m.reliability = round(on_time / assigned, 2)
        out[m.name] = m.reliability
    return out


def close(state):
    s, o, e = S(), ORDER(state), EV(state)
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    o.stage, o.substage, o.closed_at = "closed", "", clock.now()
    s.flush()
    update_reliability(s, o)
    scheduler.cancel(s, order_id=o.id)
    asks.close_all(s, order_id=o.id, why="order closed")
    f = int(((o.plan or {}).get("payout") or {}).get("F", 0))
    messaging.send(s, leader, render("closed_leader", F=fmt_inr(f)), order_id=o.id, labels=["SIMULATED PAYOUT"])
    start_leader_rating(s, o)
    n = s.execute(select(func.count()).select_from(AuditLog).where(AuditLog.entity_id == o.id)).scalar() or 0
    head = s.execute(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)).scalar()
    audit.append(s, actor="system", action="order.sealed", entity="order", entity_id=o.id,
                 data={"entries_for_order": n, "chain_head": head})
    return done()
