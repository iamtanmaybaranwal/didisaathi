"""send_message / ask_member: the only way the agent talks to people.

Voice + the same text + up to 3 buttons. WhatsApp failures retry 3x with backoff, then fall
back to the simulator so the order never stalls."""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from ... import audit, clock, i18n
from ...bus import bus
from ...channels import ivr_mock, simulator, whatsapp
from ...channels.base import Button
from ...config import settings
from ...db.models import Ask, Buyer, Member, Message
from ...voice import audio, tts
from ..runtime import trace
from . import asks as asks_tool


def message_dict(m: Message) -> dict:
    return {
        "id": m.id, "direction": m.direction, "channel": m.channel, "party_type": m.party_type,
        "member_id": m.member_id, "buyer_id": m.buyer_id, "text": m.text, "audio_url": m.audio_url,
        "image_url": m.image_url, "transcript": m.transcript, "intent": m.intent, "entities": m.entities or {},
        "buttons": m.buttons or [], "labels": m.labels or [], "ask_id": m.ask_id, "order_id": m.order_id,
        "status": m.status, "at": m.at.isoformat() if m.at else None, "lang": (m.entities or {}).get("lang") or "hi",
    }


def party_key(p: Member | Buyer) -> str:
    return f"member:{p.id}" if isinstance(p, Member) else f"buyer:{p.id}"


def buttons_for(party: Member | Buyer, ask: Ask | None) -> list[dict]:
    btns: list[dict] = []
    if ask is not None:
        if ask.kind == "checkin":
            daily = int(ask.payload.get("daily", 0) or 0)
            btns.append({"id": f"ask:{ask.id}:num:{daily}", "title": f"{daily} बने"})
            btns.append({"id": f"ask:{ask.id}:num:0", "title": "आज 0"})
        elif ask.kind == "qc_decision":  # the leader rates the photo, 1-5 stars
            for n, label in ((5, "बहुत बढ़िया"), (4, "अच्छा"), (3, "ठीक"), (2, "दोबारा बनाओ"), (1, "दोबारा बनाओ")):
                btns.append({"id": f"ask:{ask.id}:num:{n}", "title": f"{n} ⭐ {label}"})
            return btns
        elif ask.kind == "capacity":
            cur = int(ask.payload.get("current", 0) or 0)
            btns.append({"id": f"ask:{ask.id}:num:{cur}", "title": f"रोज़ {cur}"})
            btns.append({"id": f"ask:{ask.id}:no", "title": "इस बार नहीं"})
        else:
            btns.append({"id": f"ask:{ask.id}:yes", "title": "हाँ"})
            btns.append({"id": f"ask:{ask.id}:no", "title": "नहीं"})
    if isinstance(party, Member) and len(btns) < 3:
        btns.append({"id": "statement", "title": "मेरा हिसाब"})
    return btns


def _public_link(url: str | None) -> str | None:
    if not url:
        return None
    if url.startswith("https://"):
        return url
    base = settings.public_base_url.rstrip("/")
    return f"{base}{url}" if base.startswith("https://") and url.startswith("/") else None


def _local_links(text: str) -> str:
    """On the simulator, links to this app open on whatever address the page is on (ngrok may be off)."""
    base = settings.public_base_url.rstrip("/")
    return text.replace(base + "/", "/") if base and text else text


def _send_whatsapp(m: Message, party: Member | Buyer, voice: bool) -> None:
    audio_file = None
    if voice and tts.enabled():
        url, err = tts.synthesize(m.text, (m.entities or {}).get("lang"))
        if url:
            m.audio_url = url
            try:
                audio_file = audio.to_ogg_opus(settings.media_dir / url.removeprefix("/media/"))
            except Exception as e:  # noqa: BLE001
                trace("fallback", "tts_to_ogg", {"message": m.id}, {"error": str(e)[:200]}, status="fallback")
        elif err:
            trace("fallback", "tts", {"message": m.id}, {"error": err, "fallback": "text only"}, status="fallback")
    last = None
    for attempt in range(3):
        try:
            ext = whatsapp.send(party.phone, m.text, audio_file, [Button(**b) for b in m.buttons],
                                image_link=_public_link(m.image_url))
            m.entities = {**(m.entities or {}), "wa_message_id": ext}
            return
        except whatsapp.AuthError as e:
            raise RuntimeError(f"whatsapp token problem, not retrying: {e}") from e
        except Exception as e:  # noqa: BLE001
            last = e
            trace("retry", "whatsapp_send", {"message": m.id, "attempt": attempt + 1}, {"error": str(e)[:200]},
                  status="retry")
            time.sleep(0.3 * (2**attempt))
    raise RuntimeError(f"whatsapp failed 3x: {last}")


