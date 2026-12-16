"""Demo data (section 19). All names and numbers are fictional placeholders; replace them with
real numbers from the field visits before the final demo.

Run: python -m app.seed  (or POST /api/admin/seed)"""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, clock, demo_images
from .config import settings
from .db import session as dbs
from .db.models import (Allocation, Buyer, Group, Member, Operator, Order, Payment, PayoutLine, ProgressEvent, Product,
                        QcCheck)
from .domain import payout as payout_dom

MEMBERS = [  # name, name_en, role, daily capacity, reliability, smartphone
    ("किरण देवी", "Kiran Devi", "leader", 10, 0.95, True),
    ("सुनीता", "Sunita", "member", 15, 0.85, True),
    ("रीना", "Reena", "member", 18, 0.90, True),
    ("पूजा", "Pooja", "member", 12, 0.75, True),
    ("अनीता", "Anita", "member", 14, 0.80, True),
    ("मीना", "Meena", "member", 20, 0.90, True),
    ("रेखा", "Rekha", "member", 10, 0.70, True),
    ("सविता", "Savita", "member", 12, 0.85, True),
    ("ललिता", "Lalita", "member", 16, 0.80, True),
    ("शोभा", "Shobha", "member", 8, 0.65, True),
    ("ममता", "Mamta", "member", 14, 0.85, True),
    ("गीता", "Geeta", "member", 10, 0.80, False),
]

HISTORY = [  # days ago, qty, price paise (the old underpriced rate), member names
    (62, 200, 5500, ["Kiran Devi", "Sunita", "Reena", "Meena", "Lalita", "Mamta"]),
    (41, 300, 5500, ["Kiran Devi", "Sunita", "Reena", "Pooja", "Anita", "Meena", "Savita", "Lalita"]),
    (20, 150, 5500, ["Reena", "Meena", "Rekha", "Shobha", "Geeta", "Anita"]),
]
# Past quality, so the star didi ranking has something to show: 3 sample photos per didi per order.
# (history order index, didi) -> photos the leader sent back for rework / pieces rejected at dispatch
HISTORY_QC_FLAGS = {(0, "Sunita"): 1, (1, "Pooja"): 1, (1, "Anita"): 1, (2, "Rekha"): 1, (2, "Shobha"): 1}
HISTORY_REJECTED = {(0, "Sunita"): 2, (1, "Pooja"): 3, (2, "Shobha"): 2, (2, "Rekha"): 1}
QC_SAMPLES = 3


def _phone(i: int) -> str:
    return f"91900000{i:04d}"


def seed(s: Session) -> dict:
    if s.execute(select(Group)).scalars().first():
        return {"seeded": False, "reason": "already seeded"}
    demo_images.ensure()
    now = clock.now()
    g = Group(name="जागृति जीविका समूह", village="बिहटा", block="Bihta", district="Patna", language="hi",
              settings={"wage_per_hour_paise": 6000, "margin": "0.10", "group_fund_pct": "0.05", "buffer_days": 2,
                        "payout_quorum_members": 2, "checkin_hour": 19, "fairness_floor": 5, "capacity_wait_hours": 6})
    s.add(g)
    s.flush()
    members: dict[str, Member] = {}
    for i, (name, en, role, cap, rel, smart) in enumerate(MEMBERS, start=1):
        phone, channel = _phone(i), "simulator" if smart else "ivr"
        if role == "leader" and settings.demo_leader_phone:
            phone, channel = settings.demo_leader_phone, "whatsapp"
        if en == "Reena" and settings.demo_member_phone:
            phone, channel = settings.demo_member_phone, "whatsapp"
        m = Member(group_id=g.id, name=name, name_en=en, phone=phone, role=role, skills=["silai", "bags"],
                   daily_capacity=cap, reliability=rel, has_smartphone=smart, channel=channel,
                   consent_at=now - timedelta(days=90), upi_handle_mock=f"{en.split()[0].lower()}@upi-mock",
                   autopilot=True, created_at=now - timedelta(days=90, minutes=-i))
        s.add(m)
        members[en] = m
    s.flush()
    g.leader_member_id = members["Kiran Devi"].id

    media = settings.media_dir / "products"
    media.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(demo_images.DEMO / "bag_reference.png", media / "bag_reference.png")
    p = Product(group_id=g.id, name_hi="कपड़े का थैला", name_hi_plural="कपड़े के थैले", unit_hi="थैले",
                name_en="Cotton cloth bag (14 x 16 in, with handles)",
                aliases=["थैला", "थैले", "थैली", "झोला", "झोले", "bag", "bags", "cloth bag", "jhola", "thaila", "thaile"],
                material_cost_paise=3800, minutes_per_piece=25, overhead_paise=400, old_price_paise=5500,
                reference_photo_url="/media/products/bag_reference.png",
                qc_checklist=["straight stitching", "handles firmly attached", "size within ±0.5 in of 14 x 16 in",
                              "no stains"])
    s.add(p)
    b = Buyer(name="ग्रीन बैग्स रिटेल", phone=settings.demo_buyer_phone or _phone(99), type="retailer",
              address="Boring Road, Patna", channel="whatsapp" if settings.demo_buyer_phone else "simulator")
    s.add(b)
    s.add(Operator(name="प्रिया (जनAI कैफ़े, बिहटा)", cafe="JanAI Café, Bihta", group_ids=[g.id]))
    s.flush()

    for idx, (days_ago, qty, price, names) in enumerate(HISTORY):
        _history_order(s, g, p, b, [members[n] for n in names], now - timedelta(days=days_ago), qty, price, idx)
    audit.append(s, actor="system", action="seed", entity="group", entity_id=g.id,
                 data={"members": len(MEMBERS), "past_orders": len(HISTORY), "note": "fictional demo data"})
    return {"seeded": True, "group_id": g.id, "members": len(MEMBERS), "past_orders": len(HISTORY)}


