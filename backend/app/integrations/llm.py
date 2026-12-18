"""One LLM interface. Provider: Google Gemini (free tier) over its REST API.

Swap providers by changing this file only. The LLM never does money arithmetic.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import time
from dataclasses import dataclass

import httpx

from ..config import drills, settings

log = logging.getLogger("didi.llm")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(Exception):
    pass


@dataclass
class Blob:
    data: bytes
    mime_type: str


_busy_until = 0.0
BUSY_COOLDOWN = 60.0


def available() -> bool:
    return settings.gemini_enabled and not drills.llm_off and settings.llm_provider == "gemini"


def busy() -> bool:
    """True for a minute after Gemini was overloaded or timed out: callers use their fallback at once."""
    return time.time() < _busy_until


def _parts(items: list) -> list[dict]:
    parts = []
    for it in items:
        if isinstance(it, Blob):
            parts.append({"inline_data": {"mime_type": it.mime_type, "data": base64.b64encode(it.data).decode()}})
        else:
            parts.append({"text": str(it)})
    return parts


def _call(system: str, items: list, *, json_mode: bool, fast: bool, timeout: float, retries: int = 2) -> str:
    """Try the preferred model, then the other Gemini model when the first is overloaded (429/503)."""
    global _busy_until
    if not available():
        raise LLMError("LLM not configured or switched off")
    if busy():
        raise LLMError("gemini busy: using the fallback for a minute")
    first = settings.gemini_fast_model if fast else settings.gemini_model
    second = settings.gemini_model if fast else settings.gemini_fast_model
    if fast:
        retries = 1
    try:
        return _call_model(first, system, items, json_mode=json_mode, timeout=timeout, retries=retries)
    except LLMError as e:
        overloaded = bool(re.match(r"gemini (429|5\d\d)", str(e))) or "timed out" in str(e).lower()
        if second == first or not overloaded:
            raise
        log.warning("%s busy (%s); trying %s", first, str(e)[:60], second)
        try:
            return _call_model(second, system, items, json_mode=json_mode, timeout=timeout, retries=1)
        except LLMError as e2:
            if re.match(r"gemini (429|5\d\d)", str(e2)) or "timed out" in str(e2).lower():
                _busy_until = time.time() + BUSY_COOLDOWN
                log.warning("gemini overloaded: rules and fallbacks only for %ss", int(BUSY_COOLDOWN))
            raise


def _call_model(model: str, system: str, items: list, *, json_mode: bool, timeout: float, retries: int) -> str:
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": _parts(items)}],
        "generationConfig": {"temperature": 0.2},
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = httpx.post(
                GEMINI_URL.format(model=model),
                headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"},
                json=body,
                timeout=timeout,
            )
            if r.status_code in (429, 500, 502, 503, 504):
                raise LLMError(f"gemini {r.status_code}: {r.text[:200]}")
            if r.status_code >= 400:
                # bad request / bad key / unknown model: retrying will not help
                raise LLMError(f"gemini {r.status_code}: {r.text[:300]}")
            data = r.json()
            cands = data.get("candidates") or []
            if not cands:
                raise LLMError(f"gemini returned no candidates: {json.dumps(data)[:200]}")
            text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []) if not p.get("thought"))
            if not text.strip():
                raise LLMError("gemini returned empty text")
            return text
        except (httpx.HTTPError, LLMError) as e:
            last_err = e
            msg = str(e)
            if isinstance(e, LLMError) and re.match(r"gemini 4(0[0-4])", msg):
                break
            if attempt < retries - 1:
                time.sleep(0.6 * (2**attempt))
    raise LLMError(str(last_err))


def generate_json(system: str, items: list, *, fast: bool = False, timeout: float = 30) -> dict:
    text = _call(system, items, json_mode=True, fast=fast, timeout=timeout)
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise LLMError(f"not JSON: {text[:200]}")
        out = json.loads(m.group(0))
    if isinstance(out, list) and out:
        out = out[0]
    if not isinstance(out, dict):
        raise LLMError("JSON was not an object")
    return out


def generate_text(system: str, items: list, *, fast: bool = False, timeout: float = 30) -> str:
    return _call(system, items, json_mode=False, fast=fast, timeout=timeout).strip()


def transcribe(audio: bytes, mime_type: str) -> str:
    """Speech-to-text fallback using Gemini's audio understanding."""
    return generate_text(
        "You transcribe short Hindi/Hinglish voice notes from rural women in Bihar. "
        "Return only the transcript in Devanagari. Write numbers as digits. No commentary.",
        [Blob(audio, mime_type), "Transcribe this voice note."],
        fast=True,
        timeout=40,
    )


def health() -> dict:
    if not settings.gemini_api_key:
        return {"configured": False, "ok": False, "detail": "GEMINI_API_KEY is empty"}
    try:
        t = generate_text("Reply with the single word: ok", ["ping"], fast=True, timeout=20)
        return {"configured": True, "ok": True, "detail": f"{settings.gemini_fast_model}: {t[:20]}"}
    except Exception as e:  # noqa: BLE001
        return {"configured": True, "ok": False, "detail": str(e)[:300]}
