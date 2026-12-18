"""Pricing, allocation, reallocation and payout, including the SPEC section 19 worked example."""
from datetime import date

import pytest

from app.domain import allocation, payout, pricing
from app.domain.money import fmt_inr, largest_remainder

SEED_MEMBERS = [  # name, daily capacity, reliability
    ("kiran", 10, 0.95), ("sunita", 15, 0.85), ("reena", 18, 0.90), ("pooja", 12, 0.75),
    ("anita", 14, 0.80), ("meena", 20, 0.90), ("rekha", 10, 0.70), ("savita", 12, 0.85),
    ("lalita", 16, 0.80), ("shobha", 8, 0.65), ("mamta", 14, 0.85), ("geeta", 10, 0.80),
]


# ---------- pricing ----------

def test_worked_example_price():
    c = pricing.compute(material_paise=3800, minutes_per_piece=25, wage_per_hour_paise=6000,
                        overhead_paise=400, margin="0.10", old_price_paise=5500, qty=500)
    assert c["labour_paise"] == 2500
    assert c["cost_paise"] == 6700
    assert c["price_paise"] == 7400
    assert c["old_below_cost"] is True
    assert c["old_loss_per_piece_paise"] == 1200
    assert c["total_paise"] == 3_700_000
    assert c["gap_pct"] == 34.5


def test_price_rounds_up_to_whole_rupee_and_labour_up_to_paisa():
    c = pricing.compute(material_paise=1001, minutes_per_piece=7, wage_per_hour_paise=5000,
                        overhead_paise=0, margin=0.1)
    assert c["labour_paise"] == 584  # 583.33 -> 584
    assert c["price_paise"] % 100 == 0
    assert c["price_paise"] >= c["cost_paise"] * 1.1


def test_price_override_and_margin_at():
    c = pricing.compute(material_paise=3800, minutes_per_piece=25, wage_per_hour_paise=6000,
                        overhead_paise=400, margin=0.1, price_override_paise=7000)
    assert c["price_paise"] == 7000 and c["fair_price_paise"] == 7400
    assert pricing.margin_at(7000, 6700) == 4.5
    assert pricing.margin_at(6500, 6700) < 0


def test_pricing_rejects_negative():
    with pytest.raises(ValueError):
        pricing.compute(material_paise=-1, minutes_per_piece=1, wage_per_hour_paise=1, overhead_paise=0, margin=0)


# ---------- allocation ----------

def caps(**over):
    return [allocation.MemberCap(n, over.get(n, c), r) for n, c, r in SEED_MEMBERS]


def test_working_days():
    assert allocation.working_days(date(2026, 11, 1), date(2026, 11, 11), 2) == 8
    assert allocation.working_days(date(2026, 11, 1), date(2026, 11, 2), 2) == 1


def test_seed_order_split_sums_to_qty_and_respects_caps():
    p = allocation.plan(500, caps(), W=8)
    assert p["feasible"] is True
    assert p["allocated"] == 500 and p["unallocated"] == 0
    for l in p["lines"]:
        assert 0 <= l["qty"] <= l["cap"]
        assert l["qty"] >= 5  # fairness floor
        assert l["daily_target"] * 8 >= l["qty"]
    by = {l["member_id"]: l["qty"] for l in p["lines"]}
    assert by["meena"] > by["shobha"]  # bigger, more reliable capacity gets more


def test_infeasible_is_flagged_with_extension():
    p = allocation.plan(2000, caps(), W=8)
    assert p["feasible"] is False
    assert p["extra_days_needed"] and p["extra_days_needed"] > 0
    assert p["allocated"] <= p["total_cap"]
    assert p["max_feasible_qty"] < 2000


def test_small_order_floor_goes_to_most_effective():
    p = allocation.plan(12, caps(), W=8)
    assert p["allocated"] == 12
    assert sum(1 for l in p["lines"] if l["qty"] > 0) == 3


def test_caps_overflow_moves_to_spare_members():
    ms = [allocation.MemberCap("a", 1, 1), allocation.MemberCap("b", 100, "0.01")]
    p = allocation.plan(50, ms, W=5, floor=0)
    by = {l["member_id"]: l["qty"] for l in p["lines"]}
    assert by["a"] == 5 and by["b"] == 45


