"""Small query helpers shared by nodes and tools."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import clock
from ...db.models import Allocation, Buyer, Group, Member, Order, Product
from ...domain.money import to_fraction

DEFAULT_SETTINGS = {
    "wage_per_hour_paise": 6000,
    "margin": "0.10",
    "group_fund_pct": "0.05",
    "buffer_days": 2,
    "payout_quorum_members": 2,
    "checkin_hour": 19,
    "fairness_floor": 5,
    "capacity_wait_hours": 6,
}


def gsettings(group: Group) -> dict:
    return {**DEFAULT_SETTINGS, **(group.settings or {})}


def order(s: Session, order_id: str) -> Order:
    o = s.get(Order, order_id)
    if o is None:
        raise ValueError(f"order {order_id} not found")
    return o


def group_of(s: Session, o: Order) -> Group:
    return s.get(Group, o.group_id)


def leader_of(s: Session, group: Group) -> Member:
    m = s.get(Member, group.leader_member_id) if group.leader_member_id else None
    if m is None:
        m = s.execute(select(Member).where(Member.group_id == group.id, Member.role == "leader")).scalars().first()
    if m is None:
        raise ValueError("group has no leader")
    return m


def product_of(s: Session, o: Order) -> Product | None:
    return s.get(Product, o.product_id) if o.product_id else None


def buyer_of(s: Session, o: Order) -> Buyer:
    return s.get(Buyer, o.buyer_id)


def active_members(s: Session, group_id: str) -> list[Member]:
    rows = s.execute(
        select(Member).where(Member.group_id == group_id, Member.active.is_(True), Member.left_at.is_(None))
        .order_by(Member.created_at, Member.name)
    ).scalars()
    return sorted(rows, key=lambda m: m.role != "leader")  # leader first, then by joining order


def is_available(m: Member, at: datetime | None = None) -> bool:
    at = at or clock.now()
    return m.active and m.left_at is None and (m.unavailable_until is None or m.unavailable_until <= at)


def allocations(s: Session, order_id: str, statuses: tuple[str, ...] | None = None) -> list[Allocation]:
    q = select(Allocation).where(Allocation.order_id == order_id)
    if statuses:
        q = q.where(Allocation.status.in_(statuses))
    return list(s.execute(q.order_by(Allocation.created_at, Allocation.id)).scalars())


def allocation_for(s: Session, order_id: str, member_id: str) -> Allocation | None:
    return s.execute(select(Allocation).where(Allocation.order_id == order_id, Allocation.member_id == member_id)
                     .where(Allocation.status != "declined")).scalars().first()


def active_order_for_member(s: Session, member_id: str) -> Order | None:
    """The member's most recent order that is still running."""
    rows = s.execute(
        select(Order).join(Allocation, Allocation.order_id == Order.id)
        .where(Allocation.member_id == member_id, Allocation.status.in_(("accepted", "offered", "done")),
               Order.stage.in_(("allocating", "in_production", "dispatch")))
        .order_by(Order.created_at.desc())
    ).scalars().first()
    return rows


def open_orders(s: Session, group_id: str) -> list[Order]:
    return list(s.execute(select(Order).where(Order.group_id == group_id, Order.stage.notin_(("closed", "cancelled")),
                                              Order.is_demo_history.is_(False))
                          .order_by(Order.created_at.desc())).scalars())


def working_days_left(o: Order, buffer_days: int, now: datetime | None = None) -> int:
    now = now or clock.now()
    if not o.deadline:
        return 1
    return max(1, (o.deadline.date() - now.date()).days - buffer_days)


def days_left(o: Order, now: datetime | None = None) -> int:
    now = now or clock.now()
    if not o.deadline:
        return 0
    return max(0, (o.deadline.date() - now.date()).days)


def est_labour_per_piece_paise(s: Session, o: Order) -> int:
    """Estimated member earning per piece, used in offers and on-demand statements (final split is payout.split)."""
    p = product_of(s, o)
    g = group_of(s, o)
    if not p or not o.quoted_price_paise:
        return 0
    fund = to_fraction(gsettings(g)["group_fund_pct"])
    est = o.quoted_price_paise - p.material_cost_paise - p.overhead_paise - o.quoted_price_paise * fund
    return max(0, int(est))


def next_time_at_hour(hour: int, after: datetime | None = None, minute: int = 0) -> datetime:
    after = after or clock.now()
    t = after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if t <= after:
        t += timedelta(days=1)
    return t


def product_word(p: Product | None, plural: bool = True) -> str:
    if p is None:
        return "पीस"
    return (p.name_hi_plural or p.name_hi) if plural else p.name_hi
