from __future__ import annotations

from datetime import datetime, timedelta

from ... import clock, scheduler
from ...db.models import Member, ProgressEvent
from ...domain.money import ceil_div
from ...templates import render
from ..runtime import trace
from ..tools import asks, common, messaging
from ..tools.domain_tools import record_progress
from ._util import EV, ORDER, S, add_risk, done, goto

LOW_CONFIDENCE = 0.8


def _all_done(s, o) -> bool:
    allocs = common.allocations(s, o.id, ("accepted", "done", "offered"))
    total_done = sum(a.qty_done for a in allocs)
    if not allocs:
        return False
    return all(a.qty_done >= a.qty_assigned for a in allocs) and total_done >= (o.qty or 0) - _unplaced(o)


def _unplaced(o) -> int:
    return sum(int(p.get("unplaced", 0)) for p in ((o.plan or {}).get("pools") or {}).values())


def first_checkin(o, hour: int) -> datetime:
    start = o.production_started_at or clock.now()
    t = start.replace(hour=hour, minute=0, second=0, microsecond=0)
    return t if t >= start else t + timedelta(days=1)


def elapsed_checkins(o, hour: int) -> int:
    first = first_checkin(o, hour)
    now = clock.now()
    return 0 if now < first else (now - first).days + 1


def apply_progress(s, o, m: Member, qty: int, *, source: str, message_id=None, confidence: float = 1.0,
                   operator_id=None):
    a = common.allocation_for(s, o.id, m.id)
    if a is None or a.status not in ("accepted", "done"):
        messaging.send(s, m, render("no_active_task", name=m.name), order_id=o.id)
        return done()
    if confidence < LOW_CONFIDENCE and source != "operator":
        messaging.ask(s, m, "confirm_qty", render("confirm_qty", qty=qty), order_id=o.id, ref_id=a.id,
                      payload={"qty": qty, "source": source, "message_id": message_id})
        return done()
    res = record_progress(s, o, a, qty, source, message_id=message_id, operator_id=operator_id)
    m.missed_checkins = 0
    if res.get("added"):
        from .. import autopilot

        autopilot.maybe_send_photo(s, o.id, m)
    asks.close_all(s, order_id=o.id, kind="checkin", ref_id=a.id, why="reported")
    if res.get("duplicate"):
        return done()
    if source == "operator":
        messaging.ask(s, m, "operator_confirm", render("operator_progress_confirm", qty=res["added"]), order_id=o.id,
                      ref_id=a.id, payload={"qty": res["added"], "message_id": message_id})
    elif res["added"] == 0 and qty > 0:
        messaging.send(s, m, render("progress_over", assigned=a.qty_assigned), order_id=o.id)
    elif a.qty_done >= a.qty_assigned and a.qty_assigned > 0:
        messaging.send(s, m, render("progress_done", name=m.name, assigned=a.qty_assigned), order_id=o.id)
    else:
        messaging.send(s, m, render("progress_ack", qty=res["added"], assigned=a.qty_assigned, done=a.qty_done),
                       order_id=o.id)
    if o.stage == "in_production" and _all_done(s, o):
        return goto("dispatch")
    return done()


def evaluate_risk(s, o):
    """Daily: who is >20% behind, and will the order finish before the deadline?"""
    g = common.group_of(s, o)
    st = common.gsettings(g)
    leader = common.leader_of(s, g)
    n = elapsed_checkins(o, int(st["checkin_hour"]))
    behind = []
    today = clock.today().isoformat()
    notified = {(r.get("member_id"), r.get("day")) for r in (o.risks or []) if r.get("type") == "behind"}
    for a in common.allocations(s, o.id, ("accepted",)):
        m = s.get(Member, a.member_id)
        if not common.is_available(m):
            continue
        expected = min(a.qty_assigned, a.daily_target * n)
        if expected <= 0:
            continue
        gap = (expected - a.qty_done) / expected
        if gap > 0.2:
            behind.append(m.name)
            if (m.id, today) not in notified:
                add_risk(o, {"type": "behind", "member_id": m.id, "day": today, "detail": f"{a.qty_done}/{expected}",
                             "since": clock.now().isoformat()})
                messaging.send(s, m, render("behind_nudge", name=m.name, done=a.qty_done, expected=expected), order_id=o.id)
                messaging.send(s, leader, render("behind_leader", name=m.name, pct=round(gap * 100), done=a.qty_done,
                                                 expected=expected), order_id=o.id)
    # projected finish
    remaining = 0
    rate = 0.0
    for a in common.allocations(s, o.id, ("accepted", "offered")):
        m = s.get(Member, a.member_id)
        left = max(0, a.qty_assigned - a.qty_done)
        remaining += left
        if left and common.is_available(m):
            rate += max(a.daily_target, 1)  # the daily target already includes any catch-up
    remaining += _unplaced(o)
    days_left = common.days_left(o)
    days_needed = ceil_div(remaining, int(rate)) if rate >= 1 else (999 if remaining else 0)
    trace("plan", "risk_check", {"checkins_elapsed": n, "remaining": remaining, "rate_per_day": round(rate, 1)},
          {"days_needed": days_needed, "days_left": days_left, "behind": behind})
    if remaining and days_needed > days_left:
        return goto("recover", reason="deadline_risk", extra=days_needed - days_left, remaining=remaining,
                    days_left=days_left)
    return done()


