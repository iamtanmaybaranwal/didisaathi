"""Append-only, hash-chained audit log.

hash = sha256(prev_hash + canonical_json(entry)). /api/audit/verify recomputes every
hash and reports the first broken link.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import clock
from .db.models import AuditLog

GENESIS = "0" * 64
_lock = threading.RLock()


def jsonable(x, depth: int = 0):
    """Make anything JSON-safe and small enough to store."""
    if depth > 6:
        return "…"
    if x is None or isinstance(x, (bool, int, float)):
        return x
    if isinstance(x, str):
        return x if len(x) <= 2000 else x[:2000] + "…"
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        items = list(x)
        out = [jsonable(v, depth + 1) for v in items[:200]]
        if len(items) > 200:
            out.append(f"… +{len(items) - 200}")
        return out
    if isinstance(x, bytes):
        return f"<{len(x)} bytes>"
    if hasattr(x, "__table__") and hasattr(x, "id"):
        return {"type": type(x).__name__, "id": x.id}
    if hasattr(x, "__dataclass_fields__"):
        from dataclasses import asdict

        return jsonable(asdict(x), depth + 1)
    return str(x)[:300]


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _entry_dict(at: datetime, actor: str, actor_id, action: str, entity: str, entity_id, data) -> dict:
    return {
        "at": at.isoformat(timespec="microseconds"),
        "actor": actor,
        "actor_id": actor_id,
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
        "data": data,
    }


def compute_hash(prev_hash: str, entry: dict) -> str:
    return hashlib.sha256((prev_hash + canonical_json(entry)).encode("utf-8")).hexdigest()


def append(
    session: Session,
    *,
    actor: str,
    action: str,
    entity: str,
    entity_id: str | None = None,
    data: dict | None = None,
    actor_id: str | None = None,
) -> AuditLog:
    with _lock:
        data = json.loads(canonical_json(jsonable(data or {})))
        last = session.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).scalar_one_or_none()
        prev = last.hash if last else GENESIS
        at = clock.now()
        entry = _entry_dict(at, actor, actor_id, action, entity, entity_id, data)
        row = AuditLog(
            at=at,
            actor=actor,
            actor_id=actor_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            data=data,
            prev_hash=prev,
            hash=compute_hash(prev, entry),
        )
        session.add(row)
        session.flush()
        return row


def verify(session: Session) -> dict:
    prev = GENESIS
    count = 0
    for row in session.execute(select(AuditLog).order_by(AuditLog.id)).scalars():
        count += 1
        if row.prev_hash != prev:
            return {"ok": False, "checked": count, "broken_at": row.id, "reason": "prev_hash does not match the previous entry"}
        entry = _entry_dict(row.at, row.actor, row.actor_id, row.action, row.entity, row.entity_id, row.data)
        if compute_hash(prev, entry) != row.hash:
            return {"ok": False, "checked": count, "broken_at": row.id, "reason": "entry was changed after it was written"}
        prev = row.hash
    return {"ok": True, "checked": count, "broken_at": None, "head": prev}
