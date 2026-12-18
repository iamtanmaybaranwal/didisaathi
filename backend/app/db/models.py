"""Database models. Money columns end in _paise and are integers."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .. import clock


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, list: JSON}


def _now() -> datetime:
    return clock.now()


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("grp"))
    name: Mapped[str] = mapped_column(String(200))
    village: Mapped[str] = mapped_column(String(100), default="")
    block: Mapped[str] = mapped_column(String(100), default="")
    district: Mapped[str] = mapped_column(String(100), default="")
    leader_member_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="hi")
    # wage_per_hour_paise, margin, group_fund_pct, buffer_days, payout_quorum_members, checkin_hour, fairness_floor
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    group_fund_paise: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Member(Base):
    __tablename__ = "members"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("mem"))
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id"))
    name: Mapped[str] = mapped_column(String(100))  # Devanagari, used in every Hindi message
    name_en: Mapped[str] = mapped_column(String(100), default="")  # dashboard subtitle only
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(10), default="member")  # leader | member
    skills: Mapped[list] = mapped_column(JSON, default=list)
    daily_capacity: Mapped[int] = mapped_column(Integer, default=10)
    reliability: Mapped[float] = mapped_column(Float, default=0.8)
    has_smartphone: Mapped[bool] = mapped_column(Boolean, default=True)
    channel: Mapped[str] = mapped_column(String(20), default="simulator")  # simulator | whatsapp | ivr
    language: Mapped[str | None] = mapped_column(String(12), nullable=True)  # i18n code; empty = Hindi
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consent_audio_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    upi_handle_mock: Mapped[str | None] = mapped_column(String(100), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    autopilot: Mapped[bool] = mapped_column(Boolean, default=True)
    unavailable_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    missed_checkins: Mapped[int] = mapped_column(Integer, default=0)
    left_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Buyer(Base):
    __tablename__ = "buyers"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("buy"))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(50), default="retailer")
    address: Mapped[str] = mapped_column(String(300), default="")
    channel: Mapped[str] = mapped_column(String(20), default="simulator")
    language: Mapped[str | None] = mapped_column(String(12), nullable=True)  # i18n code; empty = Hindi
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Operator(Base):
    __tablename__ = "operators"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("opr"))
    name: Mapped[str] = mapped_column(String(100))
    cafe: Mapped[str] = mapped_column(String(200), default="")
    group_ids: Mapped[list] = mapped_column(JSON, default=list)
    actions_count: Mapped[int] = mapped_column(Integer, default=0)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("prd"))
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id"))
    name_hi: Mapped[str] = mapped_column(String(100))
    name_hi_plural: Mapped[str] = mapped_column(String(100), default="")
    unit_hi: Mapped[str] = mapped_column(String(30), default="पीस")
    name_en: Mapped[str] = mapped_column(String(100))
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    material_cost_paise: Mapped[int] = mapped_column(Integer)
    minutes_per_piece: Mapped[int] = mapped_column(Integer)
    overhead_paise: Mapped[int] = mapped_column(Integer, default=0)
    old_price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reference_photo_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    qc_checklist: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("ord"))
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id"))
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id"))
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    original_deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    delivery_place: Mapped[str] = mapped_column(String(300), default="")
    specs: Mapped[str] = mapped_column(Text, default="")
    raw_request: Mapped[str] = mapped_column(Text, default="")
    # intake | quoting | allocating | in_production | dispatch | awaiting_payment | payout | closed | cancelled
    stage: Mapped[str] = mapped_column(String(30), default="intake")
    substage: Mapped[str] = mapped_column(String(50), default="")
    quoted_price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    costing: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    risks: Mapped[list] = mapped_column(JSON, default=list)
    accepted_total: Mapped[int] = mapped_column(Integer, default=0)
    invoice_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_demo_history: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    production_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Allocation(Base):
    __tablename__ = "allocations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("alc"))
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("members.id"), index=True)
    qty_assigned: Mapped[int] = mapped_column(Integer, default=0)
    qty_done: Mapped[int] = mapped_column(Integer, default=0)
    qty_accepted: Mapped[int] = mapped_column(Integer, default=0)
    qty_on_time: Mapped[int] = mapped_column(Integer, default=0)
    daily_target: Mapped[int] = mapped_column(Integer, default=0)
    # proposed | offered | accepted | declined | done
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    rework_pending: Mapped[bool] = mapped_column(Boolean, default=False)
    leader_stars: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5 for this order, from the leader
    stars_by: Mapped[str | None] = mapped_column(String(10), nullable=True)  # leader | auto
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ProgressEvent(Base):
    __tablename__ = "progress_events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("prg"))
    allocation_id: Mapped[str] = mapped_column(ForeignKey("allocations.id"), index=True)
    order_id: Mapped[str] = mapped_column(String(32), index=True)
    member_id: Mapped[str] = mapped_column(String(32), index=True)
    qty: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20))  # voice | text | button | operator | ivr
    message_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    operator_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class QcCheck(Base):
    __tablename__ = "qc_checks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("qc"))
    order_id: Mapped[str] = mapped_column(String(32), index=True)
    member_id: Mapped[str] = mapped_column(String(32))
    photo_url: Mapped[str] = mapped_column(String(300))
    verdict: Mapped[str] = mapped_column(String(20))  # pass | flag | review
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    reason_hi: Mapped[str] = mapped_column(String(300), default="")
    source: Mapped[str] = mapped_column(String(30), default="gemini")  # gemini | simulated | unavailable
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    leader_decision: Mapped[str | None] = mapped_column(String(20), nullable=True)  # accept | rework
    leader_stars: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5, given by the leader
    at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("apr"))
    order_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    type: Mapped[str] = mapped_column(String(20))  # quote | split | extension | payout | share_detail
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    approvers: Mapped[list] = mapped_column(JSON, default=list)  # member ids
    quorum: Mapped[dict] = mapped_column(JSON, default=dict)  # {"leader": true, "members": 2}
    votes: Mapped[dict] = mapped_column(JSON, default=dict)  # member_id -> {"vote": "yes"|"no", "at", "via"}
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | approved | rejected | superseded
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("pay"))
    order_id: Mapped[str] = mapped_column(String(32), index=True)
    amount_paise: Mapped[int] = mapped_column(Integer)
    link_url: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(20), default="created")  # created | paid
    provider: Mapped[str] = mapped_column(String(30), default="mock")  # razorpay_test | mock
    provider_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PayoutLine(Base):
    __tablename__ = "payout_lines"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("pol"))
    order_id: Mapped[str] = mapped_column(String(32), index=True)
    member_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), default="member")  # member | material | expense | fund
    pieces: Mapped[int] = mapped_column(Integer, default=0)
    amount_paise: Mapped[int] = mapped_column(Integer)
    txn_ref: Mapped[str | None] = mapped_column(String(60), nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("msg"))
    direction: Mapped[str] = mapped_column(String(5))  # in | out
    channel: Mapped[str] = mapped_column(String(20))  # whatsapp | simulator | ivr | operator | web
    party_type: Mapped[str] = mapped_column(String(10))  # member | buyer | unknown
    member_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    buyer_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    text: Mapped[str] = mapped_column(Text, default="")
    audio_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    intent: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entities: Mapped[dict] = mapped_column(JSON, default=dict)
    buttons: Mapped[list] = mapped_column(JSON, default=list)
    labels: Mapped[list] = mapped_column(JSON, default=list)
    ask_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(20), default="ok")
    at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)


class Ask(Base):
    """A question the agent is waiting on. Gives the NLU its context."""

    __tablename__ = "asks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("ask"))
    party_type: Mapped[str] = mapped_column(String(10))  # member | buyer
    party_id: Mapped[str] = mapped_column(String(32), index=True)
    # approval | capacity | task_offer | realloc_offer | checkin | confirm_qty | qc_decision
    # dispatch_confirm | buyer_quote | extension_buyer | order_details | consent | operator_confirm
    kind: Mapped[str] = mapped_column(String(30))
    order_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    ref_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    answer: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    due_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    order_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending | fired | cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    fired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime)
    actor: Mapped[str] = mapped_column(String(20))  # agent | member | leader | operator | system | buyer
    actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class TraceEvent(Base):
    __tablename__ = "trace_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    kind: Mapped[str] = mapped_column(String(20))  # event | node | tool | message | retry | fallback | error | plan
    name: Mapped[str] = mapped_column(String(80))
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="ok")  # ok | error | retry | fallback
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
