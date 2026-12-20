"""End-to-end agent flows on the simulator, with time-warp and the demo autopilot."""
import pytest
from sqlalchemy import func, select

from app import audit, scheduler
from app.agent import events
from app.agent.tools import approvals, common
from app.agent.tools.approvals import ApprovalRequired
from app.agent.tools.domain_tools import send_payout
from app.db import session as dbs
from app.db.models import (Allocation, Approval, Message, Order, Payment, PayoutLine, ProgressEvent, QcCheck,
                           TraceEvent)
from tests.helpers import buyer, fresh, member, open_ask, outbox, pending_approval, say, the_order


def warp(hours: float):
    return scheduler.time_warp(hours)


def start_order_to_production():
    with dbs.session_scope() as s:
        b, kiran = buyer(s), member(s, "Kiran Devi")
        bkey, lkey = f"buyer:{b.id}", f"member:{kiran.id}"
    say(bkey, "500 कपड़े के थैले चाहिए, 10 दिन में")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.qty == 500 and o.stage == "quoting"
        assert o.costing["price_paise"] == 7400 and o.costing["old_below_cost"]
        assert pending_approval(s, o.id, "quote")
        txt = outbox(s, kiran.id)[-1].text
        assert "₹74" in txt and "घाटे" in txt
    say(lkey, "हाँ")
    with dbs.session_scope() as s:
        assert open_ask(s, b.id, "buyer_quote") is not None
    say(bkey, "हाँ ठीक है")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "allocating" and o.substage == "capacity_check"
    warp(0.05)  # autopilot capacity replies
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.substage == "awaiting_split_approval", o.substage
        apr = pending_approval(s, o.id, "split")
        assert sum(l["qty"] for l in apr.payload["lines"]) == 500
    say(lkey, "हाँ")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.substage == "awaiting_accepts"
        assert len(common.allocations(s, o.id, ("offered",))) == 12
    warp(0.05)  # autopilot accepts
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "in_production", (o.stage, o.substage)
        return o.id, bkey, lkey


