from __future__ import annotations

from ... import clock
from ...docs.invoice import create_invoice
from ...templates import render
from ..tools import asks, common, messaging
from ._util import EV, ORDER, S, done, goto


def _finalize(s, o, overrides: dict[str, int] | None = None):
    overrides = overrides or {}
    total = 0
    for a in common.allocations(s, o.id, ("accepted", "done")):
        q = int(overrides.get(a.id, a.qty_done))
        a.qty_accepted = max(0, min(q, a.qty_done))
        total += a.qty_accepted
    if total <= 0:
        raise ValueError("no accepted pieces to dispatch")
    o.accepted_total = total
    o.dispatched_at = clock.now()
    o.stage, o.substage = "dispatch", "dispatched"
    asks.close_all(s, order_id=o.id, kind="dispatch_confirm", why="dispatched")
    asks.close_all(s, order_id=o.id, kind="checkin", why="dispatched")
    o.invoice_url = create_invoice(s, o)
    return goto("collect_payment")


def dispatch(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)

    if t == "enter":
        if o.substage == "awaiting_dispatch_confirm":
            return done()
        allocs = common.allocations(s, o.id, ("accepted", "done"))
        accepted = sum(a.qty_done for a in allocs)
        rework_n = sum(1 for a in allocs if a.rework_pending)
        note = render("dispatch_rework_note", n=rework_n) if rework_n else ""
        o.stage, o.substage = "dispatch", "awaiting_dispatch_confirm"
        messaging.ask(s, leader, "dispatch_confirm", render("dispatch_ask_leader", qty=o.qty, accepted=accepted, rework=note),
                      order_id=o.id)
        return done()

    if t == "reply" and e.get("ask_kind") == "dispatch_confirm":
        if e.get("intent") in ("approve", "accept_task"):
            return _finalize(s, o)
        return done()

    if t == "ui" and e.get("action") == "mark_dispatched":
        if o.stage not in ("in_production", "dispatch"):
            raise ValueError("order is not in production")
        overrides = {k: int(v) for k, v in ((e.get("payload") or {}).get("accepted") or {}).items()}
        return _finalize(s, o, overrides)
    return done()
