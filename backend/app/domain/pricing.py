"""Fair price per piece.

    cost  = m + t*w/60 + o
    price = ceil(cost * (1 + g))        rounded up to a whole rupee

m material/piece, t labour minutes/piece, w wage per hour, o overhead/piece,
g group margin. Labour is rounded up to the paisa so didis are never short-changed.
"""
from __future__ import annotations

from fractions import Fraction

from .money import ceil_div, to_fraction


def compute(
    *,
    material_paise: int,
    minutes_per_piece: int,
    wage_per_hour_paise: int,
    overhead_paise: int,
    margin: Fraction | float | str,
    old_price_paise: int | None = None,
    qty: int = 1,
    price_override_paise: int | None = None,
) -> dict:
    for name, v in {
        "material_paise": material_paise,
        "minutes_per_piece": minutes_per_piece,
        "wage_per_hour_paise": wage_per_hour_paise,
        "overhead_paise": overhead_paise,
        "qty": qty,
    }.items():
        if v < 0:
            raise ValueError(f"{name} must be >= 0")
    g = to_fraction(margin)
    if g < 0:
        raise ValueError("margin must be >= 0")

    labour = ceil_div(minutes_per_piece * wage_per_hour_paise, 60)
    cost = material_paise + labour + overhead_paise
    fair_price = ceil_div(cost * g.numerator + cost * g.denominator, g.denominator * 100) * 100
    price = price_override_paise if price_override_paise is not None else fair_price

    out = {
        "material_paise": material_paise,
        "labour_paise": labour,
        "overhead_paise": overhead_paise,
        "cost_paise": cost,
        "fair_price_paise": fair_price,
        "price_paise": price,
        "margin_paise": price - cost,
        "margin_pct": round(float(Fraction(price - cost, cost) * 100), 1) if cost else 0.0,
        "target_margin_pct": round(float(g * 100), 1),
        "minutes_per_piece": minutes_per_piece,
        "wage_per_hour_paise": wage_per_hour_paise,
        "qty": qty,
        "total_paise": price * qty,
        "old_price_paise": old_price_paise,
        "gap_pct": None,
        "old_below_cost": False,
        "old_loss_per_piece_paise": 0,
        "price_below_cost": price < cost,
    }
    if old_price_paise:
        out["gap_pct"] = round(float(Fraction(price - old_price_paise, old_price_paise) * 100), 1)
        out["old_below_cost"] = old_price_paise < cost
        out["old_loss_per_piece_paise"] = max(0, cost - old_price_paise)
    return out


def margin_at(price_paise: int, cost_paise: int) -> float:
    """Margin % over cost at a given price (used when a buyer haggles)."""
    if cost_paise <= 0:
        return 0.0
    return round(float(Fraction(price_paise - cost_paise, cost_paise) * 100), 1)
