from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from ... import clock, scheduler
from ...config import settings
from ...db.models import Payment
from ...domain.money import fmt_inr
from ...templates import render
from ..tools import common, messaging
from ..tools.payment_tools import create_payment_link
from ._util import EV, ORDER, S, done, goto


def _abs(url: str | None) -> str:
    if not url:
        return ""
    return url if url.startswith("http") else settings.public_base_url.rstrip("/") + url


def _pay_link(b, payment_id: str, link_url: str | None) -> str:
    """The buyer's pay link. On the simulator: the app's own TEST MODE page, paid with one tap. On real WhatsApp:
    the Razorpay TEST link (or the same page when Razorpay is not set up)."""
    from ...channels import whatsapp

    on_whatsapp = (b.channel == "whatsapp") and whatsapp.enabled() and bool(b.phone)
    if on_whatsapp and link_url:
        return link_url
    return f"{settings.public_base_url.rstrip('/')}/pay/{payment_id}"


def collect_payment(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    leader, b, p = common.leader_of(s, g), common.buyer_of(s, o), common.product_of(s, o)

    if t == "enter":
        amount = o.accepted_total * (o.quoted_price_paise or 0)
        link = create_payment_link(s, o, amount_paise=amount)
        messaging.send(s, b, render("invoice_to_buyer", group=g.name, qty=o.accepted_total, product=common.product_word(p),
                                    amount=fmt_inr(amount), invoice=_abs(o.invoice_url),
                                    link=_pay_link(b, link["payment_id"], link["url"])),
                       order_id=o.id, labels=["TEST MODE"], voice=False)
        messaging.send(s, leader, render("dispatched_leader", amount=fmt_inr(amount)), order_id=o.id)
        o.stage, o.substage = "awaiting_payment", ""
        for n in (1, 3, 7):
            scheduler.schedule(s, "payment_reminder", clock.now() + timedelta(days=n),
                               {"n": n, "payment_id": link["payment_id"]}, order_id=o.id)
        return done()

    if t == "job" and e.get("job_kind") == "payment_reminder":
        pay = s.get(Payment, (e.get("payload") or {}).get("payment_id"))
        if pay is None or pay.status == "paid" or o.paid_at:
            return done()
        messaging.send(s, b, render("payment_reminder_buyer", amount=fmt_inr(pay.amount_paise),
                                    link=_pay_link(b, pay.id, pay.link_url)),
                       order_id=o.id, labels=["TEST MODE"], voice=False)
        if int((e.get("payload") or {}).get("n", 0)) >= 7:
            messaging.send(s, leader, render("payment_escalate_leader", amount=fmt_inr(pay.amount_paise)), order_id=o.id)
        return done()

    if t == "payment_paid" or (t == "ui" and e.get("action") == "mark_paid"):
        if o.paid_at or o.stage != "awaiting_payment":
            return done()
        pay = s.get(Payment, e.get("payment_id")) if e.get("payment_id") else None
        if pay is None:
            pay = s.execute(select(Payment).where(Payment.order_id == o.id).order_by(Payment.created_at.desc())).scalars().first()
        if pay is None:
            return done()
        pay.status, pay.paid_at = "paid", clock.now()
        o.paid_at = clock.now()
        scheduler.cancel(s, order_id=o.id, kind="payment_reminder")
        messaging.send(s, b, render("payment_thanks_buyer", amount=fmt_inr(pay.amount_paise)), order_id=o.id,
                       labels=["TEST MODE"])
        messaging.send(s, leader, render("payment_received_leader", amount=fmt_inr(pay.amount_paise)), order_id=o.id)
        return goto("payout", received_paise=pay.amount_paise)
    return done()
