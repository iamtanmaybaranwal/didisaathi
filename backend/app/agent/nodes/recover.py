from __future__ import annotations

import math
from datetime import timedelta

from ... import clock
from ...db.models import Allocation, Approval, Member, new_id
from ...domain import allocation as alloc_dom
from ...domain.money import ceil_div, fmt_inr
from ...templates import hi_date, render
from ..runtime import tool, trace
from ..tools import approvals, asks, common, messaging
from ..tools.domain_tools import reallocate
from ._util import EV, ORDER, S, add_risk, done, plan_get, plan_set


def _candidates(s, o, exclude: set[str]) -> list[dict]:
    g = common.group_of(s, o)
    st = common.gsettings(g)
    wd = common.working_days_left(o, int(st["buffer_days"]))
    out = []
    for m in common.active_members(s, g.id):
        if m.id in exclude or not common.is_available(m):
            continue
        a = common.allocation_for(s, o.id, m.id)
        own_left = max(0, a.qty_assigned - a.qty_done) if a else 0
        spare = alloc_dom.spare_capacity(m.daily_capacity, wd, own_left)
        # everyone available can take a share; those with spare room are asked first
        out.append({"member_id": m.id, "spare": spare, "reliability": m.reliability, "weight": m.daily_capacity})
    return out


def _send_offers(s, o, pool_id: str, pool: dict, lines: list[dict]) -> None:
    rate = common.est_labour_per_piece_paise(s, o)
    src = s.get(Member, pool["from"])
    for l in lines:
        m = s.get(Member, l["member_id"])
        qty = pool["pending"].get(m.id, 0) + l["qty"]  # a new offer replaces her open one for this pool
        pool["pending"][m.id] = qty
        messaging.ask(s, m, "realloc_offer", render("realloc_ask", name=m.name, other=src.name, qty=qty,
                                                    amount=fmt_inr(qty * rate)),
                      order_id=o.id, ref_id=pool_id, payload={"qty": qty, "pool": pool_id})


def offer_pieces(s, o, from_member: Member, pieces: int, *, reason: str, days: int | None = None) -> dict:
    """Offer a member's remaining pieces to didis with spare capacity. Each must say हाँ."""
    pool_id = new_id("pool")
    cands = _candidates(s, o, exclude={from_member.id})
    r = reallocate(s, o, pieces=pieces, candidates=cands)
    pool = {"from": from_member.id, "pieces": pieces, "reason": reason, "days": days, "pending": {}, "accepted": {},
            "declined": [], "unplaced": r["unplaced"], "at": clock.now().isoformat()}
    _send_offers(s, o, pool_id, pool, r["lines"])
    pl = plan_get(o)
    pl.setdefault("pools", {})[pool_id] = pool
    plan_set(o, pl)
    trace("plan", "reallocation_plan", {"from": from_member.name, "pieces": pieces, "reason": reason},
          {"offers": {s.get(Member, l["member_id"]).name: l["qty"] for l in r["lines"]}, "unplaced": r["unplaced"]})
    if not r["lines"]:
        _pool_finished(s, o, pool_id, pool)
    return {"pool_id": pool_id, **r}


def _reoffer(s, o, pool_id: str, pool: dict, member_id: str, qty: int) -> None:
    """She could not take these pieces: offer them to the others (not her, not anyone already asked)."""
    pool["declined"].append(member_id)
    # everyone still available except her shares them (a didi already asked gets a bigger offer)
    r = reallocate(s, o, pieces=qty, candidates=_candidates(s, o, {pool["from"], *pool["declined"]}))
    pool["unplaced"] += r["unplaced"]
    _send_offers(s, o, pool_id, pool, r["lines"])


def _withdraw_offers(s, o, m: Member) -> None:
    """A didi who is away cannot take extra pieces: offers waiting on her go to the others."""
    pl = plan_get(o)
    for pool_id, pool in (pl.get("pools") or {}).items():
        if pool.get("closed") or m.id not in pool.get("pending", {}):
            continue
        qty = int(pool["pending"].pop(m.id))
        for q in asks.open_asks(s, order_id=o.id, kind="realloc_offer", ref_id=pool_id):
            if q.party_id == m.id:
                asks.resolve(q, {"closed": "away"})
        _reoffer(s, o, pool_id, pool, m.id, qty)
        if not pool["pending"]:
            _pool_finished(s, o, pool_id, pool)
    plan_set(o, pl)


def _pool_finished(s, o, pool_id: str, pool: dict) -> None:
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    src = s.get(Member, pool["from"])
    taken = sum(pool["accepted"].values())
    if taken:
        names = ", ".join(f"{s.get(Member, mid).name} {q}" for mid, q in pool["accepted"].items())
        messaging.send(s, leader, render("realloc_leader", other=src.name, days=pool.get("days") or "कुछ", qty=taken,
                                         lines=names), order_id=o.id)
    if pool["unplaced"]:
        messaging.send(s, leader, render("realloc_unplaced_leader", qty=pool["unplaced"]), order_id=o.id)
    pool["closed"] = True


