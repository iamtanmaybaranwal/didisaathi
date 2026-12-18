"""A buyer date that is too close never leaves pieces unassigned; the leader rates photos and didis with stars."""
from sqlalchemy import select

from app import scheduler
from app.agent.tools import common
from app.db import session as dbs
from app.db.models import Allocation, Approval, QcCheck
from tests.helpers import buyer, fresh, member, open_ask, outbox, pending_approval, say, the_order


def _order(text):
    fresh()
    with dbs.session_scope() as s:
        b, kiran = buyer(s), member(s, "Kiran Devi")
        bkey, lkey = f"buyer:{b.id}", f"member:{kiran.id}"
    say(bkey, text)
    say(lkey, "हाँ")
    say(bkey, "हाँ")
    scheduler.time_warp(0.05)  # capacity replies
    return bkey, lkey


def test_tight_buyer_date_assigns_every_piece_within_the_date_and_never_asks_for_more_days():
    bkey, lkey = _order("500 कपड़े के थैले चाहिए, 3 दिन में")
    with dbs.session_scope() as s:
        o = the_order(s)
        deadline = o.deadline
        apr = pending_approval(s, o.id, "split")
        assert sum(l["qty"] for l in apr.payload["lines"]) == 500, "no piece is left unassigned"
        assert apr.payload["overtime"] > 0
    say(lkey, "हाँ")
    scheduler.time_warp(0.05)  # task accepts -> production starts
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "in_production"
        assert sum(a.qty_assigned for a in common.allocations(s, o.id)) == 500
        assert s.execute(select(Approval).where(Approval.order_id == o.id, Approval.type == "extension")).first() is None
        assert open_ask(s, buyer(s).id, "extension_buyer") is None
    scheduler.time_warp(24 * 3)
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.deadline == deadline, "the buyer's date never moves"
        assert sum(a.qty_done for a in common.allocations(s, o.id)) == 500, "finished within the buyer's date"

def test_leader_rates_a_photo_from_her_phone_and_the_didi_hears_it():
    bkey, lkey = _order("200 कपड़े के थैले चाहिए, 10 दिन में")
    say(lkey, "हाँ")
    scheduler.time_warp(0.05)
    with dbs.session_scope() as s:
        o = the_order(s)
        reena = member(s, "Reena")
        rkey = f"member:{reena.id}"
    say(rkey, "", image_url="/media/products/bag_reference.png")
    with dbs.session_scope() as s:
        kiran = member(s, "Kiran Devi")
        ask = open_ask(s, kiran.id, "qc_decision")
        assert ask is not None
        last = [m for m in outbox(s, kiran.id) if m.ask_id == ask.id][-1]
        assert last.image_url, "the leader sees the photo itself"
        assert len(last.buttons) == 5 and last.buttons[0]["id"].endswith(":num:5")
        btn = last.buttons[0]["id"]
    say(lkey, button_id=btn)  # 5 stars
    with dbs.session_scope() as s:
        q = s.execute(select(QcCheck).where(QcCheck.order_id == o.id, QcCheck.member_id == reena.id)).scalars().one()
        assert q.leader_stars == 5 and q.leader_decision == "accept"
        assert any("5/5 स्टार" in m.text for m in outbox(s, reena.id))


def test_unrated_photo_gets_the_ai_stars_after_12_hours():
    bkey, lkey = _order("200 कपड़े के थैले चाहिए, 10 दिन में")
    say(lkey, "हाँ")
    scheduler.time_warp(0.05)
    with dbs.session_scope() as s:
        o = the_order(s)
        rkey = f"member:{member(s, 'Reena').id}"
    say(rkey, "", image_url="/media/products/bag_reference.png")
    scheduler.time_warp(13)
    with dbs.session_scope() as s:
        q = s.execute(select(QcCheck).where(QcCheck.order_id == o.id, QcCheck.attempt == 1)).scalars().first()
        assert q.leader_stars is not None and q.leader_decision is not None, "never stuck waiting for the leader"
