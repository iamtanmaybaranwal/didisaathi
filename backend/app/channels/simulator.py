"""Web Phone Simulator: 12 didis + leader + buyer as phone frames in the browser.

Outbound messages are pushed to the browser over SSE; inbound arrive at POST /api/sim/inbound.
Everything here is labelled SIMULATOR in the UI."""
from __future__ import annotations

from pathlib import Path

from ..bus import bus
from .base import Button

name = "simulator"


def send(to_party: str, message: dict, audio_file: Path | None = None, buttons: list[Button] | None = None) -> str:
    bus.publish("sim_message", {"party": to_party, "message": message})
    return f"sim:{message.get('id')}"
