"""One LangGraph graph per order (thread_id = order_id), woken by events.

Each event enters at `route`, which picks the node that owns it; nodes hand over along the
section-10 edges. Order state is checkpointed in SQLite so the agent remembers each case
across days and restarts.

Decision: approval gates are event-driven (the run ends after request_approval and the
quorum-reaching vote resumes the owning node) instead of LangGraph interrupt(), so a leader
thinking about the payout never blocks didis from reporting their daily counts."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from ..audit import jsonable
from ..config import settings
from .nodes import EDGES, NODES
from .runtime import ctx, set_order, trace


class OrderState(TypedDict, total=False):
    order_id: str
    event: dict
    next: str
    stage: str
    history: list
    runs: int


APPROVAL_NODE = {"quote": "quote", "split": "allocate", "extension": "recover", "payout": "payout"}
ASK_NODE = {
    "order_details": "intake", "buyer_quote": "quote", "capacity": "capacity_check", "task_offer": "allocate",
    "realloc_offer": "recover", "checkin": "track", "confirm_qty": "track", "operator_confirm": "track",
    "qc_decision": "qc", "dispatch_confirm": "dispatch", "extension_buyer": "recover",
}
JOB_NODE = {
    "capacity_timeout": "capacity_check", "accept_reminder": "allocate", "accept_escalate": "allocate",
    "checkin": "track", "checkin_followup": "track", "payment_reminder": "collect_payment", "qc_auto_rate": "qc",
}
UI_NODE = {
    "requote": "quote", "edit_split": "allocate", "resubmit_split": "allocate", "qc_decision": "qc",
    "mark_dispatched": "dispatch", "mark_paid": "collect_payment", "recompute_payout": "payout", "run_payouts": "payout",
}
TYPE_NODE = {
    "start": "intake", "progress": "track", "material": "track", "unavailable": "recover", "qc_photo": "qc",
    "payment_paid": "collect_payment", "edit_split": "allocate", "buyer_says": "quote", "leader_price": "quote",
}


def pick_node(event: dict) -> str:
    t = event.get("type")
    if t == "approval":
        return APPROVAL_NODE.get(event.get("approval_type"), "end")
    if t == "reply":
        return ASK_NODE.get(event.get("ask_kind"), "end")
    if t == "job":
        return JOB_NODE.get(event.get("job_kind"), "end")
    if t == "ui":
        return UI_NODE.get(event.get("action"), "end")
    return TYPE_NODE.get(t, "end")


def _route(state: OrderState) -> dict:
    node = pick_node(state.get("event") or {})
    return {"next": node, "runs": int(state.get("runs") or 0) + 1}


def _wrap(name: str, fn):
    def node(state: OrderState) -> dict:
        t0 = time.perf_counter()
        set_order(state["order_id"])
        ev = state.get("event") or {}
        try:
            out = fn(state) or {"next": "end"}
        except Exception as e:
            trace("node", name, {"event": ev}, {"error": f"{type(e).__name__}: {e}"}, status="error",
                  duration_ms=int((time.perf_counter() - t0) * 1000))
            raise
        nxt = out.get("next", "end")
        allowed = set(EDGES[name]) | {"end"}
        if nxt not in allowed:
            raise RuntimeError(f"node {name} tried to go to {nxt}; allowed {sorted(allowed)}")
        from .tools import common

        o = common.order(ctx().session, state["order_id"])
        trace("node", name, {"event": {k: v for k, v in ev.items() if k != "entities"}},
              {"next": nxt, "stage": o.stage, "substage": o.substage},
              duration_ms=int((time.perf_counter() - t0) * 1000))
        hist = list(state.get("history") or [])[-40:] + [name]
        return {**out, "stage": o.stage, "history": hist}

    return node


def build(checkpointer=None):
    g = StateGraph(OrderState)
    g.add_node("route", _route)
    for name, fn in NODES.items():
        g.add_node(name, _wrap(name, fn))
    g.add_edge(START, "route")
    g.add_conditional_edges("route", lambda s: s.get("next", "end"), {**{n: n for n in NODES}, "end": END})
    for name, targets in EDGES.items():
        g.add_conditional_edges(name, lambda s: s.get("next", "end"), {**{t: t for t in targets}, "end": END})
    return g.compile(checkpointer=checkpointer)


_lock = threading.Lock()
_graph = None
_conn: sqlite3.Connection | None = None


def checkpoint_path() -> Path:
    return Path(settings.data_dir) / "checkpoints.sqlite"


def get_graph():
    global _graph, _conn
    with _lock:
        if _graph is None:
            _conn = sqlite3.connect(str(checkpoint_path()), check_same_thread=False)
            _graph = build(SqliteSaver(_conn))
        return _graph


def reset() -> None:
    """Forget all checkpoints (demo reset)."""
    global _graph, _conn
    with _lock:
        if _conn is not None:
            try:
                _conn.close()
            except Exception:  # noqa: BLE001
                pass
        _graph, _conn = None, None
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(checkpoint_path()) + suffix)
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass


def run(order_id: str, event: dict) -> dict[str, Any]:
    set_order(order_id)
    event = jsonable(event)
    trace("event", f"event:{event.get('type')}", {k: v for k, v in event.items() if k not in ("text",)} | (
        {"text": event["text"]} if event.get("text") else {}), {"node": pick_node(event)})
    cfg = {"configurable": {"thread_id": order_id}, "recursion_limit": 30}
    return get_graph().invoke({"order_id": order_id, "event": event, "next": ""}, cfg)


def mermaid() -> str:
    return build().get_graph().draw_mermaid()
