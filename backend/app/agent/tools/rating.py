"""Star didi ranking: reads each didi's last 5 finished orders and scores quality, timing and perfection."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.models import Allocation, Member, Order, QcCheck
from ...domain import rating as rating_dom
from ...templates import join_hi, render
from ..runtime import tool
from . import common, messaging

LAST_N = 5


def _record(s: Session, m: Member) -> rating_dom.Record:
    rows = list(s.execute(
        select(Allocation).join(Order, Order.id == Allocation.order_id)
        .where(Allocation.member_id == m.id, Order.group_id == m.group_id, Order.stage == "closed",
               Allocation.qty_assigned > 0)
        .order_by(Order.closed_at.desc()).limit(LAST_N)
    ).scalars())
    r = rating_dom.Record(m.id, orders=len(rows))
    for a in rows:
        r.assigned += a.qty_assigned
        r.on_time += min(a.qty_on_time, a.qty_assigned)
        r.made += a.qty_done
        r.accepted += min(a.qty_accepted, a.qty_done)
    if rows:
        checks = s.execute(select(QcCheck).where(QcCheck.member_id == m.id, QcCheck.attempt == 1,
                                                 QcCheck.order_id.in_([a.order_id for a in rows]))).scalars()
        for q in checks:
            if q.verdict == "pass" or q.leader_decision == "accept":
                r.qc_checks += 1
                r.qc_passed += 1
            elif q.leader_decision == "rework":
                r.qc_checks += 1
            # a flag the leader has not decided yet does not count either way
    return r


def group_ranking(s: Session, group_id: str) -> list[dict]:
    members = {m.id: m for m in common.active_members(s, group_id)}
    out = rating_dom.rank([_record(s, m) for m in members.values()])
    for x in out:
        m = members[x["member_id"]]
        x.update({"name": m.name, "name_en": m.name_en, "role": m.role})
    return out


def stars(ranking: list[dict]) -> list[dict]:
    return [x for x in ranking if "star" in x.get("badges", [])]


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{round(v * 100)}%"


@tool("publish_ratings")
def publish_ratings(s: Session, o: Order) -> dict:
    """After an order closes: every didi who worked on it hears her own rating and the group's star didis."""
    g = common.group_of(s, o)
    ranking = group_ranking(s, g.id)
    by_id = {x["member_id"]: x for x in ranking}
    star_names = join_hi([x["name"] for x in stars(ranking)])
    sent = {}
    for a in common.allocations(s, o.id):
        x = by_id.get(a.member_id)
        if a.qty_assigned <= 0 or x is None or x["score"] is None:
            continue
        m = s.get(Member, a.member_id)
        tip = "rating_tip_star" if "star" in x["badges"] else f"rating_tip_{x['weakest'] or 'good'}"
        text = render("rating_member", name=m.name, score=f"{x['score']:.1f}", q=_pct(x["quality"]),
                      t=_pct(x["timing"]), p=_pct(x["perfection"]), tip=render(tip))
        if star_names and "star" not in x["badges"] and m.role != "leader":
            text += " " + render("rating_stars_line", names=star_names)
        messaging.send(s, m, text, order_id=o.id, labels=["स्टार दीदी"])
        sent[m.name] = x["score"]
    if star_names:
        messaging.send(s, common.leader_of(s, g), render("rating_leader", names=star_names), order_id=o.id,
                       labels=["स्टार दीदी"])
    return {"rated": sent, "stars": [x["name"] for x in stars(ranking)]}
