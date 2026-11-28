from __future__ import annotations

from datetime import timedelta

from ... import clock, scheduler
from ...db.models import Member
from ...templates import render
from ..tools import asks, common, messaging
from ._util import EV, ORDER, S, done, goto


def capacity_check(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    st = common.gsettings(g)
    p = common.product_of(s, o)

    if t == "enter":
        for m in common.active_members(s, g.id):
            if not common.is_available(m):
                continue
            messaging.ask(s, m, "capacity", render("capacity_ask", name=m.name, qty=o.qty, product=common.product_word(p)),
                          order_id=o.id, payload={"current": m.daily_capacity})
        scheduler.schedule(s, "capacity_timeout", clock.now() + timedelta(hours=float(st["capacity_wait_hours"])),
                           order_id=o.id)
        o.substage = "capacity_check"
        return done()

    if t == "reply" and e.get("ask_kind") == "capacity":
        m = s.get(Member, e["party_id"])
        qty = int(e.get("entities", {}).get("qty") or 0)
        if e.get("intent") == "report_capacity" and qty > 0:
            m.daily_capacity = min(qty, 500)
            messaging.send(s, m, render("capacity_ack", qty=m.daily_capacity), order_id=o.id)
        if o.substage == "capacity_check" and not asks.open_asks(s, order_id=o.id, kind="capacity"):
            scheduler.cancel(s, order_id=o.id, kind="capacity_timeout")
            return goto("allocate")
        return done()

    if t == "job" and e.get("job_kind") == "capacity_timeout":
        if o.substage != "capacity_check":
            return done()
        asks.close_all(s, order_id=o.id, kind="capacity", why="timeout: last known capacity used")
        return goto("allocate")
    return done()