def _history_order(s, g, p, b, ms: list[Member], start: datetime, qty: int, price: int, idx: int = 0) -> None:
    deadline = start + timedelta(days=10)
    o = Order(group_id=g.id, buyer_id=b.id, product_id=p.id, qty=qty, deadline=deadline, original_deadline=deadline,
              stage="closed", quoted_price_paise=price, accepted_total=qty, is_demo_history=True, created_at=start,
              confirmed_at=start, production_started_at=start + timedelta(days=1), dispatched_at=start + timedelta(days=8),
              paid_at=start + timedelta(days=12), closed_at=start + timedelta(days=13),
              raw_request="(पुराना ऑर्डर, नोटबुक से)")
    s.add(o)
    s.flush()
    per, extra = divmod(qty, len(ms))
    lines = []
    for i, m in enumerate(ms):
        n = per + (1 if i < extra else 0)
        on_time = round(n * m.reliability)
        acc = n - HISTORY_REJECTED.get((idx, m.name_en), 0)
        a = Allocation(order_id=o.id, member_id=m.id, qty_assigned=n, qty_done=n, qty_accepted=acc, qty_on_time=on_time,
                       daily_target=-(-n // 7), status="done", created_at=start, accepted_at=start)
        s.add(a)
        s.flush()
        flags = HISTORY_QC_FLAGS.get((idx, m.name_en), 0)
        for k in range(QC_SAMPLES):
            bad = k < flags
            s.add(QcCheck(order_id=o.id, member_id=m.id, photo_url=p.reference_photo_url or "",
                          verdict="flag" if bad else "pass", reasons=["stitching not straight"] if bad else [],
                          reason_hi="सिलाई टेढ़ी" if bad else "", source="history", attempt=1,
                          leader_decision="rework" if bad else None, at=start + timedelta(days=4 + k),
                          decided_at=start + timedelta(days=4 + k) if bad else None))
        s.add(ProgressEvent(allocation_id=a.id, order_id=o.id, member_id=m.id, qty=n, source="operator",
                            at=start + timedelta(days=7)))
        lines.append({"member_id": m.id, "pieces": acc, "minutes_per_piece": p.minutes_per_piece})
    o.accepted_total = sum(l["pieces"] for l in lines)
    P = o.accepted_total * price
    res = payout_dom.split(received_paise=P, material_paise=qty * p.material_cost_paise,
                           expenses_paise=qty * p.overhead_paise, group_fund_pct="0.05", lines=lines)
    s.add(Payment(order_id=o.id, amount_paise=P, link_url="", status="paid", provider="cash (history)",
                  simulated=True, created_at=start + timedelta(days=8), paid_at=start + timedelta(days=12)))
    for l in res["lines"]:
        s.add(PayoutLine(order_id=o.id, member_id=l["member_id"], kind="member", pieces=l["pieces"],
                         amount_paise=l["amount_paise"], txn_ref="CASH-HISTORY", simulated=True,
                         paid_at=start + timedelta(days=13)))
    for kind, key in (("material", "M"), ("expense", "E"), ("fund", "F")):
        s.add(PayoutLine(order_id=o.id, kind=kind, amount_paise=res[key], txn_ref="CASH-HISTORY", simulated=True,
                         paid_at=start + timedelta(days=13)))
    g.group_fund_paise = (g.group_fund_paise or 0) + res["F"]


def reset_all() -> dict:
    """Demo reset: wipe the database, agent checkpoints, clock offset and generated files, then seed."""
    from .agent import graph

    dbs.drop_all()
    dbs.create_all()
    graph.reset()
    clock.reset()
    for sub in ("uploads", "invoices", "statements", "inbound"):
        shutil.rmtree(settings.media_dir / sub, ignore_errors=True)
    with dbs.session_scope() as s:
        return seed(s)


if __name__ == "__main__":
    dbs.create_all()
    with dbs.session_scope() as s:
        print(seed(s))
