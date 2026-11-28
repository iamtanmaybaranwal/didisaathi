"""In-process pub/sub that feeds Server-Sent Events to the dashboard and the simulator."""
from __future__ import annotations

import asyncio
import json
import threading

from .audit import jsonable


class Bus:
    def __init__(self) -> None:
        self._subs: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=2000)
        with self._lock:
            self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs.discard(q)

    @staticmethod
    def _put(q: asyncio.Queue, msg: str) -> None:
        try:
            q.put_nowait(msg)
        except asyncio.QueueFull:
            pass

    def publish(self, kind: str, data: dict | None = None) -> None:
        if self._loop is None:
            return
        msg = json.dumps({"type": kind, **jsonable(data or {})}, ensure_ascii=False)
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            try:
                self._loop.call_soon_threadsafe(self._put, q, msg)
            except RuntimeError:
                pass


bus = Bus()
