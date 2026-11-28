"""Who is asking. The prototype has no login: the dashboard sends X-Actor
(leader | admin | operator:<id> | member:<id> | buyer:<id>). Privacy rules are enforced on it."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException, Request

from ..agent import events


@dataclass
class Actor:
    kind: str
    id: str | None = None


def actor(request: Request) -> Actor:
    raw = (request.headers.get("x-actor") or "leader").strip()
    if ":" in raw:
        k, i = raw.split(":", 1)
        return Actor(k, i)
    return Actor(raw)


def run_event(event: dict) -> dict:
    """Dashboard actions run synchronously so errors come back to the button that caused them."""
    res = events.dispatch(event)
    if not res["ok"]:
        raise HTTPException(400, res["error"])
    return res
