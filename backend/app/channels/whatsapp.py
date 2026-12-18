"""WhatsApp Cloud API (Meta). Real channel for the leader, the buyer and one member in the demo."""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from pathlib import Path

import httpx

from ..config import drills, settings
from .base import Button, ChannelError, InboundMessage

log = logging.getLogger("didi.whatsapp")
name = "whatsapp"


def _base() -> str:
    return f"https://graph.facebook.com/{settings.whatsapp_api_version}"


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.whatsapp_token}"}


AUTH_PAUSE_SECONDS = 6 * 3600  # a bad token never fixes itself: it needs a new token and a restart
_auth_failed_until = 0.0
_auth_error = ""


class AuthError(ChannelError):
    """The access token is expired or invalid: retrying will not help."""


def enabled() -> bool:
    return settings.whatsapp_enabled and not drills.whatsapp_off and not auth_paused()


def auth_paused() -> bool:
    return time.time() < _auth_failed_until


def auth_status() -> str:
    return _auth_error if auth_paused() else ""


def _check(r: httpx.Response, what: str) -> None:
    """Raise on errors; an auth failure pauses WhatsApp for 10 minutes so messages go to the simulator at once."""
    global _auth_failed_until, _auth_error
    if r.status_code < 400:
        return
    if r.status_code in (401, 403) or '"code":190' in r.text.replace(" ", ""):
        _auth_failed_until = time.time() + AUTH_PAUSE_SECONDS
        _auth_error = "WhatsApp token expired or invalid: messages go to the simulator. Put a new WHATSAPP_TOKEN in .env and restart."
        log.warning("%s auth failed (%s); WhatsApp paused for %ss", what, r.status_code, AUTH_PAUSE_SECONDS)
        raise AuthError(f"{what} {r.status_code}: token expired or invalid")
    raise ChannelError(f"{what} {r.status_code}: {r.text[:300]}")


def check_token() -> bool:
    """At startup: if the token is expired, pause WhatsApp now so no message waits on a failing call."""
    if not settings.whatsapp_enabled:
        return False
    try:
        r = httpx.get(f"{_base()}/{settings.whatsapp_phone_number_id}", headers=_headers(),
                      params={"fields": "id"}, timeout=8)
        _check(r, "whatsapp token check")
        return True
    except AuthError:
        return False
    except Exception as e:  # noqa: BLE001  (network trouble: try again when a message is sent)
        log.info("whatsapp token check skipped: %s", e)
        return True


def _post_message(body: dict) -> str:
    r = httpx.post(f"{_base()}/{settings.whatsapp_phone_number_id}/messages", headers=_headers(),
                   json={"messaging_product": "whatsapp", **body}, timeout=20)
    _check(r, "whatsapp")
    msgs = r.json().get("messages") or [{}]
    return msgs[0].get("id", "")


def _upload_audio(path: Path) -> str:
    with path.open("rb") as f:
        r = httpx.post(
            f"{_base()}/{settings.whatsapp_phone_number_id}/media",
            headers=_headers(),
            data={"messaging_product": "whatsapp", "type": "audio/ogg"},
            files={"file": (path.name, f, "audio/ogg")},
            timeout=40,
        )
    _check(r, "whatsapp media")
    return r.json()["id"]