def _projection(s, o) -> tuple[int, int, int]:
    remaining, rate = 0, 0
    for a in common.allocations(s, o.id, ("accepted", "offered")):
        m = s.get(Member, a.member_id)
        left = max(0, a.qty_assigned - a.qty_done)
        remaining += left
        if left and common.is_available(m):
            rate += max(1, a.daily_target)
    remaining += sum(int(p.get("unplaced", 0)) for p in ((o.plan or {}).get("pools") or {}).values())
    days_left = common.days_left(o)
    needed = ceil_div(remaining, rate) if rate else (999 if remaining else 0)
    return remaining, days_left, needed


def _days_away(m: Member) -> int:
    if m.unavailable_until is None or m.unavailable_until <= clock.now():
        return 0
    return math.ceil((m.unavailable_until - clock.now()).total_seconds() / 86400)


def catch_up(s, o) -> dict:
    """The buyer's date is fixed. When the work is running behind, share it out again so it is finished in time:
    pieces held by didis who are away go to the others, a didi far behind keeps what she can manage, and
    everyone's daily target is raised to finish by the date. Never asks the buyer for more time."""
    g = common.group_of(s, o)
    st = common.gsettings(g)
    leader = common.leader_of(s, g)
    wd = common.working_days_left(o, int(st["buffer_days"]))
    moved, raised = 0, []
    for a in common.allocations(s, o.id, ("accepted",)):
        m = s.get(Member, a.member_id)
        left = max(0, a.qty_assigned - a.qty_done)
        if not left:
            continue
        back = max(0, wd - _days_away(m))
        can = min(left, max(1, m.daily_capacity) * 3 // 2 * back)  # up to 1.5x her normal day
        if left > can:
            give = left - can
            a.qty_assigned -= give
            if a.qty_assigned <= a.qty_done:
                a.status = "done" if a.qty_done else "declined"
            offer_pieces(s, o, m, give, reason="catch_up")
            moved += give
        left = max(0, a.qty_assigned - a.qty_done)
        if left and back:
            need = ceil_div(left, back)
            if need > a.daily_target:
                a.daily_target = need
                raised.append(m)
                messaging.send(s, m, render("catchup_member", name=m.name, daily=need, left=left), order_id=o.id)
    if moved or raised:
        messaging.send(s, leader, render("catchup_leader", moved=moved, n=len(raised), deadline=hi_date(o.deadline)),
                       order_id=o.id)
    trace("plan", "catch_up", {"working_days_left": wd}, {"pieces_moved": moved, "targets_raised": len(raised)})
    return {"moved": moved, "raised": len(raised)}


def maybe_extension(s, o, extra: int | None = None, reason: str = "delay") -> bool:
    """Only when the leader herself asks for more time; the agent never does this on its own."""
    if approvals.pending(s, o.id) and any(a.type == "extension" for a in approvals.pending(s, o.id)):
        return False
    remaining, days_left, needed = _projection(s, o)
    if extra is None:
        if not remaining or needed <= days_left:
            return False
        extra = needed - days_left
    if needed >= 999:
        extra = max(extra, 3)
    extra = max(1, min(int(extra), 30))
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    new_deadline = o.deadline + timedelta(days=extra)
    apr = approvals.request(s, order_id=o.id, type="extension",
                            payload={"extra_days": extra, "new_deadline": new_deadline.isoformat(), "remaining": remaining,
                                     "days_left": days_left, "reason": reason},
                            approvers=[leader.id], quorum={"leader": True, "members": 0})
    messaging.ask(s, leader, "approval", render("extension_to_leader", remaining=remaining, days_left=days_left, extra=extra),
                  order_id=o.id, ref_id=apr.id)
    add_risk(o, {"type": "deadline", "detail": f"{remaining} left, {days_left} days", "since": clock.now().isoformat()})
    return True


@tool("send_extension_to_buyer")
def send_extension_to_buyer(s, o, apr: Approval) -> dict:
    approvals.require_approved(s, o.id, "extension", approval_id=apr.id)
    g, b = common.group_of(s, o), common.buyer_of(s, o)
    nd = apr.payload["new_deadline"]
    from datetime import datetime

    key = "extension_to_buyer_capacity" if apr.payload.get("reason") == "capacity" else "extension_to_buyer"
    p = common.product_of(s, o)
    a = messaging.ask(s, b, "extension_buyer", render(key, group=g.name, extra=apr.payload["extra_days"],
                                                      qty=o.qty, product=common.product_word(p),
                                                      new_deadline=hi_date(datetime.fromisoformat(nd))),
                      order_id=o.id, ref_id=apr.id)
    return {"ask_id": a.id}


def recover(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    st = common.gsettings(g)
    leader = common.leader_of(s, g)

    if t == "unavailable":
        from .allocate import release_allocation

        m = s.get(Member, e["member_id"])
        days = max(1, min(int(e.get("days") or 1), 60))
        m.unavailable_until = clock.now() + timedelta(days=days)
        a = common.allocation_for(s, o.id, m.id)
        left = max(0, a.qty_assigned - a.qty_done) if a and a.status in ("accepted", "offered") else 0
        messaging.send(s, m, render("unavailable_ack", name=m.name, days=days), order_id=o.id)
        _withdraw_offers(s, o, m)
        asks.close_all(s, order_id=o.id, kind="checkin", ref_id=a.id if a else None, why="unavailable")
        add_risk(o, {"type": "unavailable", "member_id": m.id, "detail": f"{days} days: {e.get('reason', '')[:80]}",
                     "since": clock.now().isoformat()})
        if left <= 0:
            return done()
        # she keeps what she can still make after she is back (at her usual pace); the rest goes to others now
        wd = common.working_days_left(o, int(st["buffer_days"]))
        back = max(0, wd - days)
        keep = min(left, max(1, a.daily_target) * back) if a.status == "accepted" else 0
        give = left - keep
        if keep:
            a.qty_assigned -= give
            a.daily_target = ceil_div(keep, back)
            messaging.send(s, m, render("unavailable_keep", name=m.name, keep=keep, daily=a.daily_target), order_id=o.id)
        else:
            release_allocation(s, o, a, "unavailable")
        if give:
            offer_pieces(s, o, m, give, reason="unavailable", days=days)
        return done()

    if t == "reply" and e.get("ask_kind") == "realloc_offer":
        pl = plan_get(o)
        pool_id = e.get("ref_id")
        pool = (pl.get("pools") or {}).get(pool_id)
        m = s.get(Member, e["party_id"])
        if not pool or m.id not in pool["pending"]:
            return done()
        qty = int(pool["pending"].pop(m.id))
        if e.get("intent") in ("accept_task", "approve"):
            wd = common.working_days_left(o, int(st["buffer_days"]))
            a = common.allocation_for(s, o.id, m.id)
            if a is None:
                a = Allocation(order_id=o.id, member_id=m.id, qty_assigned=0, qty_done=0, qty_accepted=0, qty_on_time=0,
                               daily_target=0, rework_pending=False, status="accepted", accepted_at=clock.now())
                s.add(a)
            a.qty_assigned += qty
            if a.status in ("done", "declined"):
                a.status = "accepted"
            a.daily_target = ceil_div(max(0, a.qty_assigned - a.qty_done), wd)
            pool["accepted"][m.id] = pool["accepted"].get(m.id, 0) + qty
            messaging.send(s, m, render("realloc_accept_ack", name=m.name, assigned=a.qty_assigned, daily=a.daily_target),
                           order_id=o.id)
        else:
            messaging.send(s, m, render("realloc_decline_ack", name=m.name), order_id=o.id)
            _reoffer(s, o, pool_id, pool, m.id, qty)
        if not pool["pending"]:
            _pool_finished(s, o, pool_id, pool)
        pl["pools"][pool_id] = pool
        plan_set(o, pl)
        if not pool["pending"]:
            from .allocate import maybe_start_production

            maybe_start_production(s, o)
        return done()

    if t == "enter" and e.get("reason") == "deadline_risk":
        catch_up(s, o)
        return done()

    if t == "approval":
        apr = s.get(Approval, e["approval_id"])
        if apr.status == "approved":
            send_extension_to_buyer(s, o, apr)
        else:
            messaging.send(s, leader, render("extension_rejected_leader"), order_id=o.id)
        return done()

    if t == "reply" and e.get("ask_kind") == "extension_buyer":
        apr = s.get(Approval, e.get("ref_id"))
        from datetime import datetime

        nd = datetime.fromisoformat(apr.payload["new_deadline"]) if apr else o.deadline
        if e.get("intent") in ("approve", "accept_quote", "accept_task"):
            o.deadline = nd
            messaging.send(s, common.buyer_of(s, o), render("extension_buyer_ack", new_deadline=hi_date(nd)), order_id=o.id)
            messaging.send(s, leader, render("extension_buyer_ok_leader", new_deadline=hi_date(nd)), order_id=o.id)
            wd = common.working_days_left(o, int(st["buffer_days"]))
            for a in common.allocations(s, o.id, ("accepted",)):
                a.daily_target = ceil_div(max(0, a.qty_assigned - a.qty_done), wd)
        else:
            messaging.send(s, leader, render("extension_buyer_no_leader", deadline=hi_date(o.deadline)), order_id=o.id)
        return done()
    return done()
