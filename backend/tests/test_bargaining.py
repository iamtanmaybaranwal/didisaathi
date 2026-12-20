"""The buyer says the price is too high: the agent bargains (never below the floor on its own), the leader hears
every round and can set a price herself, the two can talk through the agent, and 'हाँ' starts the work."""
from app.db import session as dbs
from tests.helpers import buyer, fresh, member, open_ask, outbox, say, the_order


def _quoted():
    fresh()
    with dbs.session_scope() as s:
        b, kiran = buyer(s), member(s, "Kiran Devi")
        bkey, lkey, bid, kid = f"buyer:{b.id}", f"member:{kiran.id}", b.id, kiran.id
    say(bkey, "500 कपड़े के थैले चाहिए, 10 दिन में")
    say(lkey, "हाँ")
    with dbs.session_scope() as s:
        assert open_ask(s, bid, "buyer_quote") is not None
        assert "₹70 से नीचे नहीं" in [m for m in outbox(s, kid) if "सही दाम" in m.text][-1].text
    return bkey, lkey, bid, kid


def test_no_means_bargain_not_cancel_and_leader_can_set_the_price():
    bkey, lkey, bid, kid = _quoted()
    say(bkey, "नहीं, बहुत महंगा है")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "quoting" and o.substage == "negotiating", "the deal is not closed"
        assert o.quoted_price_paise == 7200
        assert "₹72" in outbox(s, bid)[-1].text and open_ask(s, bid, "buyer_quote") is not None
        assert "₹72" in outbox(s, kid)[-1].text, "the leader hears the round"
    say(bkey, "60 रुपये में दो")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.quoted_price_paise == 7000, "never below the floor on its own"
        assert "₹60" in outbox(s, kid)[-1].text and "₹70" in outbox(s, kid)[-1].text
    say(lkey, "68 रुपये कर दो")  # the leader decides to go lower herself
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.quoted_price_paise == 6800
        assert "₹68" in outbox(s, bid)[-1].text
        assert "किरण" not in outbox(s, bid)[-1].text, "the buyer never sees member names"
    say(bkey, "हाँ")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "allocating" and o.quoted_price_paise == 6800, "yes starts the work"


def test_buyer_counter_close_to_our_price_is_accepted_and_far_one_meets_halfway():
    bkey, lkey, bid, kid = _quoted()
    say(bkey, "71 रुपये")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.substage == "negotiating" and o.quoted_price_paise == 7300, "halfway between ₹71 and ₹74"
    say(bkey, "72")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "allocating" and o.quoted_price_paise == 7200, "within ₹2 of our ask: deal"


def test_cancel_only_when_the_buyer_says_so():
    bkey, lkey, bid, kid = _quoted()
    say(bkey, "No")
    say(bkey, "No")
    say(bkey, "No")
    with dbs.session_scope() as s:
        o = the_order(s)
        assert o.stage == "quoting" and o.quoted_price_paise == 7000
    say(bkey, "रहने दो, नहीं चाहिए")
    with dbs.session_scope() as s:
        assert the_order(s).stage == "cancelled"


def test_leader_and_buyer_talk_through_the_agent():
    bkey, lkey, bid, kid = _quoted()
    say(lkey, "हम अच्छी सिलाई करते हैं, सैंपल भी भेज सकते हैं")
    with dbs.session_scope() as s:
        assert "लीडर दीदी का संदेश" in outbox(s, bid)[-1].text and "सैंपल" in outbox(s, bid)[-1].text
    say(bkey, "हाँ")
    say(bkey, "रंग नीला रखना")
    with dbs.session_scope() as s:
        assert any("रंग नीला" in m.text for m in outbox(s, kid)), "the buyer's words reach the leader"
