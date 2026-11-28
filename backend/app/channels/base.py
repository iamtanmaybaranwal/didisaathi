"""All channels look the same to the agent."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


class ChannelError(Exception):
    pass


@dataclass
class Button:
    id: str
    title: str


@dataclass
class InboundMessage:
    channel: str
    from_phone: str | None
    external_id: str
    kind: str  # text | audio | image | button
    text: str = ""
    button_id: str | None = None
    media_id: str | None = None
    media_mime: str | None = None
    raw: dict = field(default_factory=dict)


class Channel(Protocol):
    name: str

    def send(self, to: str, text: str, audio_file: Path | None, buttons: list[Button]) -> str: ...
