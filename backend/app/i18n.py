"""Languages. Every message is written in Hindi (templates.py) and translated for a didi or buyer who chose another
language. Translation uses Sarvam (22 Indian languages, about 1 second) or else Gemini, and is cached; voice uses
Sarvam where it supports the language. If translation fails, the Hindi text is sent and labelled, so nothing is lost."""
from __future__ import annotations

import logging
import threading

log = logging.getLogger("didi.i18n")

# code, English name, native name, Sarvam voice code (None = text only, browser voice may still read it)
LANGUAGES: list[tuple[str, str, str, str | None]] = [
    ("hi", "Hindi", "हिन्दी", "hi-IN"),
    ("en", "English", "English", "en-IN"),
    ("kn", "Kannada", "ಕನ್ನಡ", "kn-IN"),
    ("ta", "Tamil", "தமிழ்", "ta-IN"),
    ("te", "Telugu", "తెలుగు", "te-IN"),
    ("ml", "Malayalam", "മലയാളം", "ml-IN"),
    ("tcy", "Tulu", "ತುಳು", None),
    ("mr", "Marathi", "मराठी", "mr-IN"),
    ("gu", "Gujarati", "ગુજરાતી", "gu-IN"),
    ("bn", "Bengali", "বাংলা", "bn-IN"),
    ("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa-IN"),
    ("or", "Odia", "ଓଡ଼ିଆ", "od-IN"),
    ("as", "Assamese", "অসমীয়া", None),
    ("ur", "Urdu", "اردو", None),
    ("gom", "Konkani", "कोंकणी", None),
    ("mai", "Maithili", "मैथिली", None),
    ("bho", "Bhojpuri", "भोजपुरी", None),
    ("awa", "Awadhi", "अवधी", None),
    ("hne", "Chhattisgarhi", "छत्तीसगढ़ी", None),
    ("mwr", "Marwari", "मारवाड़ी", None),
    ("sa", "Sanskrit", "संस्कृतम्", None),
    ("ne", "Nepali", "नेपाली", None),
    ("sd", "Sindhi", "سنڌي", None),
    ("ks", "Kashmiri", "کٲشُر", None),
    ("doi", "Dogri", "डोगरी", None),
    ("mni-Mtei", "Manipuri", "ꯃꯤꯇꯩꯂꯣꯟ", None),
    ("sat", "Santali", "ᱥᱟᱱᱛᱟᱲᱤ", None),
    ("lus", "Mizo", "Mizo ṭawng", None),
    ("brx", "Bodo", "बड़ो", None),
]
BY_CODE = {c: (en, native, voice) for c, en, native, voice in LANGUAGES}
DEFAULT = "hi"

# Sarvam's translator (fast, ~1 s) covers the 22 scheduled Indian languages; Gemini covers the rest
SARVAM = {"hi": "hi-IN", "en": "en-IN", "kn": "kn-IN", "ta": "ta-IN", "te": "te-IN", "ml": "ml-IN", "mr": "mr-IN",
          "gu": "gu-IN", "bn": "bn-IN", "pa": "pa-IN", "or": "od-IN", "as": "as-IN", "ur": "ur-IN", "gom": "kok-IN",
          "mai": "mai-IN", "sa": "sa-IN", "ne": "ne-IN", "sd": "sd-IN", "ks": "ks-IN", "doi": "doi-IN",
          "mni-Mtei": "mni-IN", "sat": "sat-IN", "brx": "brx-IN"}

_cache: dict[tuple[str, str], str] = {}
_lock = threading.Lock()

SYSTEM = """You translate short WhatsApp messages for women in self-help groups in India.
Translate the Hindi message into {native} ({english}), in simple everyday words a village woman would use.
Keep unchanged: numbers, ₹ amounts, dates, people's names, links, and words in CAPITALS (like TEST MODE, SIMULATED).
Reply with the translation only."""


def valid(code: str | None) -> bool:
    return bool(code) and code in BY_CODE


def voice_code(code: str | None) -> str | None:
    return BY_CODE.get(code or DEFAULT, (None, None, None))[2]


def translate(text: str, code: str | None) -> tuple[str, bool]:
    """(text in the chosen language, translated?). Hindi or unknown languages come back unchanged."""
    code = code or DEFAULT
    if code == DEFAULT or code not in BY_CODE or not text.strip():
        return text, code == DEFAULT
    key = (code, text)
    with _lock:
        if key in _cache:
            return _cache[key], True
    out = _sarvam(text, "hi-IN", SARVAM[code]) if code in SARVAM else None
    if not out:
        out = _gemini(text, code)
    if not out:
        return text, False
    with _lock:
        if len(_cache) > 5000:
            _cache.clear()
        _cache[key] = out
    return out, True


def to_hindi(text: str, code: str | None) -> str | None:
    """A reply in another language, in Hindi, so the rule-based understanding works for every language."""
    code = code or DEFAULT
    if code == DEFAULT or not text.strip() or not any(ch.isalpha() for ch in text):
        return None
    key = ("→hi", text)
    with _lock:
        if key in _cache:
            return _cache[key]
    out = _sarvam(text, "auto", "hi-IN")
    if not out:
        from .integrations import llm

        if llm.available() and not llm.busy():
            try:
                out = llm.generate_text("Translate this message into simple Hindi (Devanagari). Keep numbers as digits. "
                                        "Reply with the translation only.", [text], fast=True, timeout=10).strip()
            except Exception as e:  # noqa: BLE001
                log.warning("translation to Hindi failed: %s", e)
    if out:
        with _lock:
            _cache[key] = out
    return out or None


def _sarvam(text: str, src: str, dst: str) -> str | None:
    from .config import settings

    if not settings.sarvam_api_key:
        return None
    import httpx

    model = "mayura:v1" if src == "auto" else "sarvam-translate:v1"
    try:
        r = httpx.post("https://api.sarvam.ai/translate", headers={"api-subscription-key": settings.sarvam_api_key},
                       json={"input": text[:1900], "source_language_code": src, "target_language_code": dst,
                             "model": model}, timeout=10)
        if r.status_code >= 400:
            log.warning("sarvam translate %s→%s: %s %s", src, dst, r.status_code, r.text[:150])
            return None
        return (r.json().get("translated_text") or "").strip() or None
    except Exception as e:  # noqa: BLE001
        log.warning("sarvam translate failed: %s", e)
        return None


def _gemini(text: str, code: str) -> str | None:
    from .integrations import llm

    if not llm.available() or llm.busy():
        return None
    en, native, _ = BY_CODE[code]
    try:
        return llm.generate_text(SYSTEM.format(native=native, english=en), [text], fast=True, timeout=10).strip() or None
    except Exception as e:  # noqa: BLE001
        log.warning("translation to %s failed: %s", code, e)
        return None


def options() -> list[dict]:
    return [{"code": c, "english": en, "native": native, "voice": bool(v)} for c, en, native, v in LANGUAGES]