def test_unwilling_and_unavailable_members():
    ms = [allocation.MemberCap("a", 10, 1, willing=False), allocation.MemberCap("b", 10, 1, available_days=2),
          allocation.MemberCap("c", 10, 1)]
    p = allocation.plan(25, ms, W=5)
    by = {l["member_id"]: l["qty"] for l in p["lines"]}
    assert by["a"] == 0 and by["b"] <= 20 and sum(by.values()) == 25


def test_reallocation_respects_spare_and_sums():
    r = allocation.reallocate(29, [allocation.Candidate("reena", 40, 0.9), allocation.Candidate("meena", 60, 0.9),
                                   allocation.Candidate("shobha", 0, 0.65)])
    assert r["placed"] == 29 and r["unplaced"] == 0
    assert {l["member_id"] for l in r["lines"]} == {"reena", "meena"}
    r2 = allocation.reallocate(100, [allocation.Candidate("x", 30, 1)])
    assert r2["placed"] == 30 and r2["unplaced"] == 70
    assert allocation.spare_capacity(18, 5, 40) == 50


# ---------- payout ----------

def test_worked_example_payout():
    lines = [{"member_id": "x", "pieces": 40, "minutes_per_piece": 25}]
    rest = 460
    # 11 other members share the remaining 460 pieces
    for i in range(11):
        n = rest // (11 - i)
        lines.append({"member_id": f"m{i}", "pieces": n, "minutes_per_piece": 25})
        rest -= n
    r = payout.split(received_paise=3_700_000, material_paise=1_900_000, expenses_paise=200_000,
                     group_fund_pct="0.05", lines=lines)
    assert r["F"] == 185_000
    assert r["L"] == 1_415_000
    assert r["total_pieces"] == 500
    assert r["rate_per_piece_paise"] == 2830
    assert r["lines"][0]["amount_paise"] == 113_200  # ₹1,132.00
    assert sum(l["amount_paise"] for l in r["lines"]) == r["L"]  # to the paisa


def test_payout_uneven_sums_exactly_and_zero_pieces_earn_nothing():
    lines = [{"member_id": "a", "pieces": 7, "minutes_per_piece": 25},
             {"member_id": "b", "pieces": 0, "minutes_per_piece": 25},
             {"member_id": "c", "pieces": 13, "minutes_per_piece": 25},
             {"member_id": "d", "pieces": 1, "minutes_per_piece": 40}]
    r = payout.split(received_paise=100_001, material_paise=10_000, expenses_paise=333, group_fund_pct=0.05, lines=lines)
    assert sum(l["amount_paise"] for l in r["lines"]) == r["L"]
    assert r["lines"][1]["amount_paise"] == 0
    assert all(l["amount_paise"] >= 0 for l in r["lines"])


def test_payout_never_negative():
    r = payout.split(received_paise=1000, material_paise=5000, expenses_paise=0, group_fund_pct=0.05,
                     lines=[{"member_id": "a", "pieces": 1, "minutes_per_piece": 1}])
    assert r["L"] == 0 and r["shortfall_paise"] > 0 and r["lines"][0]["amount_paise"] == 0


# ---------- helpers ----------

def test_largest_remainder_and_formatting():
    assert sum(largest_remainder(10, [1, 1, 1])) == 10
    assert largest_remainder(0, [1, 2]) == [0, 0]
    assert fmt_inr(1_415_000) == "₹14,150"
    assert fmt_inr(2830) == "₹28.30"
    assert fmt_inr(113_200, always_decimals=True) == "₹1,132.00"
    assert fmt_inr(1_234_567_800) == "₹1,23,45,678"


def test_stretch_gives_out_every_piece_within_the_date():
    p = allocation.plan(2000, caps(), W=8, stretch=True)
    assert p["allocated"] == 2000 and p["unallocated"] == 0 and p["overtime"] > 0


def test_reallocation_with_stretch_never_leaves_pieces():
    r = allocation.reallocate(100, [allocation.Candidate("x", 30, 1, 10), allocation.Candidate("y", 0, 1, 30)],
                              stretch=True)
    assert r["placed"] == 100 and r["unplaced"] == 0
    assert {l["member_id"] for l in r["lines"]} == {"x", "y"}
