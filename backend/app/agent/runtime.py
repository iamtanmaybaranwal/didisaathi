"""Agent runtime context, trace events and the @tool wrapper.

Exactly one event is processed at a time (AGENT_LOCK), so the context is a plain global.
Every tool call writes an audit entry and a trace event."""
from __future__ import annotations

import functools
import logging
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy.orm import Session

from .. import audit
from ..audit import jsonable
from ..bus import bus
from ..db.models import TraceEvent

log = logging.getLogger("didi.agent")
AGENT_LOCK = threading.RLock()


@dataclass
class Ctx:
    session: Session
    order_id: str | None = None
    run_id: str = ""
    actor: str = "agent"


_ctx: Ctx | None = None


def ctx() -> Ctx:
    if _ctx is None:
        raise RuntimeError("agent context not set (call inside events.dispatch)")
    return _ctx


def has_ctx() -> bool:
    return _ctx is not None


@contextmanager
def use(session: Session, order_id: str | None = None):
    global _ctx
    prev = _ctx
    _ctx = Ctx(session=session, order_id=order_id, run_id=uuid.uuid4().hex[:10])
    try:
        yield _ctx
    finally:
        _ctx = prev


def set_order(order_id: str | None) -> None:
    if _ctx is not None:
        _ctx.order_id = order_id


def trace(kind: str, name: str, input=None, output=None, status: str = "ok", duration_ms: int = 0,
          order_id: str | None = None) -> None:
    c = _ctx
    if c is None:
        return
    ev = TraceEvent(order_id=order_id or c.order_id, run_id=c.run_id, kind=kind, name=name,
                    input=jsonable(input or {}), output=jsonable(output or {}), status=status, duration_ms=duration_ms)
    c.session.add(ev)
    c.session.flush()
    bus.publish("trace", {"order_id": ev.order_id, "kind": kind, "name": name, "status": status, "id": ev.id})


def _summ(args, kwargs) -> dict:
    out = {}
    for i, a in enumerate(args):
        if isinstance(a, Session):
            continue
        out[f"arg{i}"] = jsonable(a)
    for k, v in kwargs.items():
        if isinstance(v, Session):
            continue
        out[k] = jsonable(v)
    return out


def tool(name: str):
    """Wrap an agent tool: trace + audit every call, including failures."""

    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if _ctx is None:
                return fn(*args, **kwargs)
            t0 = time.perf_counter()
            inp = _summ(args, kwargs)
            try:
                out = fn(*args, **kwargs)
            except Exception as e:
                ms = int((time.perf_counter() - t0) * 1000)
                trace("tool", name, inp, {"error": f"{type(e).__name__}: {e}"}, status="error", duration_ms=ms)
                audit.append(_ctx.session, actor="agent", action=f"tool.{name}.error", entity="order",
                             entity_id=_ctx.order_id, data={"input": inp, "error": str(e)[:300]})
                raise
            ms = int((time.perf_counter() - t0) * 1000)
            trace("tool", name, inp, {"result": jsonable(out)}, duration_ms=ms)
            audit.append(_ctx.session, actor="agent", action=f"tool.{name}", entity="order", entity_id=_ctx.order_id,
                         data={"input": inp, "output": jsonable(out)})
            return out

        return wrapper

    return deco
