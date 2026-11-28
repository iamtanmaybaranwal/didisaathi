"""App clock in Indian Standard Time, with a demo-only time-warp offset.

All datetimes in the app are naive IST. The offset is persisted so a restart
keeps the warped time consistent with scheduled jobs.
"""
from __future__ import annotations

import json
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .config import settings

IST = timezone(timedelta(hours=5, minutes=30))
_lock = threading.Lock()
_offset = timedelta(0)
_file = Path(settings.data_dir) / "clock.json"


def _load() -> None:
    global _offset
    try:
        _offset = timedelta(seconds=float(json.loads(_file.read_text())["offset_seconds"]))
    except Exception:
        _offset = timedelta(0)


def _save() -> None:
    try:
        _file.write_text(json.dumps({"offset_seconds": _offset.total_seconds()}))
    except Exception:
        pass


def real_now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def now() -> datetime:
    with _lock:
        return real_now() + _offset


def today() -> date:
    return now().date()


def offset() -> timedelta:
    with _lock:
        return _offset


def set_time(target: datetime) -> None:
    """Move the clock forward to `target` (never backwards)."""
    global _offset
    with _lock:
        delta = target - (real_now() + _offset)
        if delta > timedelta(0):
            _offset += delta
            _save()


def reset() -> None:
    global _offset
    with _lock:
        _offset = timedelta(0)
        _save()


_load()
