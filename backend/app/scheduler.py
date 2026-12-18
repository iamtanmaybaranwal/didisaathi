"""Durable job scheduler with a demo time-warp.

Jobs live in the `jobs` table, so check-ins, timeouts and payment reminders survive restarts.
A ticker thread fires due jobs against the app clock. Time-warp moves the clock forward job
by job, so every check-in, reminder and recovery happens in order, exactly as it would in real time.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import clock
from .db import session as dbs
from .db.models import Job

log = logging.getLogger("didi.scheduler")
_warp_lock = threading.Lock()
_warping = threading.Event()
_stop = threading.Event()


def schedule(s: Session, kind: str, due_at: datetime, payload: dict | None = None, order_id: str | None = None) -> Job:
    j = Job(kind=kind, due_at=due_at, payload=payload or {}, order_id=order_id)
    s.add(j)
    s.flush()
    return j


def cancel(s: Session, *, order_id: str | None = None, kind: str | None = None, match: dict | None = None) -> int:
    q = select(Job).where(Job.status == "pending")
    if order_id:
        q = q.where(Job.order_id == order_id)
    if kind:
        q = q.where(Job.kind == kind)
    n = 0
    for j in s.execute(q).scalars():
        if match and any((j.payload or {}).get(k) != v for k, v in match.items()):
            continue
        j.status = "cancelled"
        n += 1
    return n


def exists(s: Session, *, order_id: str | None = None, kind: str | None = None, match: dict | None = None) -> bool:
    """A job like this was already scheduled (pending or done, not cancelled)."""
    q = select(Job).where(Job.status != "cancelled")
    if order_id:
        q = q.where(Job.order_id == order_id)
    if kind:
        q = q.where(Job.kind == kind)
    return any(not match or all((j.payload or {}).get(k) == v for k, v in match.items()) for j in s.execute(q).scalars())


def pending_jobs(s: Session, limit: int = 100) -> list[Job]:
    return list(s.execute(select(Job).where(Job.status == "pending").order_by(Job.due_at, Job.id).limit(limit)).scalars())


def _job_event(j: Job) -> dict:
    return {"type": "job", "job_id": j.id, "job_kind": j.kind, "payload": j.payload or {}, "order_id": j.order_id}


def _claim_due(until: datetime, limit: int = 1) -> list[dict]:
    with dbs.session_scope() as s:
        jobs = list(s.execute(select(Job).where(Job.status == "pending", Job.due_at <= until)
                              .order_by(Job.due_at, Job.id).limit(limit)).scalars())
        out = []
        for j in jobs:
            j.status = "fired"
            j.fired_at = clock.now()
            out.append({**_job_event(j), "due_at": j.due_at})
        return out


def ticker_loop() -> None:
    from .agent import events

    while not _stop.is_set():
        try:
            if not _warping.is_set():
                for ev in _claim_due(clock.now(), limit=50):
                    ev.pop("due_at", None)
                    events.submit(ev)
        except Exception:  # noqa: BLE001
            log.exception("ticker failed")
        _stop.wait(1.0)


def time_warp(hours: float, max_jobs: int = 5000) -> dict:
    """Advance the clock by `hours`, firing every job that falls due on the way, in order."""
    from .agent import events

    if hours <= 0:
        return {"fired": 0, "now": clock.now().isoformat()}
    with _warp_lock:
        _warping.set()
        try:
            events.drain()
            target = clock.now() + timedelta(hours=hours)
            fired = 0
            kinds: dict[str, int] = {}
            while fired < max_jobs:
                batch = _claim_due(target, limit=1)
                if not batch:
                    break
                ev = batch[0]
                due = ev.pop("due_at")
                clock.set_time(due)
                events.dispatch(ev)
                events.drain()
                fired += 1
                kinds[ev["job_kind"]] = kinds.get(ev["job_kind"], 0) + 1
            clock.set_time(target)
            events.drain()
            return {"fired": fired, "by_kind": kinds, "now": clock.now().isoformat()}
        finally:
            _warping.clear()


def start() -> threading.Thread:
    _stop.clear()
    t = threading.Thread(target=ticker_loop, name="didi-ticker", daemon=True)
    t.start()
    return t


def stop() -> None:
    _stop.set()


def wait_idle(timeout: float = 5.0) -> None:  # pragma: no cover - helper for manual runs
    end = time.time() + timeout
    while time.time() < end and _warping.is_set():
        time.sleep(0.05)
