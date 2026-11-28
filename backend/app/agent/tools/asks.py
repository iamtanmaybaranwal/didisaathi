"""Pending questions the agent waits on. Each inbound reply is matched to one."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import clock
from ...db.models import Ask, Buyer, Member


def party_of(p: Member | Buyer) -> tuple[str, str]:
    return ("member", p.id) if isinstance(p, Member) else ("buyer", p.id)


def create(s: Session, party: Member | Buyer, kind: str, *, order_id: str | None = None, ref_id: str | None = None,
           payload: dict | None = None, supersede: bool = True) -> Ask:
    ptype, pid = party_of(party)
    if supersede:
        # one open question of the same kind about the same thing at a time
        q = select(Ask).where(Ask.party_type == ptype, Ask.party_id == pid, Ask.kind == kind, Ask.resolved_at.is_(None))
        if order_id:
            q = q.where(Ask.order_id == order_id)
        if ref_id:
            q = q.where(Ask.ref_id == ref_id)
        for old in s.execute(q).scalars():
            old.resolved_at = clock.now()
            old.answer = {"superseded": True}
    a = Ask(party_type=ptype, party_id=pid, kind=kind, order_id=order_id, ref_id=ref_id, payload=payload or {})
    s.add(a)
    s.flush()
    return a


def resolve(a: Ask, answer: dict) -> None:
    a.resolved_at = clock.now()
    a.answer = answer


def latest_open(s: Session, party_type: str, party_id: str, kinds: tuple[str, ...] | None = None) -> Ask | None:
    q = select(Ask).where(Ask.party_type == party_type, Ask.party_id == party_id, Ask.resolved_at.is_(None))
    if kinds:
        q = q.where(Ask.kind.in_(kinds))
    return s.execute(q.order_by(Ask.created_at.desc())).scalars().first()


def open_asks(s: Session, *, order_id: str | None = None, kind: str | None = None, ref_id: str | None = None) -> list[Ask]:
    q = select(Ask).where(Ask.resolved_at.is_(None))
    if order_id:
        q = q.where(Ask.order_id == order_id)
    if kind:
        q = q.where(Ask.kind == kind)
    if ref_id:
        q = q.where(Ask.ref_id == ref_id)
    return list(s.execute(q.order_by(Ask.created_at)).scalars())


def close_all(s: Session, *, order_id: str, kind: str | None = None, ref_id: str | None = None, why: str = "closed") -> int:
    n = 0
    for a in open_asks(s, order_id=order_id, kind=kind, ref_id=ref_id):
        resolve(a, {"closed": why})
        n += 1
    return n
