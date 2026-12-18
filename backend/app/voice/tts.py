"""Text-to-speech in Hindi via Sarvam, cached by text. Returns None when unavailable;
the simulator then speaks the text with the browser's Hindi voice, WhatsApp gets text only."""
from __future__ import annotations

import base64
import hashlib
import logging
import time
from pathlib import Path

import httpx

from ..config import drills, settings

log = logging.getLogger("didi.tts")


def enabled() -> bool:
    return settings.sarvam_enabled and not drills.tts_off


def cache_path(text: str) -> Path:
    h = hashlib.sha1(f"{settings.sarvam_tts_model}|{settings.sarvam_speaker}|{text}".encode()).hexdigest()[:20]
    d = settings.media_dir / "tts"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{h}.wav"


def url_for(path: Path) -> str:
    return "/media/" + path.relative_to(settings.media_dir).as_posix()


def _request(text: str, lang_code: str = "hi-IN") -> bytes:
    body = {"text": text[:1400], "target_language_code": lang_code, "speaker": settings.sarvam_speaker,
            "model": settings.sarvam_tts_model}
    headers = {"api-subscription-key": settings.sarvam_api_key}
    r = httpx.post("https://api.sarvam.ai/text-to-speech", headers=headers, json=body, timeout=40)
    if r.status_code == 400 and "inputs" in r.text:
        body.pop("text")
        body["inputs"] = [text[:450]]
        r = httpx.post("https://api.sarvam.ai/text-to-speech", headers=headers, json=body, timeout=40)
    r.raise_for_status()
    audios = r.json().get("audios") or []
    if not audios:
        raise RuntimeError("no audio returned")
    return base64.b64decode(audios[0])


def synthesize(text: str, lang: str | None = None) -> tuple[str | None, str | None]:
    """Returns (audio_url, error). lang is an i18n code; languages Sarvam cannot speak get no voice note."""
    from .. import i18n

    if not text.strip():
        return None, "empty text"
    code = i18n.voice_code(lang)
    if code is None:
        return None, f"no Sarvam voice for {lang}"
    path = cache_path(f"{code}|{text}" if code != "hi-IN" else text)
    if path.exists():
        return url_for(path), None
    if not enabled():
        return None, "tts not configured" if not drills.tts_off else "tts switched off (failure drill)"
    last = None
    for attempt in range(3):
        try:
            path.write_bytes(_request(text, code))
            return url_for(path), None
        except Exception as e:  # noqa: BLE001
            last = e
            if isinstance(e, httpx.HTTPStatusError) and 400 <= e.response.status_code < 500 and e.response.status_code != 429:
                break
            time.sleep(0.5 * (2**attempt))
    log.warning("TTS failed: %s", last)
    return None, str(last)[:200]


def health() -> dict:
    if not settings.sarvam_api_key:
        return {"configured": False, "ok": False, "detail": "SARVAM_API_KEY is empty (browser voice is used instead)"}
    try:
        _request("नमस्ते")
        return {"configured": True, "ok": True, "detail": f"{settings.sarvam_tts_model}/{settings.sarvam_speaker}"}
    except Exception as e:  # noqa: BLE001
        return {"configured": True, "ok": False, "detail": str(e)[:300]}
