"""Hindi / Hinglish number words to digits.

"बारह" -> 12, "डेढ़ दर्जन" -> 18, "दो दर्जन" -> 24, "पाँच सौ" -> 500, "ढाई सौ" -> 250,
"सवा सौ" -> 125, "५००" -> 500, "baarah" -> 12.
"""
from __future__ import annotations

import re
import unicodedata

NUKTA = "़"
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_WORDS_1_100 = """
एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस
छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस
उनचास पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरेसठ चौंसठ
पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर
उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानबे बानबे
तिरानबे चौरानबे पचानबे छियानबे सत्तानबे अट्ठानबे निन्यानबे
""".split()

_VARIANTS = {
    "पाँच": 5, "पान्च": 5, "छः": 6, "छे": 6, "छै": 6, "पन्द्रह": 15, "सतरह": 17, "अठ्ठारह": 18, "बाइस": 22,
    "तेइस": 23, "अठाईस": 28, "अठाइस": 28, "चवालिस": 44, "उनसाठ": 59, "बासठ": 62, "निन्नानवे": 99,
    "निन्यानवे": 99, "सौ": 100,
    # romanised Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhah": 6, "chhe": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "gyaarah": 11, "barah": 12, "baarah": 12,
    "terah": 13, "chaudah": 14, "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19,
    "bees": 20, "bis": 20, "pachchees": 25, "pachis": 25, "tees": 30, "chalis": 40, "chaalis": 40,
    "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
    # english
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
}

_FRACTIONS = {"आधा": 0.5, "आधे": 0.5, "डेढ": 1.5, "ढाई": 2.5, "dedh": 1.5, "dhai": 2.5, "adha": 0.5}
_PREFIX = {"सवा": 0.25, "पौने": -0.25, "sawa": 0.25, "paune": -0.25}
_MULT = {"दर्जन": 12, "दरजन": 12, "सौ": 100, "हजार": 1000, "dozen": 12, "darjan": 12, "sau": 100,
         "hazar": 1000, "hazaar": 1000, "hundred": 100, "thousand": 1000, "लाख": 100000, "lakh": 100000}


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "").translate(DEV_DIGITS).lower()
    t = t.replace(NUKTA, "").replace("ँ", "ं")
    # decomposed nukta letters (क़ ख़ ग़ ज़ ड़ ढ़ फ़) were folded by removing U+093C; also fold precomposed ones
    for a, b in {"क़": "क", "ख़": "ख", "ग़": "ग", "ज़": "ज", "ड़": "ड", "ढ़": "ढ", "फ़": "फ", "य़": "य"}.items():
        t = t.replace(unicodedata.normalize("NFC", a), b)
    t = re.sub(r"[।॥,!?\"'“”‘’()\[\]:;]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


WORDS: dict[str, float] = {}
for i, w in enumerate(_WORDS_1_100, start=1):
    WORDS[normalize(w)] = i
for w, v in _VARIANTS.items():
    if v != 100:
        WORDS[normalize(w)] = v
MULT = {normalize(k): v for k, v in _MULT.items()}
FRACTIONS = {normalize(k): v for k, v in _FRACTIONS.items()}
PREFIX = {normalize(k): v for k, v in _PREFIX.items()}

_NUM_RE = re.compile(r"^(?:₹|rs\.?)?(\d+(?:\.\d+)?)(?:/-)?$")


def _as_number(v: float):
    return int(v) if float(v).is_integer() else v


def parse_numbers(text: str) -> list[dict]:
    """All numbers in the text, in order: [{"value", "confidence", "kind"}]."""
    tokens = normalize(text).split()
    out: list[dict] = []
    total = 0.0
    cur: float | None = None
    used_words = False
    last_was_mult = 0
    prefix = 0.0

    def flush():
        nonlocal total, cur, used_words, last_was_mult
        if cur is not None or total:
            val = total + (cur or 0)
            out.append({"value": _as_number(val), "confidence": 0.85 if used_words else 0.95,
                        "kind": "words" if used_words else "digits"})
        total, cur, used_words, last_was_mult = 0.0, None, False, 0

    for tok in tokens:
        tok_clean = re.sub(r"(पीस|थैले|थैला|pcs|pieces?)$", "", tok) or tok
        m = _NUM_RE.match(tok_clean)
        if tok in PREFIX:
            if cur is not None and not last_was_mult:
                flush()
            prefix = PREFIX[tok]
            continue
        if tok in MULT:
            mult = MULT[tok]
            used_words = True
            if cur is None and prefix:
                cur = 1 + prefix
                prefix = 0.0
            base = cur if cur is not None else 1
            if mult >= 1000:
                total += base * mult
                cur = None
            else:
                cur = base * mult
            last_was_mult = mult
            continue
        val = None
        is_word = False
        if m:
            val = float(m.group(1))
        elif tok in WORDS:
            val, is_word = float(WORDS[tok]), True
        elif tok in FRACTIONS:
            val, is_word = FRACTIONS[tok], True
        if val is None:
            flush()
            prefix = 0.0
            continue
        if prefix:
            val += prefix
            prefix = 0.0
        if cur is not None or total:
            if last_was_mult and val < last_was_mult:
                cur = (cur or 0) + val
                used_words = used_words or is_word
                last_was_mult = 0
                continue
            flush()
        cur = val
        used_words = is_word
        last_was_mult = 0
    flush()
    return out


def first_number(text: str) -> dict | None:
    nums = parse_numbers(text)
    if not nums:
        return None
    best = dict(nums[0])
    if len(nums) > 1:
        best["confidence"] = min(best["confidence"], 0.6)
    return best
