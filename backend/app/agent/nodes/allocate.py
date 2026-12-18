from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from ... import clock, scheduler
from ...db.models import Allocation, Approval, Ask, Member
from ...domain import allocation as alloc_dom
from ...domain.money import ceil_div
from ...nlu.hindi_numbers import normalize
from ...templates import hi_date, render
from .. import autopilot
from ..runtime import tool, trace
from ..tools import approvals, asks, common, messaging
from ..tools.domain_tools import plan_allocation
from ._util import EV, ORDER, S, done, plan_get, plan_set


def _willing(s, o, m: Member) -> bool:
    a = s.execute(select(Ask).where(Ask.order_id == o.id, Ask.kind == "capacity", Ask.party_id == m.id)
                  .order_by(Ask.created_at.desc())).scalars().first()
    if a is None or not a.answer:
        return True
    return a.answer.get("intent") not in ("decline_task", "reject", "unavailable")


def _lines_text(s, lines) -> str:
    names = {m.id: m.name for m in s.execute(select(Member).where(Member.id.in_([l["member_id"] for l in lines]))).scalars()}
    return ", ".join(f"{names.get(l['member_id'], '?')} {l['qty']}" for l in lines if l["qty"] > 0)


def _member_end(o, st):
    return o.deadline - timedelta(days=int(st["buffer_days"])) if o.deadline else None


def propose(s, o, note_key: str = "split_to_leader"):
    g = common.group_of(s, o)
    st = common.gsettings(g)
    leader = common.leader_of(s, g)
    p = common.product_of(s, o)
    W = alloc_dom.working_days(clock.today(), o.deadline.date(), int(st["buffer_days"]))
    members = []
    for m in common.active_members(s, g.id):
        avail = None
        if m.unavailable_until and m.unavailable_until > clock.now():
            avail = max(0, W - (m.unavailable_until.date() - clock.today()).days)
        members.append({"member_id": m.id, "name": m.name, "daily_capacity": m.daily_capacity,
                        "reliability": m.reliability, "available_days": avail, "willing": _willing(s, o, m)})
    plan = plan_allocation(s, o, members=members, working_days=W, floor=int(st["fairness_floor"]))
    trace("plan", "work_split_plan", {"qty": o.qty, "working_days": W},
          {"feasible": plan["feasible"], "allocated": plan["allocated"], "extra_days": plan["extra_days_needed"]})
    extra = 0
    if not plan["feasible"] and plan["extra_days_needed"]:
        # The buyer's date is too close for the whole order. Never leave pieces unassigned: plan every piece over
        # the days really needed, and ask the buyer for the extra days once work starts.
        extra = int(plan["extra_days_needed"])
        tight = plan
        plan = plan_allocation(s, o, members=members, working_days=W + extra, floor=int(st["fairness_floor"]))
        plan = {**plan, "feasible": False, "extra_days_needed": extra, "unallocated": tight["unallocated"]}
        W = W + extra
        trace("plan", "work_split_replanned", {"qty": o.qty, "working_days": W},
              {"allocated": plan["allocated"], "extra_days_to_ask_buyer": extra})
    for a in common.allocations(s, o.id, ("proposed",)):
        s.delete(a)
    s.flush()
    for l in plan["lines"]:
        if l["qty"] > 0:
            s.add(Allocation(order_id=o.id, member_id=l["member_id"], qty_assigned=l["qty"], daily_target=l["daily_target"],
                             status="proposed"))
    s.flush()
    pl = plan_get(o)
    pl.update({"split": plan, "working_days": W, "needs_extra_days": extra})
    plan_set(o, pl)
    _request_split_approval(s, o, plan["lines"], W, plan, note_key)


def _request_split_approval(s, o, lines, W, plan=None, note_key="split_to_leader"):
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    p = common.product_of(s, o)
    names = {m.id: m.name for m in s.execute(select(Member).where(Member.id.in_([l["member_id"] for l in lines]))).scalars()}
    lines = [{**l, "name": names.get(l["member_id"], "?")} for l in lines if l["qty"] > 0]
    payload = {"lines": lines, "working_days": W}
    warn = ""
    if plan is not None:
        payload.update({"feasible": plan["feasible"], "extra_days_needed": plan["extra_days_needed"],
                        "unallocated": plan["unallocated"]})
        if not plan["feasible"] and plan["extra_days_needed"]:
            warn = render("split_warn", extra=plan["extra_days_needed"])
    apr = approvals.request(s, order_id=o.id, type="split", payload=payload, approvers=[leader.id],
                            quorum={"leader": True, "members": 0})
    text = (render("split_to_leader", qty=o.qty, product=common.product_word(p), days=W, lines=_lines_text(s, lines),
                   warn=warn) if note_key == "split_to_leader" else
            render("split_edited_leader", lines=_lines_text(s, lines)))
    messaging.ask(s, leader, "approval", text, order_id=o.id, ref_id=apr.id)
    o.substage = "awaiting_split_approval"


