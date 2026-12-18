"""Star didi ranking: reads each didi's last 5 finished orders and scores quality, timing and perfection."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import clock, scheduler

from ...db.models import Allocation, Member, Order, QcCheck
from ...domain import rating as rating_dom
from ...templates import join_hi, render
from ..runtime import tool
from . import asks, common, messaging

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
        if a.leader_stars:
            r.qc_checks += 1
            r.qc_passed += a.leader_stars / 5
            if a.stars_by == "leader":
                r.stars_sum += a.leader_stars
                r.stars_n += 1
    if rows:
        checks = s.execute(select(QcCheck).where(QcCheck.member_id == m.id,
                                                 QcCheck.order_id.in_([a.order_id for a in rows]))).scalars()
        for q in checks:
            if q.leader_stars:
                r.stars_sum += q.leader_stars
                r.stars_n += 1
            if q.attempt != 1:
                continue  # quality counts the first photo of each piece
            if q.leader_stars:
                r.qc_checks += 1
                r.qc_passed += q.leader_stars / 5
            elif q.verdict == "pass" or q.leader_decision == "accept":
                r.qc_checks += 1
                r.qc_passed += 1
            elif q.leader_decision == "rework":
                r.qc_checks += 1
            # a photo nobody has decided yet does not count either way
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


STAR_TIMEOUT = timedelta(hours=12)


def _suggested_stars(s: Session, o: Order, a: Allocation) -> int:
    """Suggestion shown to the leader: this order's timing and photo quality, in stars (plain code, not AI)."""
    checks = list(s.execute(select(QcCheck).where(QcCheck.order_id == o.id, QcCheck.member_id == a.member_id,
                                                  QcCheck.attempt == 1)).scalars())
    r = rating_dom.Record(a.member_id, orders=1, assigned=a.qty_assigned, on_time=min(a.qty_on_time, a.qty_assigned),
                          made=a.qty_done, accepted=min(a.qty_accepted, a.qty_done))
    for q in checks:
        if q.leader_stars:
            r.qc_checks += 1
            r.qc_passed += q.leader_stars / 5
        elif q.verdict == "pass" or q.leader_decision == "accept":
            r.qc_checks += 1
            r.qc_passed += 1
        elif q.leader_decision == "rework":
            r.qc_checks += 1
    sc = rating_dom.score(r)["score"]
    return max(1, min(5, round(sc))) if sc is not None else 4


def _queue(s: Session, o: Order) -> list[Allocation]:
    g = common.group_of(s, o)
    return [a for a in common.allocations(s, o.id) if a.qty_assigned > 0 and a.leader_stars is None
            and a.member_id != g.leader_member_id]


def start_leader_rating(s: Session, o: Order) -> None:
    """After the payout: the leader gives every didi 1-5 stars for this order, one question at a time."""
    todo = _queue(s, o)
    if not todo:
        publish_ratings(s, o)
        return
    leader = common.leader_of(s, common.group_of(s, o))
    messaging.send(s, leader, render("star_intro_leader", n=len(todo)), order_id=o.id, labels=["स्टार दीदी"])
    scheduler.schedule(s, "star_timeout", clock.now() + STAR_TIMEOUT, {}, order_id=o.id)
    _ask_next(s, o)


def _ask_next(s: Session, o: Order) -> bool:
    todo = _queue(s, o)
    if not todo:
        return False
    total = len([a for a in common.allocations(s, o.id) if a.qty_assigned > 0]) - (
        1 if common.allocation_for(s, o.id, common.group_of(s, o).leader_member_id) else 0)
    a = todo[0]
    m = s.get(Member, a.member_id)
    sugg = _suggested_stars(s, o, a)
    leader = common.leader_of(s, common.group_of(s, o))
    messaging.ask(s, leader, "rate_member",
                  render("star_ask_leader", i=total - len(todo) + 1, n=total, name=m.name, done=a.qty_done,
                         on_time=min(a.qty_on_time, a.qty_assigned), suggested=sugg),
                  order_id=o.id, ref_id=a.id, payload={"member_id": m.id, "suggested": sugg},
                  labels=["स्टार दीदी"])
    return True


def on_leader_rating(s: Session, ask, stars: int | None, *, via: str) -> None:
    a = s.get(Allocation, ask.ref_id)
    o = s.get(Order, ask.order_id) if ask.order_id else None
    if a is None or o is None or a.leader_stars is not None:
        return
    stars = stars if isinstance(stars, int) and 1 <= stars <= 5 else int((ask.payload or {}).get("suggested") or 4)
    a.leader_stars, a.stars_by = stars, "leader"
    m = s.get(Member, a.member_id)
    leader = common.leader_of(s, common.group_of(s, o))
    from ... import audit

    audit.append(s, actor="leader", actor_id=leader.id, action="member.stars", entity="order", entity_id=o.id,
                 data={"member": m.name, "stars": stars, "via": via})
    messaging.send(s, leader, render("star_ack_leader", name=m.name, stars=stars), order_id=o.id)
    messaging.send(s, m, render("star_member", name=m.name, stars=stars,
                                praise=render(f"praise_{max(3, stars)}") if stars >= 3 else render("rating_tip_quality")),
                   order_id=o.id, labels=["स्टार"])
    if not _ask_next(s, o):
        finish_leader_rating(s, o.id, timed_out=False)


def finish_leader_rating(s: Session, order_id: str | None, *, timed_out: bool) -> None:
    o = s.get(Order, order_id) if order_id else None
    if o is None or (o.plan or {}).get("ratings_published"):
        return
    left = _queue(s, o)
    if timed_out and left:
        for a in left:
            a.leader_stars, a.stars_by = _suggested_stars(s, o, a), "auto"
        asks.close_all(s, order_id=o.id, kind="rate_member", why="timed out")
        leader = common.leader_of(s, common.group_of(s, o))
        messaging.send(s, leader, render("star_timeout_leader", n=len(left)), order_id=o.id)
    elif left:
        return
    scheduler.cancel(s, order_id=o.id, kind="star_timeout")
    publish_ratings(s, o)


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
    o.plan = {**(o.plan or {}), "ratings_published": True}
    return {"rated": sent, "stars": [x["name"] for x in stars(ranking)]}