def test_full_lifecycle_with_recovery_qc_and_quorum_payout():
    fresh()
    order_id, bkey, lkey = start_order_to_production()

    warp(24 * 4)  # Sunita falls sick on day 3; her pieces are offered and accepted
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        sunita = member(s, "Sunita")
        a = common.allocation_for(s, o.id, sunita.id)
        # she keeps only what she can make after she is back; the rest went to the others
        assert a.qty_assigned - a.qty_done <= a.daily_target * 10
        pools = (o.plan or {}).get("pools") or {}
        assert pools and all(not p["pending"] for p in pools.values())
        taken = sum(sum(p["accepted"].values()) for p in pools.values())
        assert taken > 0
        allocs = common.allocations(s, o.id)
        assert sum(x.qty_assigned for x in allocs) == 500
        kiran = member(s, "Kiran Devi")
        assert any("काम नहीं कर पाएँगी" in m.text for m in outbox(s, kiran.id)), "leader is told"

    # Pooja's loose-handle photo arrives on day 6 at 12:00; warp to 13:00 that day whatever time the test starts
    from datetime import datetime, time as dtime, timedelta

    from app import clock

    with dbs.session_scope() as s:
        start = s.get(Order, order_id).production_started_at
    target = datetime.combine(start.date() + timedelta(days=6), dtime(13, 0))
    warp((target - clock.now()).total_seconds() / 3600)
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        pooja, kiran = member(s, "Pooja"), member(s, "Kiran Devi")
        qc = s.execute(select(QcCheck).where(QcCheck.member_id == pooja.id, QcCheck.order_id == o.id)).scalars().first()
        assert qc is not None and qc.verdict == "flag" and qc.source == "simulated"
        assert open_ask(s, kiran.id, "qc_decision") is not None
        # every didi (not only one) sent a photo of her work, and each photo reached the leader's phone
        senders = set(s.execute(select(QcCheck.member_id).where(QcCheck.order_id == o.id)).scalars())
        others = [m.id for m in common.active_members(s, o.group_id) if m.id != kiran.id]
        assert set(others) <= senders, f"{len(senders)} of {len(others)} didis sent a photo"
        assert len([m for m in outbox(s, kiran.id) if m.image_url]) >= len(others)
    say(lkey, "2")  # 2 stars: make it again
    with dbs.session_scope() as s:
        assert s.get(QcCheck, qc.id).leader_decision == "rework" and s.get(QcCheck, qc.id).leader_stars == 2
        assert common.allocation_for(s, order_id, pooja.id).rework_pending

    warp(24 * 4)  # everyone finishes; leader is asked to dispatch
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        assert o.substage == "awaiting_dispatch_confirm", (o.stage, o.substage)
    say(lkey, "हाँ")
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        assert o.stage == "awaiting_payment" and o.invoice_url and o.accepted_total == 500
        pay = s.execute(select(Payment).where(Payment.order_id == o.id)).scalars().one()
        assert pay.amount_paise == 3_700_000 and pay.simulated
        pid = pay.id
        bill = [m for m in outbox(s, buyer(s).id) if "भुगतान लिंक" in m.text][-1].text
        assert f"/pay/{pid}" in bill and "ngrok" not in bill, "one-tap pay page, a link that opens here"
    assert events.dispatch({"type": "payment_paid", "order_id": order_id, "payment_id": pid})["ok"]

    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        assert o.stage == "payout"
        apr = pending_approval(s, o.id, "payout")
        assert apr.payload["L"] == 1_415_000
        assert sum(l["amount_paise"] for l in apr.payload["lines"]) == 1_415_000
        reena, meena = member(s, "Reena"), member(s, "Meena")
        assert s.execute(select(func.count()).select_from(PayoutLine).where(PayoutLine.order_id == o.id)).scalar() == 0
    say(lkey, "हाँ")
    say(f"member:{reena.id}", "हाँ")
    with dbs.session_scope() as s:
        assert s.get(Order, order_id).stage == "payout", "still blocked: 1 of 2 members"
        assert s.execute(select(func.count()).select_from(PayoutLine).where(PayoutLine.order_id == order_id)).scalar() == 0
    say(f"member:{meena.id}", "हाँ जी")
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        assert o.stage == "closed"
        lines = s.execute(select(PayoutLine).where(PayoutLine.order_id == o.id, PayoutLine.kind == "member")).scalars().all()
        assert sum(l.amount_paise for l in lines) == 1_415_000
        assert all(l.txn_ref.startswith("SIMULATED") for l in lines)
        sunita = member(s, "Sunita")
        assert any("SIMULATED PAYOUT" in m.text for m in outbox(s, sunita.id))
    warp(0.2)  # Auto reply: the leader accepts the suggested stars for each didi, one by one
    with dbs.session_scope() as s:
        kiran = member(s, "Kiran Devi")
        assert any("स्टार दीजिए" in m.text for m in outbox(s, kiran.id)), "leader is asked to rate each didi"
        pooja = member(s, "Pooja")
        assert any("आपको" in m.text and "स्टार दिए" in m.text for m in outbox(s, pooja.id)), "didi hears her stars"
        assert any("आपकी रेटिंग" in m.text and "गुणवत्ता" in m.text for m in outbox(s, pooja.id)), "didi hears her rating"
        assert any("स्टार दीदी" in m.text for m in outbox(s, kiran.id)), "leader hears the star didis"
        assert audit.verify(s)["ok"]
        assert s.execute(select(func.count()).select_from(TraceEvent).where(TraceEvent.order_id == o.id,
                                                                             TraceEvent.status == "error")).scalar() == 0


def test_send_payout_without_approval_is_refused():
    fresh()
    order_id, _, _ = start_order_to_production()
    from app.agent.runtime import use

    with dbs.session_scope() as s, use(s, order_id):
        o = s.get(Order, order_id)
        with pytest.raises(ApprovalRequired):
            send_payout(s, o, member(s, "Reena"), amount_paise=100, pieces=1)


