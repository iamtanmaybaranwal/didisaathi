"""Demo autopilot: simulator didis answer routine questions (capacity, task offers, daily counts)
on their own so a 10-day order can be shown in 3 minutes. Never used for approvals, payouts or
quality decisions, never for real WhatsApp phones, and every reply is labelled AUTOPILOT."""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from .. import clock
from ..config import settings
from ..db.models import Ask, Buyer, Member, Message
from .. import scheduler

KINDS = {"capacity", "task_offer", "realloc_offer", "checkin", "confirm_qty", "consent", "operator_confirm",
         "rate_member"}
SCRIPT_FILE = Path(__file__).resolve().parents[1] / "demo_script.json"


def enabled() -> bool:
    return settings.demo_mode and settings.autopilot


def load_script() -> dict:
    try:
        return json.loads(SCRIPT_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"events": []}


def on_outbound(s: Session, party: Member | Buyer, ask: Ask | None, msg: Message) -> None:
    if not enabled() or ask is None or not isinstance(party, Member):
        return
    if not party.autopilot or ask.kind not in KINDS:
        return  # a real phone can still answer first; the autopilot then finds the question closed and stays quiet
    # one didi after another (about 2 s apart), so the replies are easy to follow on screen
    from .tools import common

    ids = [m.id for m in common.active_members(s, party.group_id)]
    idx = ids.index(party.id) if party.id in ids else 0
    delay = timedelta(minutes=10 + idx) if ask.kind == "checkin" else timedelta(seconds=3 + 2 * idx)
    scheduler.schedule(s, "autopilot_reply", clock.now() + delay, {"member_id": party.id, "ask_id": ask.id},
                       order_id=ask.order_id)


def compose_reply(s: Session, member: Member, ask: Ask) -> str | None:
    """Text the simulated didi 'says'. Computed when the job fires so it reflects the latest plan."""
    from .tools import common

    if ask.resolved_at is not None:
        return None
    k = ask.kind
    if k == "capacity":
        return f"रोज़ {member.daily_capacity} बना सकती हूँ"
    if k == "rate_member":
        return f"{int((ask.payload or {}).get('suggested') or 4)} स्टार"
    if k in ("task_offer", "realloc_offer", "confirm_qty", "consent", "operator_confirm"):
        return "हाँ, कर दूँगी" if k in ("task_offer", "realloc_offer") else "हाँ"
    if k == "checkin":
        if not common.is_available(member):
            return None
        a = common.allocation_for(s, ask.order_id, member.id) if ask.order_id else None
        if a is None:
            return None
        remaining = max(0, a.qty_assigned - a.qty_done)
        qty = min(a.daily_target, remaining)
        return f"आज {qty} बने"
    return None


def schedule_script(s: Session, order_id: str) -> int:
    """Demo script events (seed/demo_script.json) relative to the production start day."""
    if not enabled():
        return 0
    start = clock.now()
    n = 0
    for ev in load_script().get("events", []):
        due = (start + timedelta(days=int(ev.get("day", 0)))).replace(hour=int(ev.get("hour", 10)), minute=0, second=0,
                                                                      microsecond=0)
        if due <= start:
            due = start + timedelta(minutes=1)
        scheduler.schedule(s, "script_event", due, ev, order_id=order_id)
        n += 1
    return n