def track(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    st = common.gsettings(g)
    leader = common.leader_of(s, g)
    p = common.product_of(s, o)

    if t == "enter":
        return done()

    if t == "progress":
        m = s.get(Member, e["member_id"])
        return apply_progress(s, o, m, int(e.get("qty") or 0), source=e.get("source", "text"),
                              message_id=e.get("message_id"), confidence=float(e.get("confidence", 1.0)),
                              operator_id=e.get("operator_id"))

    if t == "reply":
        m = s.get(Member, e["party_id"])
        kind, intent = e.get("ask_kind"), e.get("intent")
        if kind == "checkin":
            qty = int(e.get("entities", {}).get("qty") or 0)
            return apply_progress(s, o, m, qty, source=e.get("source", "voice"), message_id=e.get("message_id"),
                                  confidence=float(e.get("confidence", 1.0)))
        if kind == "confirm_qty":
            pending = e.get("ask_payload") or {}
            if intent in ("approve", "accept_task"):
                return apply_progress(s, o, m, int(pending.get("qty", 0)), source=pending.get("source", "voice"),
                                      message_id=pending.get("message_id"), confidence=1.0)
            if intent == "report_progress" and e.get("entities", {}).get("qty") is not None:
                return apply_progress(s, o, m, int(e["entities"]["qty"]), source="voice",
                                      message_id=e.get("message_id"), confidence=1.0)
            a = common.allocation_for(s, o.id, m.id)
            messaging.ask(s, m, "checkin", render("confirm_qty_again"), order_id=o.id, ref_id=a.id if a else None,
                          payload={"daily": a.daily_target if a else 0})
            return done()
        if kind == "operator_confirm":
            if intent in ("reject", "decline_task"):
                a = common.allocation_for(s, o.id, m.id)
                qty = int((e.get("ask_payload") or {}).get("qty", 0))
                if a and qty:
                    a.qty_done = max(0, a.qty_done - qty)
                    a.qty_on_time = max(0, a.qty_on_time - qty)
                    if a.status == "done" and a.qty_done < a.qty_assigned:
                        a.status = "accepted"
                    s.add(ProgressEvent(allocation_id=a.id, order_id=o.id, member_id=m.id, qty=-qty, source="operator_undo",
                                        at=clock.now()))
                messaging.send(s, m, render("operator_progress_undo", qty=qty), order_id=o.id)
            else:
                messaging.send(s, m, render("operator_progress_ok"), order_id=o.id)
            return done()
        return done()

    if t == "material":
        m = s.get(Member, e["member_id"])
        messaging.send(s, leader, render("material_issue_leader", name=m.name, item=e.get("item", "सामान")), order_id=o.id)
        messaging.send(s, m, render("material_issue_ack"), order_id=o.id)
        add_risk(o, {"type": "material", "member_id": m.id, "detail": e.get("item"), "since": clock.now().isoformat()})
        return done()

    if t == "job" and e.get("job_kind") == "checkin":
        if o.stage != "in_production":
            return done()
        for a in common.allocations(s, o.id, ("accepted",)):
            m = s.get(Member, a.member_id)
            left = a.qty_assigned - a.qty_done
            if left <= 0 or not common.is_available(m):
                continue
            messaging.ask(s, m, "checkin", render("checkin", name=m.name, product=common.product_word(p)), order_id=o.id,
                          ref_id=a.id, payload={"daily": min(a.daily_target, left)})
        nxt = common.next_time_at_hour(9)
        scheduler.schedule(s, "checkin_followup", nxt, {"day": clock.today().isoformat()}, order_id=o.id)
        scheduler.schedule(s, "checkin", common.next_time_at_hour(int(st["checkin_hour"])), order_id=o.id)
        return done()

    if t == "job" and e.get("job_kind") == "checkin_followup":
        if o.stage != "in_production":
            return done()
        for ask in asks.open_asks(s, order_id=o.id, kind="checkin"):
            if ask.created_at.date().isoformat() > (e.get("payload") or {}).get("day", "9999"):
                continue
            m = s.get(Member, ask.party_id)
            asks.resolve(ask, {"missed": True})
            if not common.is_available(m):
                continue
            m.missed_checkins += 1
            if m.missed_checkins >= 2:
                messaging.send(s, leader, render("missed_checkins_leader", name=m.name), order_id=o.id)
                add_risk(o, {"type": "silent", "member_id": m.id, "detail": f"{m.missed_checkins} missed",
                             "since": clock.now().isoformat()})
            else:
                a = common.allocation_for(s, o.id, m.id)
                messaging.ask(s, m, "checkin", render("checkin_reminder", name=m.name), order_id=o.id,
                              ref_id=a.id if a else None, payload={"daily": a.daily_target if a else 0})
        return evaluate_risk(s, o)
    return done()
