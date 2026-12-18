"""Languages. Every message is written in Hindi (templates.py) and translated for a didi or buyer who chose another
language. Translation uses Gemini and is cached; voice uses Sarvam where it supports the language. Without a Gemini
key, or if translation fails, the Hindi text is sent and labelled, so nothing is ever lost."""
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
    from .integrations import llm

    if not llm.available():
        return text, False
    en, native, _ = BY_CODE[code]
    try:
        out = llm.generate_text(SYSTEM.format(native=native, english=en), [text], fast=True, timeout=20).strip()
    except Exception as e:  # noqa: BLE001
        log.warning("translation to %s failed: %s", code, e)
        return text, False
    if not out:
        return text, False
    with _lock:
        if len(_cache) > 5000:
            _cache.clear()
        _cache[key] = out
    return out, True


def options() -> list[dict]:
    return [{"code": c, "english": en, "native": native, "voice": bool(v)} for c, en, native, v in LANGUAGES]
