from __future__ import annotations

import copy

from sqlalchemy.orm import Session

from ...db.models import Order
from ..runtime import ctx
from ..tools import common


def S() -> Session:
    return ctx().session


def ORDER(state) -> Order:
    return common.order(S(), state["order_id"])


def EV(state) -> dict:
    return state.get("event") or {}


def done(**kw) -> dict:
    return {"next": "end", **kw}


def goto(node: str, **extra_event) -> dict:
    return {"next": node, "event": {"type": "enter", **extra_event}}


def plan_get(o: Order) -> dict:
    return copy.deepcopy(o.plan or {})


def plan_set(o: Order, plan: dict) -> None:
    o.plan = copy.deepcopy(plan)


def add_risk(o: Order, risk: dict) -> None:
    risks = copy.deepcopy(o.risks or [])
    risks.append(risk)
    o.risks = risks[-50:]