def send(to: str, text: str, audio_file: Path | None, buttons: list[Button], image_link: str | None = None) -> str:
    if not enabled():
        raise ChannelError("whatsapp not configured or switched off")
    if not to:
        raise ChannelError("no phone number")
    if image_link:  # e.g. a didi's product photo shown to the leader; needs a public https URL
        try:
            _post_message({"to": to, "type": "image", "image": {"link": image_link}})
        except AuthError:
            raise
        except ChannelError as e:  # the text below still carries the message
            log.warning("photo failed, sending text only: %s", e)
    if audio_file is not None:
        try:
            media_id = _upload_audio(audio_file)
            _post_message({"to": to, "type": "audio", "audio": {"id": media_id}})
        except AuthError:
            raise
        except ChannelError as e:  # the text below still carries the message
            log.warning("voice note failed, sending text only: %s", e)
    if len(buttons) > 3:  # WhatsApp allows 3 reply buttons; more choices (e.g. 1-5 stars) go in a list
        body_text = text if len(text) <= 1000 else text[:997] + "…"
        return _post_message({
            "to": to,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": body_text},
                "action": {"button": "चुनिए", "sections": [{"title": "विकल्प", "rows": [
                    {"id": b.id[:200], "title": b.title[:24]} for b in buttons[:10]]}]},
            },
        })
    if buttons:
        body_text = text if len(text) <= 1000 else text[:997] + "…"
        return _post_message({
            "to": to,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body_text},
                "action": {"buttons": [{"type": "reply", "reply": {"id": b.id[:256], "title": b.title[:20]}}
                                       for b in buttons[:3]]},
            },
        })
    return _post_message({"to": to, "type": "text", "text": {"body": text[:4096], "preview_url": False}})


def verify_signature(body: bytes, header: str | None) -> bool:
    if not settings.whatsapp_app_secret:
        return True  # not configured: accept (documented in README)
    if not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(settings.whatsapp_app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, header.split("=", 1)[1])


def parse_inbound(payload: dict) -> list[InboundMessage]:
    out: list[InboundMessage] = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for m in value.get("messages", []) or []:
                t = m.get("type")
                base = dict(channel="whatsapp", from_phone=m.get("from"), external_id=f"wa:{m.get('id')}", raw=m)
                if t == "text":
                    out.append(InboundMessage(kind="text", text=m.get("text", {}).get("body", ""), **base))
                elif t in ("audio", "voice"):
                    a = m.get("audio") or m.get("voice") or {}
                    out.append(InboundMessage(kind="audio", media_id=a.get("id"), media_mime=a.get("mime_type", "audio/ogg"), **base))
                elif t == "image":
                    im = m.get("image", {})
                    out.append(InboundMessage(kind="image", media_id=im.get("id"), media_mime=im.get("mime_type", "image/jpeg"),
                                              text=im.get("caption", ""), **base))
                elif t == "interactive":
                    ia = m.get("interactive") or {}
                    br = ia.get("button_reply") or ia.get("list_reply") or {}
                    out.append(InboundMessage(kind="button", button_id=br.get("id"), text=br.get("title", ""), **base))
                elif t == "button":
                    b = m.get("button") or {}
                    out.append(InboundMessage(kind="button", button_id=b.get("payload"), text=b.get("text", ""), **base))
                else:
                    out.append(InboundMessage(kind="text", text="", **base))
    return out


def download_media(media_id: str) -> tuple[bytes, str]:
    r = httpx.get(f"{_base()}/{media_id}", headers=_headers(), timeout=20)
    if r.status_code >= 400:
        raise ChannelError(f"media lookup {r.status_code}: {r.text[:200]}")
    info = r.json()
    r2 = httpx.get(info["url"], headers=_headers(), timeout=40)
    if r2.status_code >= 400:
        raise ChannelError(f"media download {r2.status_code}")
    return r2.content, info.get("mime_type", "application/octet-stream")


def health() -> dict:
    if not settings.whatsapp_enabled:
        return {"configured": False, "ok": False, "detail": "WHATSAPP_TOKEN / WHATSAPP_PHONE_NUMBER_ID empty (simulator only)"}
    try:
        r = httpx.get(f"{_base()}/{settings.whatsapp_phone_number_id}", headers=_headers(), timeout=15)
        if r.status_code >= 400:
            return {"configured": True, "ok": False, "detail": f"{r.status_code}: {r.text[:200]} (token expired? temp tokens last 24h)"}
        j = r.json()
        return {"configured": True, "ok": True, "detail": j.get("display_phone_number") or j.get("id")}
    except Exception as e:  # noqa: BLE001
        return {"configured": True, "ok": False, "detail": str(e)[:200]}
