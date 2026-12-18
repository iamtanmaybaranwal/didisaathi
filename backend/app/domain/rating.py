"""Star rating for didis: quality, timing and perfection. Pure functions, no database, no AI.

quality    = the leader's stars (each star = 20%) on photos and on each finished order; a photo without stars counts
             100% if it passed the first time and 0% if it went back for rework
timing     = pieces finished by the deadline, out of pieces taken
perfection = pieces accepted at dispatch, out of pieces made

score = 5 x weighted average (quality 40%, timing 40%, perfection 20%). A part with no data yet is left out and
the other weights are scaled up. A didi with no finished order has no rating yet ("नई दीदी").

Ratings are for recognition only. Pay depends only on accepted pieces; the work split already uses timing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

WEIGHTS = {"quality": 0.4, "timing": 0.4, "perfection": 0.2}
TOP_N = 3  # "स्टार दीदी"
BADGE_MIN = 0.9  # the "most on time" badge needs at least 90%


@dataclass
class Record:
    member_id: str
    orders: int = 0  # finished orders she worked on (last 5)
    assigned: int = 0  # pieces taken
    on_time: int = 0  # pieces finished by the deadline
    made: int = 0  # pieces made
    accepted: int = 0  # pieces accepted at dispatch
    qc_checks: int = 0  # quality data points: first photo checks and the leader's order stars
    qc_passed: float = 0.0  # their total score (1 = full marks; stars / 5 when the leader rated)
    stars_sum: int = 0  # every star the leader gave her (photos and orders)
    stars_n: int = 0


def _ratio(a: float, b: int) -> float | None:
    if b <= 0:
        return None
    return min(1.0, max(0.0, a / b))


def score(r: Record) -> dict:
    parts = {"quality": _ratio(r.qc_passed, r.qc_checks), "timing": _ratio(r.on_time, r.assigned),
             "perfection": _ratio(r.accepted, r.made)}
    have = {k: v for k, v in parts.items() if v is not None}
    leader = {"leader_stars": round(r.stars_sum / r.stars_n, 1) if r.stars_n else None, "leader_stars_n": r.stars_n}
    if r.orders <= 0 or not have:
        return {**parts, **leader, "score": None, "stars": 0.0, "weakest": None}
    total_w = sum(WEIGHTS[k] for k in have)
    avg = sum(WEIGHTS[k] * v for k, v in have.items()) / total_w
    score5 = math.floor(avg * 50 + 0.5) / 10  # one decimal, half up
    stars = math.floor(score5 * 2 + 0.5) / 2  # nearest half star
    weakest = min(have, key=lambda k: (have[k], list(WEIGHTS).index(k)))
    return {**parts, **leader, "score": score5, "stars": stars, "weakest": weakest if have[weakest] < 0.95 else None}


def rank(records: list[Record]) -> list[dict]:
    """Rated didis first, best first (ties share a rank: 1, 2, 2, 4), then didis with no rating yet."""
    rows = [{"member_id": r.member_id, "orders": r.orders, "pieces": r.accepted, **score(r)} for r in records]
    rated = sorted((x for x in rows if x["score"] is not None),
                   key=lambda x: (-x["score"], -(x["timing"] or 0), -x["pieces"], x["member_id"]))
    new = [x for x in rows if x["score"] is None]
    prev, prev_rank = None, 0
    for i, x in enumerate(rated, start=1):
        if x["score"] != prev:
            prev, prev_rank = x["score"], i
        x["rank"] = prev_rank
    for x in new:
        x["rank"] = None
    _badges(rated)
    for x in new:
        x["badges"] = ["new"]
    return rated + new


def _badges(rated: list[dict]) -> None:
    for x in rated:
        x["badges"] = []
        if x["rank"] <= TOP_N:
            x["badges"].append("star")
    on_time = [x["timing"] for x in rated if x["timing"] is not None]
    best = max(on_time, default=0.0)
    for x in rated:
        if best >= BADGE_MIN and x["timing"] == best:
            x["badges"].append("most_on_time")  # समय की पक्की
        if x["quality"] == 1.0:
            x["badges"].append("perfect_quality")  # हर फ़ोटो पास
        if x["perfection"] == 1.0:
            x["badges"].append("all_pieces_passed")  # हर पीस पास
