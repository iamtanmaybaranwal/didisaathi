from __future__ import annotations

from ... import clock
from ...db.models import Approval
from ...domain import pricing
from ...domain.money import fmt_inr
from ...templates import hi_date, render
from ..runtime import tool
from ..tools import approvals, asks, common, messaging
from ..tools.domain_tools import compute_price
from ._util import EV, ORDER, S, done, goto


@tool("send_quote_to_buyer")
def send_quote_to_buyer(s, o) -> dict:
    approvals.require_approved(s, o.id, "quote")
    b, g, p = common.buyer_of(s, o), common.group_of(s, o), common.product_of(s, o)
    a = messaging.ask(s, b, "buyer_quote", render(
        "quote_to_buyer", group=g.name, qty=o.qty, product=common.product_word(p), price=fmt_inr(o.quoted_price_paise),
        total=fmt_inr(o.quoted_price_paise * o.qty), deadline=hi_date(o.deadline)), order_id=o.id)
    return {"ask_id": a.id, "price_paise": o.quoted_price_paise}


def _request_quote_approval(s, o, price_override=None):
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    b, p = common.buyer_of(s, o), common.product_of(s, o)
    c = compute_price(s, o, price_override_paise=price_override)
    o.costing = c
    o.quoted_price_paise = c["price_paise"]
    apr = approvals.request(s, order_id=o.id, type="quote", payload={"kind": "quote", "costing": c},
                            approvers=[leader.id], quorum={"leader": True, "members": 0})
    loss = render("loss_warning") if c["old_below_cost"] else ""
    text = render("quote_to_leader", buyer=b.name, qty=o.qty, product=common.product_word(p),
                  m=fmt_inr(c["material_paise"]), l=fmt_inr(c["labour_paise"]), o=fmt_inr(c["overhead_paise"]),
                  price=fmt_inr(c["price_paise"]), old=fmt_inr(c["old_price_paise"] or 0), loss=loss)
    messaging.ask(s, leader, "approval", text, order_id=o.id, ref_id=apr.id)
    o.stage, o.substage = "quoting", "awaiting_quote_approval"


def _confirm(s, o):
    g = common.group_of(s, o)
    leader, b, p = common.leader_of(s, g), common.buyer_of(s, o), common.product_of(s, o)
    asks.close_all(s, order_id=o.id, kind="buyer_quote", why="confirmed")
    o.stage, o.substage, o.confirmed_at = "allocating", "capacity_check", clock.now()
    messaging.send(s, b, render("buyer_confirmed", qty=o.qty, product=common.product_word(p),
                                price=fmt_inr(o.quoted_price_paise)), order_id=o.id)
    messaging.send(s, leader, render("buyer_accepted_leader", buyer=b.name, price=fmt_inr(o.quoted_price_paise)),
                   order_id=o.id)
    return goto("capacity_check")


def quote(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    leader, b = common.leader_of(s, g), common.buyer_of(s, o)

    if t == "enter" or (t == "ui" and e.get("action") == "requote"):
        if o.stage not in ("quoting", "intake", "cancelled") and t != "enter":
            return done()
        override = (e.get("payload") or {}).get("price_paise") if t == "ui" else None
        _request_quote_approval(s, o, int(override) if override else None)
        return done()

    if t == "approval":
        apr = s.get(Approval, e["approval_id"])
        kind = (apr.payload or {}).get("kind")
        if apr.status == "approved":
            if kind == "counter":
                c = compute_price(s, o, price_override_paise=apr.payload["offer_paise"])
                o.costing, o.quoted_price_paise = c, c["price_paise"]
                return _confirm(s, o)
            send_quote_to_buyer(s, o)
            o.substage = "awaiting_buyer"
            return done()
        if kind == "counter":
            messaging.ask(s, b, "buyer_quote", render("counter_rejected_buyer", price=fmt_inr(o.quoted_price_paise)),
                          order_id=o.id)
            o.substage = "awaiting_buyer"
            return done()
        messaging.send(s, leader, render("quote_rejected_leader"), order_id=o.id)
        o.substage = "quote_rejected"
        return done()

    if t == "reply" and e.get("ask_kind") == "buyer_quote":
        intent = e.get("intent")
        if intent in ("accept_quote", "approve"):
            return _confirm(s, o)
        if intent == "counter_offer" and e.get("entities", {}).get("price_rupees"):
            offer = int(round(float(e["entities"]["price_rupees"]) * 100))
            cost = (o.costing or {}).get("cost_paise", 0)
            margin = pricing.margin_at(offer, cost)
            apr = approvals.request(s, order_id=o.id, type="quote",
                                    payload={"kind": "counter", "offer_paise": offer, "margin_pct": margin,
                                             "cost_paise": cost, "costing": o.costing},
                                    approvers=[leader.id], quorum={"leader": True, "members": 0})
            below = render("below_cost") if offer < cost else ""
            messaging.ask(s, leader, "approval", render("counter_to_leader", buyer=b.name, offer=fmt_inr(offer),
                                                         margin=margin, below=below), order_id=o.id, ref_id=apr.id)
            o.substage = "awaiting_counter_approval"
            return done()
        if intent in ("reject", "decline_task"):
            messaging.send(s, b, render("buyer_declined_ack"), order_id=o.id)
            messaging.send(s, leader, render("buyer_declined_leader", buyer=b.name), order_id=o.id)
            o.stage, o.substage = "cancelled", "buyer_declined"
            return done()
        send_quote_to_buyer(s, o)
        return done()
    return done()