def send(s: Session, party: Member | Buyer, text: str, *, order_id: str | None = None, ask: Ask | None = None,
         labels: list[str] | None = None, voice: bool = True, buttons: list[dict] | None = None,
         image_url: str | None = None) -> Message:
    ptype = "member" if isinstance(party, Member) else "buyer"
    channel = party.channel or "simulator"
    lbls = list(labels or [])
    if channel == "whatsapp" and not (whatsapp.enabled() and party.phone):
        channel = "simulator"
        if whatsapp.auth_paused():
            lbls.append("FALLBACK: WhatsApp token expired → simulator")
    btns = buttons if buttons is not None else buttons_for(party, ask)
    lang = getattr(party, "language", None) or i18n.DEFAULT
    hi_text = text
    if lang != i18n.DEFAULT:
        text, ok = i18n.translate(text, lang)
        if ok:
            btns = [{**b, "title": i18n.translate(b["title"], lang)[0].strip().rstrip(".।")} for b in btns]
        else:
            lbls.append("अनुवाद नहीं हो पाया · Hindi")
    if channel == "ivr":
        lbls.append(ivr_mock.LABEL)
    m = Message(direction="out", channel=channel, party_type=ptype, member_id=party.id if ptype == "member" else None,
                buyer_id=party.id if ptype == "buyer" else None, phone=party.phone, text=text, buttons=btns, labels=lbls,
                image_url=image_url,
                ask_id=ask.id if ask else None, order_id=order_id, at=clock.now(),
                entities={"lang": lang, "hi_text": hi_text} if text != hi_text else {"lang": lang})
    s.add(m)
    s.flush()
    if channel == "whatsapp":
        try:
            _send_whatsapp(m, party, voice)
        except Exception as e:  # noqa: BLE001
            m.channel = "simulator"
            m.status = "fallback"
            m.labels = [*m.labels, "FALLBACK: WhatsApp → simulator"]
            trace("fallback", "whatsapp_to_simulator", {"to": party.name}, {"error": str(e)[:200]}, status="fallback")
    if m.channel != "whatsapp":
        m.text = _local_links(m.text)
    payload = message_dict(m)
    key = party_key(party)
    if m.channel == "ivr":
        ivr_mock.send(key, payload)
    else:
        simulator.send(key, payload)
    trace("message", f"send_message → {ptype}", {"to": party.name, "ask": ask.kind if ask else None},
          {"text": text, "channel": m.channel, "buttons": [b["title"] for b in btns]}, order_id=order_id)
    audit.append(s, actor="agent", action="message.sent", entity="message", entity_id=m.id,
                 data={"to": key, "channel": m.channel, "order_id": order_id, "text": text})
    from .. import autopilot

    autopilot.on_outbound(s, party, ask, m)
    return m


def ask(s: Session, party: Member | Buyer, kind: str, text: str, *, order_id: str | None = None,
        ref_id: str | None = None, payload: dict | None = None, labels: list[str] | None = None,
        image_url: str | None = None) -> Ask:
    """ask_member: send a question and remember that we are waiting for the answer."""
    a = asks_tool.create(s, party, kind, order_id=order_id, ref_id=ref_id, payload=payload)
    send(s, party, text, order_id=order_id, ask=a, labels=labels, image_url=image_url)
    return a


def publish_inbound(m: Message, key: str) -> None:
    bus.publish("sim_message", {"party": key, "message": message_dict(m)})