def _current_lines(s, o):
    return [{"member_id": a.member_id, "qty": a.qty_assigned, "daily_target": a.daily_target}
            for a in common.allocations(s, o.id, ("proposed",))]


def _apply_edit(s, o, new_qty_by_member: dict[str, int]):
    """Leader edits: set the given members' quantities, rebalance the rest so the total stays Q."""
    g = common.group_of(s, o)
    st = common.gsettings(g)
    W = (o.plan or {}).get("working_days") or 1
    allocs = {a.member_id: a for a in common.allocations(s, o.id, ("proposed",))}
    for mid, q in new_qty_by_member.items():
        if mid not in allocs:
            allocs[mid] = Allocation(order_id=o.id, member_id=mid, qty_assigned=0, qty_done=0, qty_accepted=0,
                                     qty_on_time=0, daily_target=0, rework_pending=False, status="proposed")
            s.add(allocs[mid])
        allocs[mid].qty_assigned = max(0, int(q))
    diff = (o.qty or 0) - sum(a.qty_assigned for a in allocs.values())
    others = [a for mid, a in allocs.items() if mid not in new_qty_by_member]
    members = {m.id: m for m in s.execute(select(Member).where(Member.id.in_(list(allocs)))).scalars()}
    if diff > 0 and others:
        cands = [alloc_dom.Candidate(a.member_id, max(0, members[a.member_id].daily_capacity * W - a.qty_assigned),
                                     str(members[a.member_id].reliability)) for a in others]
        r = alloc_dom.reallocate(diff, cands)
        for l in r["lines"]:
            allocs[l["member_id"]].qty_assigned += l["qty"]
    elif diff < 0 and others:
        take = -diff
        for a in sorted(others, key=lambda a: -a.qty_assigned):
            cut = min(take, a.qty_assigned)
            a.qty_assigned -= cut
            take -= cut
            if take == 0:
                break
    for a in allocs.values():
        a.daily_target = ceil_div(a.qty_assigned, W) if a.qty_assigned else 0
    s.flush()
    _request_split_approval(s, o, _current_lines(s, o), W, note_key="split_edited_leader")


@tool("dispatch_tasks")
def dispatch_tasks(s, o) -> dict:
    approvals.require_approved(s, o.id, "split")
    g = common.group_of(s, o)
    st = common.gsettings(g)
    p = common.product_of(s, o)
    end = _member_end(o, st)
    sent = 0
    for a in common.allocations(s, o.id, ("proposed",)):
        if a.qty_assigned <= 0:
            s.delete(a)
            continue
        m = s.get(Member, a.member_id)
        a.status = "offered"
        messaging.ask(s, m, "task_offer", render("task_offer", name=m.name, product=common.product_word(p), qty=a.qty_assigned,
                                                 due=hi_date(end), daily=a.daily_target), order_id=o.id, ref_id=a.id)
        scheduler.schedule(s, "accept_reminder", clock.now() + timedelta(hours=6), {"allocation_id": a.id}, order_id=o.id)
        scheduler.schedule(s, "accept_escalate", clock.now() + timedelta(hours=12), {"allocation_id": a.id}, order_id=o.id)
        sent += 1
    o.substage = "awaiting_accepts"
    return {"task_offers_sent": sent}


def maybe_start_production(s, o) -> bool:
    if o.stage != "allocating" or o.substage not in ("awaiting_accepts",):
        return False
    if common.allocations(s, o.id, ("offered", "proposed")):
        return False
    if not common.allocations(s, o.id, ("accepted", "done")):
        return False
    g = common.group_of(s, o)
    st = common.gsettings(g)
    o.stage, o.substage, o.production_started_at = "in_production", "", clock.now()
    messaging.send(s, common.leader_of(s, g), render("production_started_leader"), order_id=o.id)
    scheduler.schedule(s, "checkin", common.next_time_at_hour(int(st["checkin_hour"])), order_id=o.id)
    extra = int((o.plan or {}).get("needs_extra_days") or 0)
    if extra:
        from .recover import maybe_extension

        maybe_extension(s, o, extra=extra, reason="capacity")
    n = autopilot.schedule_script(s, o.id)
    trace("plan", "production_started", {}, {"checkins_at": f"{st['checkin_hour']}:00 daily", "demo_script_events": n})
    return True


