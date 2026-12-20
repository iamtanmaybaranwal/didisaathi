"""Inbound pipeline: identify sender -> speech-to-text -> intent -> route to the order's graph
(or answer directly for statements and status questions)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, clock
from ..config import settings
from ..db.models import Ask, Buyer, Group, Member, Message, Order
from ..domain.money import fmt_inr
from ..nlu import intents
from ..templates import hi_date, render
from ..voice import stt
from . import graph
from .runtime import set_order, trace
from .tools import approvals, asks, common, messaging, statement

FITS = {
    "approval": {"approve", "reject", "accept_task", "decline_task", "accept_quote"},
    "task_offer": {"accept_task", "decline_task", "approve", "reject"},
    "realloc_offer": {"accept_task", "decline_task", "approve", "reject"},
    "capacity": {"report_capacity", "decline_task", "reject", "unavailable"},
    "checkin": {"report_progress"},
    "confirm_qty": {"approve", "reject", "report_progress"},
    "operator_confirm": {"approve", "reject"},
    "qc_decision": {"approve", "reject", "rate"},
    "rate_member": {"rate", "approve"},
    "dispatch_confirm": {"approve", "reject"},
    "buyer_quote": {"accept_quote", "counter_offer", "reject", "approve", "cancel_order"},
    "extension_buyer": {"approve", "reject", "accept_quote"},
    "order_details": {"place_order", "other", "approve"},
    "consent": {"approve", "reject"},
}
NUMERIC_KINDS = {"checkin", "capacity", "confirm_qty"}


def identify(s: Session, m: Message) -> Member | Buyer | None:
    if m.member_id:
        return s.get(Member, m.member_id)
    if m.buyer_id:
        return s.get(Buyer, m.buyer_id)
    if m.phone:
        mem = s.execute(select(Member).where(Member.phone == m.phone, Member.left_at.is_(None))).scalars().first()
        if mem:
            m.member_id, m.party_type = mem.id, "member"
            return mem
        b = s.execute(select(Buyer).where(Buyer.phone == m.phone)).scalars().first()
        if b is None:
            b = Buyer(name=f"ख़रीदार {m.phone[-4:]}", phone=m.phone, type="new", channel=m.channel)
            s.add(b)
            s.flush()
        m.buyer_id, m.party_type = b.id, "buyer"
        return b
    return None


def _button(s: Session, party, button_id: str | None) -> tuple[Ask | None, dict | None]:
    """'ask:<id>:yes|no|num:<n>' -> (ask, parsed result)."""
    if not button_id:
        return None, None
    if button_id == "statement":
        return None, {"intent": "ask_statement", "entities": {}, "confidence": 1.0, "source": "button"}
    parts = button_id.split(":")
    if len(parts) >= 3 and parts[0] == "ask":
        a = s.get(Ask, parts[1])
        if a is None or a.party_id != party.id:
            return None, None
        from ..nlu.rules import AFFIRM_BY_CONTEXT, DENY_BY_CONTEXT

        if parts[2] == "yes":
            intent = AFFIRM_BY_CONTEXT.get(a.kind, "approve")
            return a, {"intent": intent, "entities": {}, "confidence": 1.0, "source": "button"}
        if parts[2] == "no":
            intent = DENY_BY_CONTEXT.get(a.kind, "reject")
            if a.kind == "capacity":
                intent = "decline_task"
            return a, {"intent": intent, "entities": {}, "confidence": 1.0, "source": "button"}
        if parts[2] == "num" and len(parts) >= 4 and a.kind in ("qc_decision", "rate_member"):
            return a, {"intent": "rate", "entities": {"stars": int(parts[3])}, "confidence": 1.0, "source": "button"}
        if parts[2] == "num" and len(parts) >= 4:
            qty = int(parts[3])
            intent = "report_capacity" if a.kind == "capacity" else "report_progress"
            return a, {"intent": intent, "entities": {"qty": qty}, "confidence": 1.0, "source": "button"}
    return None, None


def _last_question_text(s: Session, a: Ask | None) -> str | None:
    if a is None:
        return None
    m = s.execute(select(Message).where(Message.ask_id == a.id).order_by(Message.at.desc())).scalars().first()
    return m.text if m else None


def handle(s: Session, message_id: str) -> None:
    m = s.get(Message, message_id)
    if m is None or m.status == "processed":
        return
    party = identify(s, m)
    key = f"{m.party_type}:{party.id}" if party else "unknown"
    if party is None:
        m.status = "processed"
        return
    role = "buyer" if isinstance(party, Buyer) else ("leader" if party.role == "leader" else "member")

    # 0. WhatsApp media is downloaded here (in the worker), not in the webhook, so Meta gets a fast 200
    wa_media = (m.entities or {}).get("wa_media_id")
    if wa_media and not (m.audio_url or m.image_url):
        try:
            from ..channels import whatsapp

            data, mime = whatsapp.download_media(wa_media)
            kind = "image" if mime.startswith("image") else "audio"
            ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(mime.split(";")[0], ".ogg")
            d = settings.media_dir / "inbound"
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{m.id}{ext}"
            p.write_bytes(data)
            url = f"/media/inbound/{p.name}"
            if kind == "image":
                m.image_url = url
            else:
                m.audio_url = url
            m.entities = {**(m.entities or {}), "mime": mime}
        except Exception as e:  # noqa: BLE001
            trace("fallback", "whatsapp_media_download", {"message": m.id}, {"error": str(e)[:200]}, status="fallback")

    # 1. speech-to-text
    if m.audio_url and not m.transcript:
        path = settings.media_dir / m.audio_url.removeprefix("/media/")
        try:
            text, provider, errs = stt.transcribe(path.read_bytes(), (m.entities or {}).get("mime", "audio/ogg"),
                                                  getattr(party, "language", None))
            m.transcript = text
            trace("tool", "speech_to_text", {"message": m.id, "provider": provider}, {"transcript": text,
                                                                                       "fallback_errors": errs})
        except Exception as e:  # noqa: BLE001
            bt = (m.entities or {}).get("browser_transcript")
            if bt:
                m.transcript = bt
                trace("fallback", "speech_to_text", {"message": m.id}, {"error": str(e)[:200],
                                                                        "fallback": "browser speech recognition",
                                                                        "transcript": bt}, status="fallback")
            else:
                trace("fallback", "speech_to_text", {"message": m.id}, {"error": str(e)[:200],
                                                                        "fallback": "ask again with buttons"},
                      status="fallback")
                pend = asks.latest_open(s, m.party_type, party.id)
                messaging.send(s, party, render("voice_failed"), order_id=pend.order_id if pend else None,
                               buttons=messaging.buttons_for(party, pend))
                m.status = "processed"
                return
    text = (m.transcript or m.text or "").strip()
    lang = getattr(party, "language", None)
    if lang and lang != "hi" and text and not (m.entities or {}).get("button_id"):
        from .. import i18n

        hi = i18n.to_hindi(text, lang)
        if hi:
            m.entities = {**(m.entities or {}), "hi_text_in": hi}
            text = hi

    # 2. intent
    pend = asks.latest_open(s, m.party_type, party.id)
    reply_to = (m.entities or {}).get("reply_to_ask")
    if reply_to:
        target = s.get(Ask, reply_to)
        if target is not None and target.party_id == party.id and target.resolved_at is None:
            pend = target
    btn_ask, parsed = _button(s, party, (m.entities or {}).get("button_id"))
    if parsed is None and m.image_url:
        parsed = {"intent": "qc_photo", "entities": {}, "confidence": 1.0, "source": "image"}
    if parsed is None:
        parsed = intents.parse(text, role=role, context=pend.kind if pend else None,
                               pending_question=_last_question_text(s, pend))
    ask = btn_ask or pend
    m.intent = parsed["intent"]
    m.entities = {**(m.entities or {}), **parsed.get("entities", {}), "nlu_source": parsed.get("source"),
                  "confidence": parsed.get("confidence")}
    m.status = "processed"
    audit.append(s, actor=role if role != "buyer" else "buyer", actor_id=party.id, action="message.received",
                 entity="message", entity_id=m.id, data={"channel": m.channel, "text": text[:500], "intent": m.intent,
                                                         "entities": parsed.get("entities", {})})
    trace("event", "inbound_message", {"from": party.name, "role": role, "channel": m.channel, "text": text,
                                       "pending": ask.kind if ask else None},
          {"intent": m.intent, "entities": parsed.get("entities"), "confidence": parsed.get("confidence"),
           "nlu": parsed.get("source")}, order_id=ask.order_id if ask else None)
    messaging.publish_inbound(m, key)
    route(s, m, party, role, parsed, ask, text)


def _reply_event(m: Message, a: Ask, parsed: dict, text: str, party) -> dict:
    return {"type": "reply", "ask_id": a.id, "ask_kind": a.kind, "ref_id": a.ref_id, "ask_payload": a.payload or {},
            "intent": parsed["intent"], "entities": parsed.get("entities", {}),
            "confidence": parsed.get("confidence", 1.0), "party_type": m.party_type, "party_id": party.id,
            "message_id": m.id, "text": text, "source": "voice" if m.audio_url else parsed.get("source", "text")}


def route(s: Session, m: Message, party, role: str, parsed: dict, ask: Ask | None, text: str) -> None:
    intent = parsed["intent"]
    ents = parsed.get("entities", {})

    if intent == "ask_statement" and isinstance(party, Member):
        messaging.send(s, party, statement.statement_text(s, party))
        return

    # an answer to the question we are waiting on
    if ask is not None and intent in FITS.get(ask.kind, set()):
        if ask.kind == "consent":
            asks.resolve(ask, {"intent": intent})
            if intent == "approve":
                party.consent_at = clock.now()
                messaging.send(s, party, render("consent_ok", name=party.name))
            return
        if ask.kind == "rate_member":
            asks.resolve(ask, {"intent": intent, "entities": ents})
            from .tools import rating as rating_tool

            rating_tool.on_leader_rating(s, ask, ents.get("stars"), via=m.channel)
            return
        if ask.kind == "approval":
            asks.resolve(ask, {"intent": intent})
            cast_vote(s, ask.ref_id, party, "yes" if intent in ("approve", "accept_task", "accept_quote") else "no",
                      via=m.channel)
            reprompt_older(s, party, ask)
            return
        asks.resolve(ask, {"intent": intent, "entities": ents, "message_id": m.id})
        if ask.order_id:
            m.order_id = ask.order_id
            graph.run(ask.order_id, _reply_event(m, ask, parsed, text, party))
        reprompt_older(s, party, ask)
        return

    if isinstance(party, Buyer):
        return route_buyer(s, m, party, parsed, ask, text)

    member: Member = party
    order = common.active_order_for_member(s, member.id)
    if intent == "unavailable":
        if order:
            m.order_id = order.id
            graph.run(order.id, {"type": "unavailable", "member_id": member.id, "days": ents.get("days", 1),
                                 "reason": ents.get("reason", text)})
        else:
            from datetime import timedelta

            member.unavailable_until = clock.now() + timedelta(days=int(ents.get("days", 1)))
            messaging.send(s, member, render("unavailable_ack", name=member.name, days=int(ents.get("days", 1))))
        return
    if intent == "report_progress" and ents.get("qty") is not None:
        if order:
            m.order_id = order.id
            graph.run(order.id, {"type": "progress", "member_id": member.id, "qty": int(ents["qty"]),
                                 "source": "voice" if m.audio_url else "text", "message_id": m.id,
                                 "confidence": parsed.get("confidence", 1.0)})
        else:
            messaging.send(s, member, render("no_active_task", name=member.name))
        return
    if intent == "qc_photo":
        o = order or _latest_order_with_member(s, member.id)
        if o:
            m.order_id = o.id
            graph.run(o.id, {"type": "qc_photo", "member_id": member.id, "photo_url": m.image_url, "message_id": m.id})
        else:
            _forward(s, member, "(फ़ोटो)")
        return
    if intent == "material_issue":
        if order:
            graph.run(order.id, {"type": "material", "member_id": member.id, "item": ents.get("item", "सामान")})
        else:
            _forward(s, member, text)
        return

    if role == "leader":
        if intent == "set_price" and ents.get("price_rupees"):
            o = _live_order(s, member.group_id, stages=("quoting",))
            if o:
                m.order_id = o.id
                graph.run(o.id, {"type": "leader_price", "price_paise": int(round(float(ents["price_rupees"]) * 100))})
                return
        if intent == "ask_status":
            messaging.send(s, member, leader_status(s, member))
            return
        if intent == "edit_split":
            o = _order_awaiting_split(s, member.group_id)
            if o:
                graph.run(o.id, {"type": "edit_split", "member_name": ents.get("member_name", ""),
                                 "delta": ents.get("delta", 0)})
                return
        o = _live_order(s, member.group_id)
        if text and o is not None and intent in ("other", "set_price", "approve", "reject"):
            # the leader talks to the buyer through the agent (her words, passed on as they are)
            b = s.get(Buyer, o.buyer_id)
            m.order_id = o.id
            messaging.send(s, b, render("relay_to_buyer", text=text[:400]), order_id=o.id)
            messaging.send(s, member, render("relay_sent"), order_id=o.id, buttons=messaging.buttons_for(member, ask))
            trace("message", "relay leader → buyer", {"text": text[:200]}, {}, order_id=o.id)
            return
        messaging.send(s, member, render("not_understood"), buttons=messaging.buttons_for(member, ask))
        return

    if intent in ("other",) and text:
        _forward(s, member, text)
        return
    messaging.send(s, member, render("not_understood"), buttons=messaging.buttons_for(member, ask))


REPROMPT_KINDS = {"task_offer", "realloc_offer", "approval", "qc_decision", "dispatch_confirm", "buyer_quote",
                  "extension_buyer", "confirm_qty", "operator_confirm"}


def reprompt_older(s: Session, party, answered: Ask) -> None:
    """One question at a time: if an older yes/no question is still open, ask it again so a
    single 'हाँ' never silently answers the wrong thing."""
    ptype = "member" if isinstance(party, Member) else "buyer"
    newer = s.execute(select(Ask).where(Ask.party_type == ptype, Ask.party_id == party.id, Ask.resolved_at.is_(None),
                                        Ask.created_at > answered.created_at)).scalars().first()
    if newer is not None:
        return
    older = s.execute(select(Ask).where(Ask.party_type == ptype, Ask.party_id == party.id, Ask.resolved_at.is_(None),
                                        Ask.kind.in_(REPROMPT_KINDS), Ask.created_at <= answered.created_at)
                      .order_by(Ask.created_at.desc())).scalars().first()
    if older is None:
        return
    last = s.execute(select(Message).where(Message.ask_id == older.id).order_by(Message.at.desc())).scalars().first()
    if last is None:
        return
    messaging.ask(s, party, older.kind, last.text, order_id=older.order_id, ref_id=older.ref_id,
                  payload=older.payload or {}, labels=["फिर से पूछा"], image_url=last.image_url)


def _forward(s: Session, member: Member, text: str) -> None:
    g = s.get(Group, member.group_id)
    leader = common.leader_of(s, g)
    if leader.id != member.id:
        messaging.send(s, leader, render("forward_to_leader", name=member.name, text=text[:300]))
    messaging.send(s, member, render("forwarded_ack"))


def _live_order(s: Session, group_id: str, stages: tuple[str, ...] | None = None) -> Order | None:
    """The group's most recent order that is still going (optionally only in these stages)."""
    q = select(Order).where(Order.group_id == group_id, Order.stage.notin_(("closed", "cancelled", "intake")),
                            Order.is_demo_history.is_(False), Order.buyer_id.is_not(None))
    if stages:
        q = q.where(Order.stage.in_(stages))
    return s.execute(q.order_by(Order.created_at.desc())).scalars().first()


