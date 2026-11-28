"""Work split and reallocation.

plan():
 1. Working days W = days until deadline - buffer, minimum 1.
 2. Effective capacity e_i = c_i * min(a_i, W) * r_i.
 3. If sum(e_i) < Q the plan is marked not feasible (extension or smaller qty proposed).
 4. Fairness floor: every willing member first gets min(floor, her cap) pieces.
 5. The rest is split in proportion to e_i (largest remainders get the leftover pieces).
 6. Nobody exceeds her cap c_i * min(a_i, W); overflow goes to members with spare capacity.
 7. Daily target = ceil(q_i / W).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from .money import ceil_div, largest_remainder, to_fraction


@dataclass
class MemberCap:
    member_id: str
    daily_capacity: int
    reliability: float | str | Fraction = 0.8
    available_days: int | None = None  # None -> all working days
    willing: bool = True


def working_days(today: date, deadline: date, buffer_days: int) -> int:
    return max(1, (deadline - today).days - buffer_days)


def _reliability(r) -> Fraction:
    f = to_fraction(r)
    return min(max(f, Fraction(0)), Fraction(1))


def _water_fill(amount: int, weights: list[Fraction], spare: list[int]) -> tuple[list[int], int]:
    """Distribute `amount` in proportion to weights without exceeding `spare`.

    Returns (adds, unplaced)."""
    n = len(weights)
    adds = [0] * n
    left = list(spare)
    active = [i for i in range(n) if left[i] > 0 and weights[i] > 0]
    while amount > 0 and active:
        tw = sum((weights[i] for i in active), Fraction(0))
        capped = [i for i in active if amount * weights[i] / tw >= left[i]]
        if capped:
            for i in capped:
                adds[i] += left[i]
                amount -= left[i]
                left[i] = 0
            active = [i for i in active if left[i] > 0]
            continue
        shares = largest_remainder(amount, [weights[i] for i in active])
        for i, s in zip(active, shares):
            adds[i] += s
            left[i] -= s
        amount = 0
    # members with zero weight (e.g. reliability 0) still take overflow as a last resort
    if amount > 0:
        for i in range(n):
            if amount == 0:
                break
            take = min(left[i], amount)
            if take > 0:
                adds[i] += take
                left[i] -= take
                amount -= take
    return adds, amount


def plan(qty: int, members: list[MemberCap], W: int, floor: int = 5) -> dict:
    if qty < 0:
        raise ValueError("qty must be >= 0")
    W = max(1, int(W))
    lines = []
    for m in members:
        days = W if m.available_days is None else max(0, min(m.available_days, W))
        cap = max(0, m.daily_capacity) * days if m.willing else 0
        eff = cap * _reliability(m.reliability)
        lines.append({"member_id": m.member_id, "cap": cap, "effective": eff, "qty": 0})

    total_eff = sum((l["effective"] for l in lines), Fraction(0))
    total_cap = sum(l["cap"] for l in lines)
    feasible = total_eff >= qty

    # 4. fairness floor (if the order is too small for everyone's floor, the most effective go first)
    eligible = [l for l in lines if l["cap"] > 0]
    floors = {id(l): min(floor, l["cap"]) for l in eligible}
    remaining = qty
    if sum(floors.values()) <= remaining:
        for l in eligible:
            l["qty"] = floors[id(l)]
        remaining -= sum(floors.values())
    else:
        for l in sorted(eligible, key=lambda l: -l["effective"]):
            give = min(floors[id(l)], remaining)
            l["qty"] = give
            remaining -= give
            if remaining == 0:
                break

    # 5 + 6. proportional split of the rest, capped
    adds, unplaced = _water_fill(
        remaining, [l["effective"] for l in lines], [l["cap"] - l["qty"] for l in lines]
    )
    for l, a in zip(lines, adds):
        l["qty"] += a

    out_lines = []
    for l in lines:
        out_lines.append(
            {
                "member_id": l["member_id"],
                "qty": l["qty"],
                "daily_target": ceil_div(l["qty"], W) if l["qty"] else 0,
                "cap": l["cap"],
                "effective": round(float(l["effective"]), 2),
            }
        )

    result = {
        "qty": qty,
        "working_days": W,
        "feasible": feasible,
        "lines": out_lines,
        "allocated": sum(l["qty"] for l in out_lines),
        "unallocated": unplaced,
        "total_effective": round(float(total_eff), 2),
        "total_cap": total_cap,
        "max_feasible_qty": int(total_eff),
        "extra_days_needed": 0,
    }
    if not feasible:
        result["extra_days_needed"] = _extra_days(qty, members, W)
    return result


def _extra_days(qty: int, members: list[MemberCap], W: int, limit: int = 120) -> int | None:
    for extra in range(1, limit + 1):
        Wx = W + extra
        tot = Fraction(0)
        for m in members:
            if not m.willing:
                continue
            days = Wx if m.available_days is None else max(0, min(m.available_days, Wx))
            tot += max(0, m.daily_capacity) * days * _reliability(m.reliability)
        if tot >= qty:
            return extra
    return None


@dataclass
class Candidate:
    member_id: str
    spare: int  # pieces she can still take: c_j * days_left - her own remaining
    reliability: float | str | Fraction = 0.8


def reallocate(pieces: int, candidates: list[Candidate]) -> dict:
    """Offer `pieces` to members with spare capacity, weighted by spare * reliability."""
    if pieces < 0:
        raise ValueError("pieces must be >= 0")
    cands = [c for c in candidates if c.spare > 0]
    weights = [c.spare * _reliability(c.reliability) for c in cands]
    adds, unplaced = _water_fill(pieces, weights, [c.spare for c in cands])
    lines = [{"member_id": c.member_id, "qty": a} for c, a in zip(cands, adds) if a > 0]
    lines.sort(key=lambda l: -l["qty"])
    return {"pieces": pieces, "lines": lines, "placed": pieces - unplaced, "unplaced": unplaced}


def spare_capacity(daily_capacity: int, days_left: int, own_remaining: int) -> int:
    return max(0, daily_capacity * max(0, days_left) - max(0, own_remaining))
