"""Integer-paise helpers shared by pricing, allocation and payout."""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Sequence


def to_fraction(x: Fraction | int | float | str) -> Fraction:
    """Exact fraction; floats go through str() so 0.1 stays 1/10."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    return Fraction(str(x))


def ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def round_half_up(x: Fraction) -> int:
    return math.floor(x + Fraction(1, 2))


def largest_remainder(total: int, weights: Sequence[Fraction | int | float]) -> list[int]:
    """Split integer `total` in proportion to `weights` so the parts sum to `total` exactly.

    Floors first, then hands the leftover units to the largest fractional remainders
    (ties go to the larger weight, then the earlier index, so the result is deterministic).
    """
    if total < 0:
        raise ValueError("total must be >= 0")
    ws = [to_fraction(w) for w in weights]
    if any(w < 0 for w in ws):
        raise ValueError("weights must be >= 0")
    s = sum(ws, Fraction(0))
    if total == 0 or not ws:
        return [0] * len(ws)
    if s == 0:
        raise ValueError("cannot split a positive total over zero weights")
    exact = [total * w / s for w in ws]
    floors = [math.floor(e) for e in exact]
    left = total - sum(floors)
    order = sorted(range(len(ws)), key=lambda i: (-(exact[i] - floors[i]), -ws[i], i))
    for i in order[:left]:
        floors[i] += 1
    return floors


def fmt_inr(paise: int, always_decimals: bool = False) -> str:
    """₹ with Indian digit grouping: 1415000 -> ₹14,150 ; 2830 -> ₹28.30 ; 12345678900 -> ₹12,34,56,789."""
    neg = paise < 0
    paise = abs(int(paise))
    rupees, p = divmod(paise, 100)
    s = str(rupees)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    out = f"₹{s}"
    if p or always_decimals:
        out += f".{p:02d}"
    return ("-" if neg else "") + out