def _latest_order_with_member(s: Session, member_id: str) -> Order | None:
    from ..db.models import Allocation

    return s.execute(select(Order).join(Allocation, Allocation.order_id == Order.id)
                     .where(Allocation.member_id == member_id, Order.stage.notin_(("closed", "cancelled")))
                     .order_by(Order.created_at.desc())).scalars().first()


def _order_awaiting_split(s: Session, group_id: str) -> Order | None:
    return s.execute(select(Order).where(Order.group_id == group_id, Order.substage.in_(
        ("awaiting_split_approval", "split_rejected"))).order_by(Order.created_at.desc())).scalars().first()


def leader_status(s: Session, leader: Member) -> str:
    orders = common.open_orders(s, leader.group_id)
    if not orders:
        return render("status_leader_none")
    o = orders[0]
    allocs = common.allocations(s, o.id, ("accepted", "done", "offered"))
    done_n = sum(a.qty_done for a in allocs)
    pct = round(100 * done_n / o.qty) if o.qty else 0
    behind = {r.get("member_id") for r in (o.risks or []) if r.get("type") in ("behind", "silent")}
    risk = render("risk_some", n=len(behind)) if behind else render("risk_ok")
    return render("status_leader", product=common.product_word(common.product_of(s, o)), done=done_n, qty=o.qty or 0,
                  pct=pct, risk=risk)