def release_allocation(s, o, a: Allocation, why: str) -> int:
    """Take back the pieces a member will not make; returns how many were freed."""
    freed = max(0, a.qty_assigned - a.qty_done)
    a.qty_assigned = a.qty_done
    if a.qty_done == 0:
        a.status = "declined"
    elif a.status in ("accepted", "offered"):
        a.status = "done"
    scheduler.cancel(s, order_id=o.id, kind="accept_reminder", match={"allocation_id": a.id})
    scheduler.cancel(s, order_id=o.id, kind="accept_escalate", match={"allocation_id": a.id})
    asks.close_all(s, order_id=o.id, kind="task_offer", ref_id=a.id, why=why)
    return freed


def allocate(state):
    from .recover import offer_pieces

    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)

    if t == "enter":
        propose(s, o)
        return done()

    if t == "approval":
        apr = s.get(Approval, e["approval_id"])
        if apr.status == "approved":
            dispatch_tasks(s, o)
        else:
            messaging.send(s, leader, render("split_rejected_leader"), order_id=o.id)
            o.substage = "split_rejected"
        return done()

    if t == "ui" and e.get("action") in ("edit_split", "resubmit_split"):
        if o.stage != "allocating" or o.substage not in ("awaiting_split_approval", "split_rejected"):
            raise ValueError("the split can only be edited before it is approved")
        if e["action"] == "resubmit_split":
            propose(s, o)
        else:
            edits = {l["member_id"]: int(l["qty"]) for l in (e.get("payload") or {}).get("lines", [])}
            _apply_edit(s, o, edits)
        return done()

    if t == "edit_split":
        if o.substage not in ("awaiting_split_approval", "split_rejected"):
            messaging.send(s, leader, render("not_understood"), order_id=o.id)
            return done()
        name = normalize(e.get("member_name", ""))
        target = None
        for a in common.allocations(s, o.id, ("proposed",)):
            m = s.get(Member, a.member_id)
            if name and (normalize(m.name) in name or name in normalize(m.name) or name == normalize(m.name_en)):
                target = a
                break
        if target is None:
            messaging.send(s, leader, render("not_understood"), order_id=o.id)
            return done()
        _apply_edit(s, o, {target.member_id: max(0, target.qty_assigned + int(e.get("delta", 0)))})
        return done()

    if t == "reply" and e.get("ask_kind") == "task_offer":
        a = s.get(Allocation, e.get("ref_id"))
        m = s.get(Member, e["party_id"])
        if a is None or a.status != "offered":
            return done()
        if e.get("intent") in ("accept_task", "approve"):
            a.status, a.accepted_at = "accepted", clock.now()
            scheduler.cancel(s, order_id=o.id, kind="accept_reminder", match={"allocation_id": a.id})
            scheduler.cancel(s, order_id=o.id, kind="accept_escalate", match={"allocation_id": a.id})
            messaging.send(s, m, render("task_accepted_ack", name=m.name), order_id=o.id)
        else:
            freed = release_allocation(s, o, a, "declined")
            messaging.send(s, m, render("task_declined_ack", name=m.name), order_id=o.id)
            messaging.send(s, leader, render("declined_leader", name=m.name, qty=freed), order_id=o.id)
            if freed:
                offer_pieces(s, o, m, freed, reason="declined")
        maybe_start_production(s, o)
        return done()

    if t == "job" and e.get("job_kind") in ("accept_reminder", "accept_escalate"):
        a = s.get(Allocation, (e.get("payload") or {}).get("allocation_id"))
        if a is None or a.status != "offered":
            return done()
        m = s.get(Member, a.member_id)
        if e["job_kind"] == "accept_reminder":
            st = common.gsettings(g)
            messaging.ask(s, m, "task_offer", render("accept_reminder", name=m.name, qty=a.qty_assigned,
                                                     due=hi_date(_member_end(o, st))), order_id=o.id, ref_id=a.id)
        else:
            freed = release_allocation(s, o, a, "no answer in 12h")
            messaging.send(s, leader, render("no_accept_leader", name=m.name, qty=freed), order_id=o.id)
            if freed:
                offer_pieces(s, o, m, freed, reason="no_answer")
            maybe_start_production(s, o)
        return done()
    return done()
