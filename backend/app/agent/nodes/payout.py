from __future__ import annotations

from sqlalchemy import select

from ... import clock
from ...db.models import Approval, Member, Payment, PayoutLine
from ...domain.money import fmt_inr
from ...templates import render
from ..runtime import tool
from ..tools import approvals, asks, common, messaging
from ..tools.domain_tools import compute_payout, send_payout
from ._util import EV, ORDER, S, done, goto, plan_get, plan_set


def _received(s, o) -> int:
    pay = s.execute(select(Payment).where(Payment.order_id == o.id, Payment.status == "paid")
                    .order_by(Payment.paid_at.desc())).scalars().first()
    return pay.amount_paise if pay else 0


def _request(s, o):
    g = common.group_of(s, o)
    st = common.gsettings(g)
    leader = common.leader_of(s, g)
    res = compute_payout(s, o, received_paise=_received(s, o))
    pl = plan_get(o)
    pl["payout"] = res
    plan_set(o, pl)
    approvers = [leader.id] + [l["member_id"] for l in res["lines"] if l["member_id"] != leader.id and l["pieces"] > 0]
    apr = approvals.request(s, order_id=o.id, type="payout", payload=res, approvers=approvers,
                            quorum={"leader": True, "members": int(st["payout_quorum_members"])})
    lines_text = ", ".join(f"{l['name']} {fmt_inr(l['amount_paise'])}" for l in res["lines"])
    messaging.ask(s, leader, "approval", render("payout_to_leader", P=fmt_inr(res["P"]), M=fmt_inr(res["M"]),
                                                E=fmt_inr(res["E"]), F=fmt_inr(res["F"]), L=fmt_inr(res["L"]),
                                                lines=lines_text), order_id=o.id, ref_id=apr.id)
    for l in res["lines"]:
        if l["member_id"] == leader.id or l["pieces"] <= 0:
            continue
        m = s.get(Member, l["member_id"])
        messaging.ask(s, m, "approval", render("payout_to_member", P=fmt_inr(res["P"]), L=fmt_inr(res["L"]),
                                               amount=fmt_inr(l["amount_paise"]), n=l["pieces"]),
                      order_id=o.id, ref_id=apr.id)
    o.stage, o.substage = "payout", "awaiting_payout_approval"


@tool("run_payouts")
def run_payouts(s, o) -> dict:
    apr = approvals.require_approved(s, o.id, "payout")
    res = apr.payload
    g = common.group_of(s, o)
    txns = {}
    for l in res["lines"]:
        m = s.get(Member, l["member_id"])
        r = send_payout(s, o, m, amount_paise=l["amount_paise"], pieces=l["pieces"])
        txns[m.name] = r["txn_ref"]
    if not s.execute(select(PayoutLine).where(PayoutLine.order_id == o.id, PayoutLine.kind == "fund")).scalars().first():
        for kind, key in (("material", "M"), ("expense", "E"), ("fund", "F")):
            s.add(PayoutLine(order_id=o.id, member_id=None, kind=kind, amount_paise=int(res[key]), simulated=True,
                             paid_at=clock.now(), txn_ref=f"LEDGER-{kind.upper()}"))
        g.group_fund_paise = (g.group_fund_paise or 0) + int(res["F"])
    for l in res["lines"]:
        m = s.get(Member, l["member_id"])
        messaging.send(s, m, render("statement", name=m.name, n=l["pieces"], amount=fmt_inr(l["amount_paise"])),
                       order_id=o.id, labels=["SIMULATED PAYOUT"])
    asks.close_all(s, order_id=o.id, kind="approval", ref_id=apr.id, why="payout approved")
    return {"payouts": len(txns), "txns": txns}


def payout(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)

    if t == "enter" or (t == "ui" and e.get("action") == "recompute_payout"):
        if t == "ui" and o.stage != "payout":
            raise ValueError("order is not waiting for payout")
        _request(s, o)
        return done()

    if t == "approval":
        apr = s.get(Approval, e["approval_id"])
        if apr.status == "approved":
            run_payouts(s, o)
            return goto("close")
        asks.close_all(s, order_id=o.id, kind="approval", ref_id=apr.id, why="payout rejected")
        messaging.send(s, leader, render("payout_rejected_leader"), order_id=o.id)
        o.substage = "payout_rejected"
        return done()

    if t == "ui" and e.get("action") == "run_payouts":
        if o.stage != "payout":
            raise ValueError("order is not waiting for payout")
        run_payouts(s, o)
        return goto("close")
    return done()
