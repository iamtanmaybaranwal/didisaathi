from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select

from ... import clock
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


def apply_decision(s, o, q: QcCheck, decision: str, *, via: str) -> None:
    g = common.group_of(s, o)
    leader = common.leader_of(s, g)
    m = s.get(Member, q.member_id)
    a = common.allocation_for(s, o.id, m.id)
    q.leader_decision = "rework" if decision == "rework" else "accept"
    q.decided_at = clock.now()
    asks.close_all(s, order_id=o.id, kind="qc_decision", ref_id=q.id, why=f"decided via {via}")
    if q.leader_decision == "rework":
        if a:
            a.rework_pending = True
        messaging.send(s, m, render("rework_member", name=m.name, reason=q.reason_hi or "कमी"), order_id=o.id)
    else:
        if a:
            a.rework_pending = False
        messaging.send(s, m, render("qc_accepted_member"), order_id=o.id)
    if via == "voice":
        messaging.send(s, leader, render("qc_decision_ack"), order_id=o.id)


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
        a = common.allocation_for(s, o.id, m.id)
        if q.verdict == "pass":
            if a:
                a.rework_pending = False
            messaging.send(s, m, render("qc_pass_member", name=m.name), order_id=o.id)
            return done()
        prior_rework = s.execute(select(func.count()).select_from(QcCheck).where(
            QcCheck.order_id == o.id, QcCheck.member_id == m.id, QcCheck.leader_decision == "rework")).scalar() or 0
        key = "qc_second_flag_leader" if prior_rework else "qc_flag_leader"
        labels = ["AI सुझाव"] + (["SIMULATED QC"] if q.source == "simulated" else [])
        messaging.ask(s, leader, "qc_decision", render(key, name=m.name, product_one=common.product_word(p, plural=False),
                                                       reason=q.reason_hi or "कुछ कमी"),
                      order_id=o.id, ref_id=q.id, labels=labels)
        messaging.send(s, m, render("qc_waiting_member"), order_id=o.id)
        return done()

    if t == "reply" and e.get("ask_kind") == "qc_decision":
        q = s.get(QcCheck, e.get("ref_id"))
        if q and q.leader_decision is None:
            apply_decision(s, o, q, "rework" if e.get("intent") in ("approve", "accept_task") else "accept", via="voice")
        return done()

    if t == "ui" and e.get("action") == "qc_decision":
        pl = e.get("payload") or {}
        q = s.get(QcCheck, pl.get("qc_id"))
        if q is None or q.order_id != o.id:
            raise ValueError("unknown QC check")
        apply_decision(s, o, q, pl.get("decision", "accept"), via="dashboard")
        return done()
    return done()
