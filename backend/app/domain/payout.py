"""Payout split.

    L   = P - M - E - F
    s_i = L * (n_i * t_i) / sum_j (n_j * t_j)

P received from buyer, M material reimbursement, E other expenses, F group fund share
(group_fund_pct of P), n_i accepted pieces, t_i labour minutes per piece.
Rejected pieces earn nothing until reworked and accepted. Shares sum to L to the paisa.
"""
from __future__ import annotations

from fractions import Fraction

from .money import largest_remainder, round_half_up, to_fraction


def split(
    *,
    received_paise: int,
    material_paise: int,
    expenses_paise: int,
    group_fund_pct: Fraction | float | str,
    lines: list[dict],
) -> dict:
    """lines: [{"member_id", "pieces", "minutes_per_piece"}]"""
    for name, v in {"received_paise": received_paise, "material_paise": material_paise, "expenses_paise": expenses_paise}.items():
        if v < 0:
            raise ValueError(f"{name} must be >= 0")
    for l in lines:
        if l["pieces"] < 0 or l.get("minutes_per_piece", 1) < 0:
            raise ValueError("pieces and minutes must be >= 0")

    F = round_half_up(received_paise * to_fraction(group_fund_pct))
    raw_L = received_paise - material_paise - expenses_paise - F
    shortfall = max(0, -raw_L)
    L = max(0, raw_L)

    weights = [l["pieces"] * l.get("minutes_per_piece", 1) for l in lines]
    if sum(weights) > 0:
        amounts = largest_remainder(L, weights)
    else:
        amounts = [0] * len(lines)
    total_pieces = sum(l["pieces"] for l in lines)
    out_lines = [
        {"member_id": l["member_id"], "pieces": l["pieces"], "amount_paise": a}
        for l, a in zip(lines, amounts)
    ]
    # When the pool cannot be spread (no accepted pieces) it stays undistributed.
    distributed = sum(amounts)
    return {
        "P": received_paise,
        "M": material_paise,
        "E": expenses_paise,
        "F": F,
        "L": L,
        "distributed_paise": distributed,
        "undistributed_paise": L - distributed,
        "shortfall_paise": shortfall,
        "total_pieces": total_pieces,
        "rate_per_piece_paise": round_half_up(Fraction(L, total_pieces)) if total_pieces else 0,
        "lines": out_lines,
    }
