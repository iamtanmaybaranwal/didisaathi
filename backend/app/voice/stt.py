"""Speech-to-text: Sarvam (Hindi) -> Gemini audio -> give up (caller falls back to text/buttons)."""
from __future__ import annotations

import logging
import time

import httpx

from ..config import drills, settings
from ..integrations import llm
from . import audio

log = logging.getLogger("didi.stt")


class STTError(Exception):
    pass


def _sarvam(wav: bytes, lang_code: str = "hi-IN") -> str:
    last = None
    for attempt in range(3):
        try:
            r = httpx.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": settings.sarvam_api_key},
                files={"file": ("voice.wav", wav, "audio/wav")},
                data={"model": settings.sarvam_stt_model, "language_code": lang_code},
                timeout=40,
            )
            if r.status_code >= 500 or r.status_code == 429:
                raise STTError(f"sarvam {r.status_code}")
            r.raise_for_status()
            text = (r.json().get("transcript") or "").strip()
            if not text:
                raise STTError("empty transcript")
            return text
        except Exception as e:  # noqa: BLE001
            last = e
            if isinstance(e, httpx.HTTPStatusError) and 400 <= e.response.status_code < 500:
                break
            time.sleep(0.5 * (2**attempt))
    raise STTError(f"sarvam failed: {last}")


def transcribe(data: bytes, mime: str, lang: str | None = None) -> tuple[str, str, list[str]]:
    """Returns (transcript, provider, errors). Raises STTError when every provider failed."""
    if drills.stt_off:
        raise STTError("speech-to-text switched off (failure drill)")
    errors: list[str] = []
    wav = None
    try:
        wav = audio.to_wav16k(data, mime)
    except Exception as e:  # noqa: BLE001
        errors.append(f"ffmpeg: {e}")
    if settings.sarvam_enabled and wav:
        try:
            from .. import i18n

            return _sarvam(wav, i18n.voice_code(lang) or "unknown"), "sarvam", errors
        except Exception as e:  # noqa: BLE001
            errors.append(str(e)[:200])
    if llm.available():
        try:
            if wav:
                return llm.transcribe(wav, "audio/wav"), "gemini", errors
            return llm.transcribe(data, mime.split(";")[0]), "gemini", errors
        except Exception as e:  # noqa: BLE001
            errors.append(f"gemini: {str(e)[:200]}")
    raise STTError("; ".join(errors) or "no speech-to-text provider configured")
