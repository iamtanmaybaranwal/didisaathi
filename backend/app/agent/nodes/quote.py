from __future__ import annotations

from ... import clock
from ...db.models import Approval
from ...domain import negotiation as nego_dom
from ...domain import pricing
from ...domain.money import fmt_inr
from ...templates import hi_date, render
from ..runtime import tool
from ..tools import approvals, asks, common, messaging
from ..tools.domain_tools import compute_price
from ._util import EV, ORDER, S, done, goto, plan_get, plan_set


def _nego(o) -> dict:
    return plan_get(o).get("nego") or {}


def _save_nego(o, n: dict) -> None:
    pl = plan_get(o)
    pl["nego"] = n
    plan_set(o, pl)


def _set_price(s, o, price: int) -> None:
    c = compute_price(s, o, price_override_paise=price)
    o.costing, o.quoted_price_paise = c, price


def _offer_to_buyer(s, o, price: int, key: str, **extra) -> None:
    """Send the buyer our current price and wait for her answer."""
    b, p = common.buyer_of(s, o), common.product_of(s, o)
    messaging.ask(s, b, "buyer_quote", render(key, price=fmt_inr(price), total=fmt_inr(price * (o.qty or 0)),
                                              qty=o.qty, product=common.product_word(p), **extra), order_id=o.id)
    o.stage, o.substage = "quoting", "negotiating"


@tool("negotiate_price")
def negotiate(s, o, offer: int | None, *, source: str) -> dict:
    """One round of bargaining with the buyer, within the range the leader approved (fair price down to the floor).
    The numbers are decided in code (domain/negotiation.py); the leader hears every round."""
    g = common.group_of(s, o)
    leader, b = common.leader_of(s, g), common.buyer_of(s, o)
    n = _nego(o)
    ask = int(n.get("ask") or o.quoted_price_paise)
    floor = int(n.get("floor") or ask)
    rounds = n.setdefault("rounds", [])
    if offer is None:
        new = nego_dom.concede(ask, floor)
        if new < ask:
            res = {"action": "counter", "price": new}
            _set_price(s, o, new)
            _offer_to_buyer(s, o, new, "nego_concede_buyer", old=fmt_inr(ask),
                            m=fmt_inr((o.costing or {}).get("material_paise", 0)),
                            l=fmt_inr((o.costing or {}).get("labour_paise", 0)))
            messaging.send(s, leader, render("nego_concede_leader", buyer=b.name, old=fmt_inr(ask), new=fmt_inr(new),
                                             floor=fmt_inr(floor)), order_id=o.id)
        else:
            res = {"action": "hold", "price": floor}
            _offer_to_buyer(s, o, floor, "nego_floor_buyer")
            messaging.send(s, leader, render("nego_floor_leader", buyer=b.name, floor=fmt_inr(floor)), order_id=o.id)
    else:
        res = nego_dom.respond(ask, offer, floor)
        if res["action"] == "accept":
            _set_price(s, o, res["price"])
            rounds.append({"by": "buyer", "offer": offer, "agent": res, "source": source, "at": clock.now().isoformat()})
            _save_nego(o, {**n, "ask": res["price"], "rounds": rounds, "deal": res["price"]})
            return {**res, "confirmed": True}
        if res["action"] == "counter":
            _set_price(s, o, res["price"])
            _offer_to_buyer(s, o, res["price"], "nego_counter_buyer", offer=fmt_inr(offer))
            messaging.send(s, leader, render("nego_counter_leader", buyer=b.name, offer=fmt_inr(offer),
                                             new=fmt_inr(res["price"]), floor=fmt_inr(floor)), order_id=o.id)
        else:
            _set_price(s, o, floor)
            _offer_to_buyer(s, o, floor, "nego_below_floor_buyer", offer=fmt_inr(offer))
            messaging.send(s, leader, render("nego_below_floor_leader", buyer=b.name, offer=fmt_inr(offer),
                                             floor=fmt_inr(floor), loss=render("below_cost")
                                             if offer < (o.costing or {}).get("cost_paise", 0) else ""), order_id=o.id)
    rounds.append({"by": "buyer", "offer": offer, "agent": res, "source": source, "at": clock.now().isoformat()})
    _save_nego(o, {**n, "ask": int(o.quoted_price_paise), "rounds": rounds})
    return res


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
    floor = nego_dom.floor_price(c["cost_paise"], c["price_paise"])
    _save_nego(o, {"ask": c["price_paise"], "floor": floor, "fair": c["price_paise"], "rounds": []})
    apr = approvals.request(s, order_id=o.id, type="quote", payload={"kind": "quote", "costing": c},
                            approvers=[leader.id], quorum={"leader": True, "members": 0})
    loss = render("loss_warning") if c["old_below_cost"] else ""
    text = render("quote_to_leader", buyer=b.name, qty=o.qty, product=common.product_word(p),
                  m=fmt_inr(c["material_paise"]), l=fmt_inr(c["labour_paise"]), o=fmt_inr(c["overhead_paise"]),
                  price=fmt_inr(c["price_paise"]), old=fmt_inr(c["old_price_paise"] or 0), loss=loss,
                  floor=fmt_inr(floor))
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

    if t in ("reply", "buyer_says") and (e.get("ask_kind") == "buyer_quote" or t == "buyer_says"):
        if o.stage != "quoting" or o.substage not in ("awaiting_buyer", "negotiating"):
            return done()
        intent = e.get("intent")
        if intent in ("accept_quote", "approve"):
            return _confirm(s, o)
        if intent == "cancel_order":
            asks.close_all(s, order_id=o.id, kind="buyer_quote", why="buyer cancelled")
            messaging.send(s, b, render("buyer_declined_ack"), order_id=o.id)
            messaging.send(s, leader, render("buyer_declined_leader", buyer=b.name), order_id=o.id)
            o.stage, o.substage = "cancelled", "buyer_declined"
            return done()
        price = (e.get("entities") or {}).get("price_rupees")
        if intent == "counter_offer" and price:
            res = negotiate(s, o, int(round(float(price) * 100)), source=e.get("source", "text"))
            return _confirm(s, o) if res.get("confirmed") else done()
        if intent in ("reject", "decline_task", "counter_offer"):
            # "too costly" / "no": bargain, never just close the deal
            negotiate(s, o, None, source=e.get("source", "text"))
            return done()
        send_quote_to_buyer(s, o)
        return done()

    if t == "leader_price":
        # the leader names a price herself (it may be below the agent's floor: her decision)
        price = int(e["price_paise"])
        n = _nego(o)
        if o.substage == "awaiting_quote_approval":
            _request_quote_approval(s, o, price)
            return done()
        if o.stage != "quoting":
            return done()
        _set_price(s, o, price)
        _save_nego(o, {**n, "ask": price, "floor": min(int(n.get("floor") or price), price),
                       "rounds": [*n.get("rounds", []), {"by": "leader", "price": price, "at": clock.now().isoformat()}]})
        _offer_to_buyer(s, o, price, "nego_leader_price_buyer")
        messaging.send(s, leader, render("nego_leader_price_ack", buyer=b.name, price=fmt_inr(price)), order_id=o.id)
        return done()
    return done()
