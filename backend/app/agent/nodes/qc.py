from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from ... import clock, scheduler
from ...config import settings
from ...db.models import Member, QcCheck
from ...qc import vision
from ...templates import render
from ..runtime import tool
from ..tools import asks, common, messaging
from ._util import EV, ORDER, S, done


def _local(url: str | None) -> Path | None:
    if not url or not url.startswith("/media/"):
        return None
    return settings.media_dir / url.removeprefix("/media/")


@tool("run_qc")
def run_qc(s, o, m: Member, photo_url: str) -> dict:
    p = common.product_of(s, o)
    photo = _local(photo_url)
    if photo is None or not photo.exists():
        raise ValueError("photo file missing")
    res = vision.check(photo, _local(p.reference_photo_url), p.qc_checklist or [], p.name_en)
    attempt = (s.execute(select(func.count()).select_from(QcCheck).where(QcCheck.order_id == o.id,
                                                                         QcCheck.member_id == m.id)).scalar() or 0) + 1
    q = QcCheck(order_id=o.id, member_id=m.id, photo_url=photo_url, verdict=res["verdict"], reasons=res["reasons"],
                reason_hi=res["reason_hi"], source=res["source"], attempt=attempt, at=clock.now())
    s.add(q)
    s.flush()
    return {"qc_id": q.id, **res}


AI_STARS = {"pass": 5, "review": 4, "flag": 2}
AUTO_RATE_AFTER = timedelta(hours=12)


def ai_stars(q: QcCheck) -> int | None:
    """The AI's suggested stars for a photo; None when the AI could not check it."""
    if q.source == "unavailable":
        return None
    return AI_STARS.get(q.verdict)


def apply_decision(s, o, q: QcCheck, stars: int, *, via: str, by: str = "leader") -> None:
    """The leader's stars decide: 1-2 stars sends the piece back for rework, 3-5 passes it."""
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    m = s.get(Member, q.member_id)
    a = common.allocation_for(s, o.id, m.id)
    stars = max(1, min(5, int(stars)))
    q.leader_stars = stars
    q.leader_decision = "rework" if stars <= 2 else "accept"
    q.decided_at = clock.now()
    asks.close_all(s, order_id=o.id, kind="qc_decision", ref_id=q.id, why=f"decided via {via}")
    scheduler.cancel(s, order_id=o.id, kind="qc_auto_rate", match={"qc_id": q.id})
    if q.leader_decision == "rework":
        if a:
            a.rework_pending = True
        messaging.send(s, m, render("qc_stars_rework_member", name=m.name, stars=stars, reason=q.reason_hi or "कमी"),
                       order_id=o.id, labels=["स्टार"])
    else:
        if a:
            a.rework_pending = False
        messaging.send(s, m, render("qc_stars_member", stars=stars, praise=render(f"praise_{stars}")), order_id=o.id,
                       labels=["स्टार"])
    if by in ("ai", "default"):
        key = "qc_stars_auto_leader" if by == "ai" else "qc_stars_default_leader"
        messaging.send(s, leader, render(key, name=m.name, stars=stars), order_id=o.id, labels=["AI सुझाव"])
    elif via != "dashboard":
        messaging.send(s, leader, render("qc_stars_ack", name=m.name, stars=stars), order_id=o.id)


def _stars_from_reply(e: dict, q: QcCheck) -> int:
    st = (e.get("entities") or {}).get("stars")
    if isinstance(st, int) and 1 <= st <= 5:
        return st
    if e.get("intent") == "reject":
        return 2  # "नहीं" = not good enough, make it again
    return 4  # "हाँ / ठीक है" = passes


def qc(state):
    s, o, e = S(), ORDER(state), EV(state)
    t = e.get("type")
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    p = common.product_of(s, o)

    if t == "qc_photo":
        m = s.get(Member, e["member_id"])
        messaging.send(s, m, render("qc_received"), order_id=o.id)
        try:
            res = run_qc(s, o, m, e["photo_url"])
        except Exception:  # noqa: BLE001
            messaging.send(s, leader, render("forward_to_leader", name=m.name, text="(फ़ोटो भेजी, जाँच नहीं हो पाई)"),
                           order_id=o.id)
            return done()
        q = s.get(QcCheck, res["qc_id"])
        sugg = ai_stars(q)
        if sugg is None:
            ai = render("qc_ai_none")
        elif q.verdict == "pass":
            ai = render("qc_ai_pass")
        elif q.verdict == "flag":
            ai = render("qc_ai_flag", reason=q.reason_hi or "कुछ कमी")
        else:
            ai = render("qc_ai_review", reason=q.reason_hi or "ठीक लग रहा है")
        labels = ["AI सुझाव"] + (["SIMULATED QC"] if q.source == "simulated" else [])
        # the leader sees the photo itself and gives 1-5 stars
        messaging.ask(s, leader, "qc_decision",
                      render("qc_rate_leader", again=render("qc_again") if q.attempt > 1 else "", name=m.name,
                             product_one=common.product_word(p, plural=False), ai=ai),
                      order_id=o.id, ref_id=q.id, labels=labels, image_url=q.photo_url,
                      payload={"member_id": m.id, "suggested": sugg})
        messaging.send(s, m, render("qc_waiting_member"), order_id=o.id)
        # no answer in 12 hours: the AI's stars are used (4 = pass when the AI could not check), and the leader is told,
        # so an order never waits forever on one photo
        scheduler.schedule(s, "qc_auto_rate", clock.now() + AUTO_RATE_AFTER, {"qc_id": q.id}, order_id=o.id)
        return done()

    if t == "reply" and e.get("ask_kind") == "qc_decision":
        q = s.get(QcCheck, e.get("ref_id"))
        if q and q.leader_decision is None:
            apply_decision(s, o, q, _stars_from_reply(e, q), via=e.get("source") or "voice")
        return done()

    if t == "job" and e.get("job_kind") == "qc_auto_rate":
        q = s.get(QcCheck, (e.get("payload") or {}).get("qc_id"))
        if q and q.leader_decision is None:
            apply_decision(s, o, q, ai_stars(q) or 4, via="auto", by="ai" if ai_stars(q) else "default")
        return done()

    if t == "ui" and e.get("action") == "qc_decision":
        pl = e.get("payload") or {}
        q = s.get(QcCheck, pl.get("qc_id"))
        if q is None or q.order_id != o.id:
            raise ValueError("unknown QC check")
        stars = pl.get("stars")
        if not isinstance(stars, int):
            stars = 2 if pl.get("decision") == "rework" else 4
        apply_decision(s, o, q, stars, via="dashboard")
        return done()
    return done()
