from datetime import date

import pytest

from app.nlu.hindi_numbers import first_number, parse_numbers
from app.nlu.rules import classify, extract_order


@pytest.mark.parametrize("text,value", [
    ("बारह", 12), ("डेढ़ दर्जन", 18), ("दो दर्जन", 24), ("पाँच सौ", 500), ("ढाई सौ", 250), ("डेढ़ सौ", 150),
    ("सवा सौ", 125), ("पौने दो सौ", 175), ("दो हज़ार पाँच सौ", 2500), ("आज 12 थैले बने", 12), ("५००", 500),
    ("दर्जन", 12), ("पांच सौ बीस", 520), ("baarah", 12), ("अड़तालीस", 48), ("12पीस", 12), ("ek sau", 100),
])
def test_hindi_numbers(text, value):
    assert first_number(text)["value"] == value


def test_word_numbers_have_lower_confidence_than_digits():
    assert first_number("12")["confidence"] > first_number("बारह")["confidence"]
    assert first_number("आज 12 या 13 बने")["confidence"] < 0.8  # ambiguous -> read back
    assert [n["value"] for n in parse_numbers("500 कपड़े के थैले, 15 तारीख तक")] == [500, 15]


@pytest.mark.parametrize("text,ctx,intent,ent", [
    ("आज 12 बने", "checkin", "report_progress", {"qty": 12}),
    ("आज 12 थैले बने", None, "report_progress", {"qty": 12}),
    ("बारह", "checkin", "report_progress", {"qty": 12}),
    ("रोज़ 15 बना सकती हूँ", "capacity", "report_capacity", {"qty": 15}),
    ("हाँ, कर दूँगी", "task_offer", "accept_task", {}),
    ("इस बार नहीं हो पाएगा", "task_offer", "decline_task", {}),
    ("तबियत ख़राब है, 3 दिन नहीं कर पाऊँगी", "checkin", "unavailable", {"days": 3}),
    ("धागा ख़त्म हो गया", None, "material_issue", {"item": "धागा"}),
    ("मेरा हिसाब बताइए", None, "ask_statement", {}),
    ("हाँ", "approval", "approve", {}),
    ("नहीं", "approval", "reject", {}),
    ("haan ji", "approval", "approve", {}),
])
def test_member_intents(text, ctx, intent, ent):
    r = classify(text, role="member", context=ctx)
    assert r["intent"] == intent
    for k, v in ent.items():
        assert r["entities"][k] == v


def test_leader_and_buyer_intents():
    r = classify("सुनीता को 10 कम", role="leader")
    assert r["intent"] == "edit_split" and r["entities"] == {"member_name": "सुनीता", "delta": -10}
    assert classify("500 कपड़े के थैले चाहिए, 10 दिन में", role="buyer")["intent"] == "place_order"
    assert classify("हाँ ठीक है", role="buyer", context="buyer_quote")["intent"] == "accept_quote"
    r = classify("₹65 में दो", role="buyer", context="buyer_quote")
    assert r["intent"] == "counter_offer" and r["entities"]["price_rupees"] == 65
    assert classify("ऑर्डर कहाँ तक पहुँचा?", role="buyer")["intent"] == "ask_status"


def test_extract_order():
    aliases = {"prd_bag": ["थैला", "थैले", "bag", "bags", "झोला"]}
    today = date(2026, 11, 21)
    o = extract_order("500 कपड़े के थैले चाहिए, 10 दिन में", today, aliases)
    assert o == {"product_id": "prd_bag", "qty": 500, "deadline": date(2026, 12, 1), "delivery_place": None}
    o = extract_order("500 कपड़े के थैले, 15 तारीख तक", today, aliases)
    assert o["qty"] == 500 and o["deadline"] == date(2026, 12, 15)
    o = extract_order("need 200 bags in 7 days", today, aliases)
    assert o["qty"] == 200 and o["deadline"] == date(2026, 11, 28)
    o = extract_order("थैले चाहिए", today, aliases)
    assert o["qty"] is None and o["deadline"] is None