def test_decline_reoffers_pieces_and_duplicate_webhook_not_double_counted():
    fresh()
    with dbs.session_scope() as s:
        for m in s.execute(select(Allocation)).scalars():
            pass
        shobha = member(s, "Shobha")
        shobha.autopilot = False
        sid = shobha.id
    order_id, bkey, lkey = None, None, None
    with dbs.session_scope() as s:
        b, kiran = buyer(s), member(s, "Kiran Devi")
        bkey, lkey = f"buyer:{b.id}", f"member:{kiran.id}"
    say(bkey, "200 थैले चाहिए 10 दिन में")
    say(lkey, "हाँ")
    say(bkey, "हाँ")
    warp(0.05)
    say(f"member:{sid}", "रोज़ 8")
    warp(0.05)
    say(lkey, "हाँ")
    say(f"member:{sid}", "इस बार नहीं हो पाएगा")
    warp(0.05)
    with dbs.session_scope() as s:
        o = the_order(s)
        a = s.execute(select(Allocation).where(Allocation.order_id == o.id, Allocation.member_id == sid)).scalars().one()
        assert a.status == "declined" and a.qty_assigned == 0
        assert sum(x.qty_assigned for x in common.allocations(s, o.id)) == 200
        assert o.stage == "in_production"
        order_id = o.id
        reena = member(s, "Reena")
        rid = reena.id
    say(f"member:{rid}", "आज 5 थैले बने", external_id="wa:dup-1")
    with dbs.session_scope() as s:
        m = Message(direction="in", channel="whatsapp", party_type="member", member_id=rid, text="आज 5 थैले बने",
                    external_id="wa:dup-1")
        s.add(m)
        with pytest.raises(Exception):
            s.flush()  # unique external_id: the duplicate delivery is rejected at the door
        s.rollback()
    with dbs.session_scope() as s:
        a = common.allocation_for(s, order_id, rid)
        assert a.qty_done == 5


def test_low_confidence_number_is_read_back_and_unknown_text_goes_to_leader():
    fresh()
    order_id, bkey, lkey = start_order_to_production()
    with dbs.session_scope() as s:
        rid = member(s, "Reena").id
        kid = member(s, "Kiran Devi").id
    say(f"member:{rid}", "आज 12 या 13 थैले बने")
    with dbs.session_scope() as s:
        ask = open_ask(s, rid, "confirm_qty")
        assert ask is not None and ask.payload["qty"] == 12
        assert common.allocation_for(s, order_id, rid).qty_done == 0
    say(f"member:{rid}", "हाँ")
    with dbs.session_scope() as s:
        assert common.allocation_for(s, order_id, rid).qty_done == 12
    say(f"member:{rid}", "कल बाज़ार जाना है, मेरी सास भी आ रही हैं")
    with dbs.session_scope() as s:
        assert "रीना दीदी का संदेश" in outbox(s, kid)[-1].text


def test_half_the_group_away_still_finishes_by_the_buyers_date_without_asking_for_time():
    fresh()
    order_id, bkey, lkey = start_order_to_production()
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        deadline = o.deadline
        names = [m.name for m in common.active_members(s, o.group_id)]
    # half the group falls sick at once: their work is shared among the others, the buyer's date stays
    away = ["Sunita", "Reena", "Meena", "Lalita", "Mamta", "Anita", "Savita", "Pooja"]
    for en in away:
        with dbs.session_scope() as s:
            mid = member(s, en).id
        say(f"member:{mid}", "बुखार है, 9 दिन नहीं कर पाऊँगी")
    warp(0.1)  # Auto reply: the others accept the extra pieces
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        assert s.execute(select(Approval).where(Approval.order_id == o.id, Approval.type == "extension")).first() is None
        assert open_ask(s, buyer(s).id, "extension_buyer") is None, "the buyer is never asked for more time"
        assert sum(a.qty_assigned for a in common.allocations(s, o.id)) == 500, "every piece has a didi"
        sick = {member(s, en).id for en in away}
        for a in common.allocations(s, o.id):
            if a.member_id in sick:
                assert a.qty_assigned == a.qty_done, "away beyond the date: all her pieces moved"
    warp(24 * 10)
    with dbs.session_scope() as s:
        o = s.get(Order, order_id)
        assert o.deadline == deadline
        assert sum(a.qty_done for a in common.allocations(s, o.id)) == 500
        assert o.substage == "awaiting_dispatch_confirm" or o.dispatched_at is not None, (o.stage, o.substage)
        for msg in outbox(s, buyer(s).id):
            assert not any(n in msg.text for n in names), msg.text
