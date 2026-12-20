"""Bargaining with the buyer, in plain code (never by the AI).

The leader approves the fair price P. The agent may come down step by step to a floor F, the lowest price
that still keeps a small margin over cost (cost * (1 + MIN_MARGIN), rounded up to a whole rupee). It never
goes below F on its own; only the leader can (by typing a price).

 - Buyer just says no:      concede halfway towards F (rounded up to a rupee); at F it holds.
 - Buyer names a price X:
     X >= our ask                    -> accept at X
     X >= F and our ask - X <= ₹2    -> accept at X (close enough)
     X >= F                          -> counter halfway between X and our ask, never below F
     X < F                           -> hold at F and tell the leader (she may go lower herself)
"""
from __future__ import annotations

from fractions import Fraction

from .money import ceil_div, to_fraction

MIN_MARGIN = "0.04"
CLOSE_ENOUGH_PAISE = 200


def rupee_up(paise: int | Fraction) -> int:
    """Round up to a whole rupee (in paise)."""
    f = Fraction(paise)
    return ceil_div(f.numerator, f.denominator * 100) * 100


def floor_price(cost_paise: int, fair_price_paise: int, min_margin=MIN_MARGIN) -> int:
    f = rupee_up(cost_paise * (1 + to_fraction(min_margin)))
    return min(f, fair_price_paise)


def concede(ask: int, floor: int) -> int:
    """Next price when the buyer only says it is too high."""
    if ask <= floor:
        return floor
    return max(floor, min(ask - 100, rupee_up(Fraction(ask + floor, 2))))


def respond(ask: int, offer: int, floor: int) -> dict:
    """The agent's answer to a buyer's price. Returns {"action": accept|counter|hold, "price": paise}."""
    if offer >= ask:
        return {"action": "accept", "price": offer}
    if offer >= floor and ask - offer <= CLOSE_ENOUGH_PAISE:
        return {"action": "accept", "price": offer}
    if offer >= floor:
        mid = max(floor, rupee_up(Fraction(ask + offer, 2)))
        if mid >= ask:
            mid = max(floor, ask - 100)
        if mid <= offer:
            return {"action": "accept", "price": offer}
        return {"action": "counter", "price": mid}
    return {"action": "hold", "price": floor}