def route_buyer(s: Session, m: Message, b: Buyer, parsed: dict, ask: Ask | None, text: str) -> None:
    intent = parsed["intent"]
    g = s.execute(select(Group).order_by(Group.created_at)).scalars().first()
    active = s.execute(select(Order).where(Order.buyer_id == b.id, Order.stage.notin_(("closed", "cancelled")),
                                           Order.is_demo_history.is_(False))
                       .order_by(Order.created_at.desc())).scalars().first()
    if intent == "ask_status":
        if active and active.qty:
            done_n = sum(a.qty_done for a in common.allocations(s, active.id, ("accepted", "done")))
            messaging.send(s, b, render("status_buyer", qty=active.qty, product=common.product_word(
                common.product_of(s, active)), pct=round(100 * done_n / active.qty), deadline=hi_date(active.deadline)),
                order_id=active.id)
        else:
            messaging.send(s, b, render("no_order_buyer"))
        return
    if intent == "confirm_delivery":
        messaging.send(s, b, render("delivery_thanks_buyer"), order_id=active.id if active else None)
        return
    if intent == "place_order" or (active is None and any(ch.isdigit() for ch in text)):
        if active and active.stage == "intake":
            m.order_id = active.id
            graph.run(active.id, {"type": "start", "text": text, "message_id": m.id})
            return
        o = Order(group_id=g.id, buyer_id=b.id, stage="intake", created_at=clock.now())
        s.add(o)
        s.flush()
        m.order_id = o.id
        set_order(o.id)
        audit.append(s, actor="buyer", actor_id=b.id, action="order.created", entity="order", entity_id=o.id,
                     data={"text": text, "channel": m.channel})
        graph.run(o.id, {"type": "start", "text": text, "message_id": m.id})
        return
    if active is None:
        messaging.send(s, b, render("welcome_buyer", group=g.name))
        return
    if active.stage == "quoting" and intent in ("counter_offer", "reject", "accept_quote", "approve", "cancel_order"):
        # a price answer typed without tapping the question: still part of the bargaining
        m.order_id = active.id
        graph.run(active.id, {"type": "buyer_says", "intent": intent, "entities": parsed.get("entities", {}),
                              "source": parsed.get("source", "text")})
        return
    if text and intent in ("other", "reject", "counter_offer", "cancel_order"):
        # the buyer talks to the leader through the agent
        leader = common.leader_of(s, g)
        m.order_id = active.id
        messaging.send(s, leader, render("relay_to_leader", buyer=b.name, text=text[:400]), order_id=active.id)
        messaging.send(s, b, render("relay_sent"), order_id=active.id)
        trace("message", "relay buyer → leader", {"text": text[:200]}, {}, order_id=active.id)
        return
    messaging.send(s, b, render("not_understood"), order_id=active.id, buttons=messaging.buttons_for(b, ask))


def cast_vote(s: Session, approval_id: str | None, member: Member, decision: str, *, via: str) -> dict:
    from ..db.models import Approval

    a = s.get(Approval, approval_id) if approval_id else None
    if a is None:
        return {"ignored": "unknown approval"}
    g = s.get(Group, member.group_id)
    leader = common.leader_of(s, g)
    if a.order_id:
        set_order(a.order_id)
    res = approvals.vote(s, a, member, decision, via=via, leader_id=leader.id)
    if res.get("ignored"):
        return res
    if res["changed"]:
        asks.close_all(s, order_id=a.order_id, kind="approval", ref_id=a.id, why=f"approval {a.status}")
        if a.order_id:
            graph.run(a.order_id, {"type": "approval", "approval_id": a.id, "approval_type": a.type, "status": a.status})
    elif a.type == "payout":
        messaging.send(s, member, render("vote_ack", vote="हाँ" if decision == "yes" else "नहीं",
                                         leader="हाँ" if res["leader"] == "yes" else "बाकी", members=res["member_yes"],
                                         needed=res["need_members"]), order_id=a.order_id)
        if decision == "no" and member.id != leader.id:
            messaging.send(s, leader, render("payout_member_no_leader", name=member.name), order_id=a.order_id)
    return res
