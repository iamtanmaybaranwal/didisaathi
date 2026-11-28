"""IVR mock for members without smartphones (shown as a 'SIMULATED CALL' with a keypad in the simulator).

Keypad mapping: 1 = हाँ, 2 = नहीं, any other digits = a count."""
from __future__ import annotations

from pathlib import Path

from ..bus import bus
from .base import Button

name = "ivr"
LABEL = "SIMULATED CALL"


def send(to_party: str, message: dict, audio_file: Path | None = None, buttons: list[Button] | None = None) -> str:
    bus.publish("sim_message", {"party": to_party, "message": message, "ivr": True})
    return f"ivr:{message.get('id')}"


def digits_to_text(digits: str, pending_kind: str | None) -> tuple[str, str | None]:
    """Returns (text, button_action) for keypad input."""
    d = (digits or "").strip().rstrip("#")
    numeric_kinds = {"checkin", "capacity", "confirm_qty"}
    if pending_kind not in numeric_kinds:
        if d == "1":
            return "हाँ", "yes"
        if d == "2":
            return "नहीं", "no"
    return d, None
