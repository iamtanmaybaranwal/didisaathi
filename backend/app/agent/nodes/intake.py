from __future__ import annotations

from ...templates import hi_date, join_hi, render
from ..tools import common, messaging
from ..tools.domain_tools import extract_order_spec
from ._util import EV, ORDER, S, done, goto


def intake(state):
    s, o, e = S(), ORDER(state), EV(state)
    b = common.buyer_of(s, o)
    text = (e.get("text") or "").strip()
    if text:
        o.raw_request = (f"{o.raw_request}\n{text}" if o.raw_request else text)[:4000]
        extract_order_spec(s, o, text)
    missing = []
    if not o.product_id:
        missing.append("कौन-सा सामान")
    if not o.qty:
        missing.append("कितने पीस")
    if not o.deadline:
        missing.append("कब तक चाहिए")
    if missing:
        o.stage, o.substage = "intake", "awaiting_details"
        messaging.ask(s, b, "order_details", render("ask_missing", missing=join_hi(missing)), order_id=o.id)
        return done()
    o.original_deadline = o.original_deadline or o.deadline
    p = common.product_of(s, o)
    messaging.send(s, b, render("order_received_buyer", qty=o.qty, product=common.product_word(p),
                                deadline=hi_date(o.deadline)), order_id=o.id)
    o.stage, o.substage = "quoting", ""
    return goto("quote")
