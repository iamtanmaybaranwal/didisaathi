"""Rule-based intent parser. Runs first (fast, free, works offline); the LLM is
only asked when the rules are unsure. Context = the question the agent is waiting on."""
from __future__ import annotations

import re
from datetime import date, timedelta

from .hindi_numbers import first_number, normalize, parse_numbers

YES = ["हां", "हा", "हाँ", "जी", "जी हां", "ठीक है", "ठीक", "मंजूर", "मंजूर है", "ok", "okay", "ओके", "yes", "haan",
       "han", "ha", "haa", "hanji", "ji", "कर दूंगी", "कर लूंगी", "कर देंगे", "बिल्कुल", "बिलकुल", "sure", "accept",
       "हां जी", "चलेगा", "theek hai", "thik hai", "manjoor", "le lungi", "ले लूंगी", "भेज दो", "भेजो", "पास"]
NO = ["नहीं", "नही", "ना", "no", "nahi", "nahin", "nai", "मना", "नहीं होगा", "नहीं हो पाएगा", "reject", "mat", "मत"]
# yes / no in other Indian languages, so a button-less reply still works without the AI
YES += ["ಹೌದು", "ಸರಿ", "ಆಯ್ತು", "ஆமா", "ஆம்", "சரி", "అవును", "సరే", "അതെ", "ശരി", "हो", "होय", "হ্যাঁ", "হ্যা",
        "ঠিক আছে", "હા", "બરાબર", "ਹਾਂ", "ਠੀਕ ਹੈ", "ହଁ", "ଠିକ ଅଛି", "ہاں", "جی", "ಓಕೆ", "சரி தான்"]
NO += ["ಇಲ್ಲ", "ಬೇಡ", "இல்லை", "வேண்டாம்", "లేదు", "వద్దు", "కాదు", "ഇല്ല", "വേണ്ട", "नाही", "না", "ના", "ਨਹੀਂ",
       "ନା", "ନାହିଁ", "نہیں"]
SICK = ["तबियत", "तबीयत", "बीमार", "बुखार", "अस्पताल", "hospital", "sick", "bimar", "beemar", "tabiyat",
        "शादी", "गांव जा", "बाहर जा", "नहीं कर पाऊंगी", "नहीं कर पाउंगी", "नहीं कर पाऊँगी", "नहीं कर सकती",
        "नहीं आ पाऊंगी", "नहीं आ पाउंगी", "नहीं बना पाऊंगी", "nahi kar paungi", "nahi kar paaungi", "nahi kar sakti",
        "nahi aa paungi", "छुट्टी", "chutti", "can't work", "cannot work", "not able to work"]
STATEMENT = ["हिसाब", "hisab", "hisaab", "statement", "कमाई", "कितना पैसा", "मेरा पैसा", "kitna paisa", "kamai", "पैसे कितने"]
MATERIAL = ["धागा", "कपडा खत्म", "सामान खत्म", "खत्म हो गया", "खत्म हो गई", "dhaga", "khatam", "सुई", "बटन खत्म"]
STATUS = ["स्टेटस", "status", "कहां तक", "कितना हुआ", "कब तक मिलेगा", "कब मिलेगा", "update", "अपडेट", "kahan tak"]
PROGRESS_WORDS = ["बने", "बना", "बनाए", "बनाये", "बन गए", "बन गये", "हो गए", "हो गये", "तैयार", "पीस", "थैले", "bane",
                  "banaye", "ban gaye", "ready", "done", "pieces", "pcs"]
ORDER_WORDS = ["चाहिए", "चाहिये", "ऑर्डर", "आर्डर", "order", "chahiye", "मंगाना", "भेजिए", "बनवाना", "need", "want",
               "require", "send me", "supply", "chaiye", "chahie", "mangwana", "banwana"]
# a quantity together with a product or a time is clearly an order, in any of these words
ORDER_SHAPE = ["थैल", "झोल", "पीस", "bag", "piece", "pcs", "jhol", "thail", "दिन", "din", "day", "week", "हफ्त",
               "तारीख", "tarikh", "date", "by"]


def _shape(text_n: str) -> bool:
    """A word starting like a product or a time ('bags', 'days', 'दिन')."""
    return any(re.search(r"(?:^|\s)" + re.escape(normalize(w)), text_n) for w in ORDER_SHAPE)
LEADER_PRICE_WORDS = ["₹", "रुपये", "रुपए", "रुपया", "rs", "rupee", "rupees", "rupaye", "rupay", "दाम", "रेट", "rate",
                      "price", "प्रति पीस", "per piece"]
CANCEL_WORDS = ["cancel", "रद्द", "कैंसल", "नहीं चाहिए", "नही चाहिए", "nahi chahiye", "nahin chahiye", "रहने दो",
                "rehne do", "rahne do", "don't want", "dont want", "not interested", "order band", "ऑर्डर बंद"]
HAGGLE_WORDS = ["महंगा", "मंहगा", "महँगा", "mehenga", "mehnga", "mahanga", "expensive", "costly", "too high", "very high",
                "so high", "high", "ज़्यादा है", "ज्यादा है", "zyada hai", "jyada hai", "kam karo", "कम करो", "कम कीजिए",
                "kam kijiye", "discount", "कम हो", "kam ho", "bargain", "मोलभाव", "less"]
PRICE_WORDS = ["₹", "रुपये", "रुपए", "rs", "rupees", "rupaye", "दाम", "रेट", "rate", "price", "कम कर", "कम करो", "में दो"]
EDIT_RE = re.compile(r"(\S+)\s+(?:दीदी\s+)?को\s+(\S+(?:\s+\S+)?)\s+(कम|ज्यादा|अधिक|और)")

YES_N = sorted({normalize(w) for w in YES}, key=len, reverse=True)
NO_N = sorted({normalize(w) for w in NO}, key=len, reverse=True)


def _has(text_n: str, words) -> bool:
    for w in words:
        wn = normalize(w)
        if re.search(r"(?:^|\s)" + re.escape(wn) + r"(?:$|\s)", text_n) or (len(wn) > 3 and wn in text_n):
            return True
    return False


def is_yes(text_n: str) -> bool:
    return _has(text_n, YES_N) and not _has(text_n, NO_N)


def is_no(text_n: str) -> bool:
    return _has(text_n, NO_N)


def _days(text_n: str) -> int | None:
    rng = re.search(r"(\d+)\s*(?:-|से|या|to|ya|/)\s*(\d+)\s*(?:दिन|din|days?)", text_n)
    if rng:
        return max(int(rng.group(1)), int(rng.group(2)))
    m = re.search(r"(\S+(?:\s\S+)?)\s+(?:दिन|din|days?)", text_n)
    if m:
        n = first_number(m.group(1))
        if n:
            return int(n["value"])
    if "हफ्ते" in text_n or "हफ्ता" in text_n or "week" in text_n:
        return 7
    if any(w in text_n for w in ("कल", "kal", "आज", "aaj", "today", "tomorrow")):
        return 1
    return None


def result(intent: str, confidence: float, **entities) -> dict:
    return {"intent": intent, "entities": {k: v for k, v in entities.items() if v is not None},
            "confidence": confidence, "source": "rules"}


AFFIRM_BY_CONTEXT = {
    "approval": "approve", "task_offer": "accept_task", "realloc_offer": "accept_task", "buyer_quote": "accept_quote",
    "extension_buyer": "approve", "dispatch_confirm": "approve", "qc_decision": "approve", "confirm_qty": "approve",
    "consent": "approve", "operator_confirm": "approve",
}
DENY_BY_CONTEXT = {
    "approval": "reject", "task_offer": "decline_task", "realloc_offer": "decline_task", "buyer_quote": "reject",
    "extension_buyer": "reject", "dispatch_confirm": "reject", "qc_decision": "reject", "confirm_qty": "reject",
    "consent": "reject", "operator_confirm": "reject",
}


def classify(text: str, *, role: str = "member", context: str | None = None) -> dict:
    """role: member | leader | buyer ; context: kind of the pending question, if any."""
    t = normalize(text)
    if not t:
        return result("other", 0.0)
    num = first_number(t)
    nums = parse_numbers(t)

    if role in ("member", "leader") and _has(t, STATEMENT):
        return result("ask_statement", 0.9)

    if role in ("member", "leader") and _has(t, SICK):
        return result("unavailable", 0.85, days=_days(t) or 2, reason=text.strip()[:200])

    if role == "leader":
        m = EDIT_RE.search(t)
        if m:
            n = first_number(m.group(2))
            if n:
                delta = int(n["value"]) * (-1 if m.group(3) == "कम" else 1)
                return result("edit_split", 0.85, member_name=m.group(1), delta=delta)
        if num is not None and _has(t, LEADER_PRICE_WORDS) and 1 <= num["value"] < 100000:
            return result("set_price", 0.85, price_rupees=num["value"])

    if role == "buyer" and _has(t, CANCEL_WORDS):
        return result("cancel_order", 0.85, reason=text.strip()[:200])

    if _has(t, STATUS) and context not in ("checkin", "capacity"):
        return result("ask_status", 0.8)

    if role in ("member", "leader") and _has(t, MATERIAL) and not (num and _has(t, ["बने", "बना", "bane"])):
        item = next((w for w in ["धागा", "कपडा", "सुई", "बटन", "सामान"] if w in t), "सामान")
        return result("material_issue", 0.8, item=item)

    # answers to a pending question
    if context in ("qc_decision", "rate_member") and num is not None and 1 <= num["value"] <= 5:
        return result("rate", 0.95, stars=int(num["value"]))
    if context in ("checkin", "capacity", "confirm_qty") and num is not None:
        intent = "report_capacity" if context == "capacity" else "report_progress"
        if context == "confirm_qty":
            intent = "report_progress"
        return result(intent, num["confidence"], qty=int(num["value"]))
    if context == "checkin" and is_no(t):
        return result("report_progress", 0.7, qty=0)
    if context == "capacity" and is_no(t):
        return result("decline_task", 0.8, reason=text.strip()[:200])

    if role == "buyer":
        if context in ("buyer_quote",) and num is not None and (_has(t, PRICE_WORDS) or num["value"] < 1000):
            if not is_yes(t):
                return result("counter_offer", 0.8, price_rupees=num["value"])
        if context in ("buyer_quote",) and num is None and _has(t, HAGGLE_WORDS):
            return result("reject", 0.85, reason=text.strip()[:200])
        if context is None and num is not None and _has(t, LEADER_PRICE_WORDS) and not _shape(t):
            return result("counter_offer", 0.8, price_rupees=num["value"])
        if (_has(t, ORDER_WORDS) or context == "order_details") and nums:
            return result("place_order", 0.85 if _shape(t) else 0.75 if context != "order_details" else 0.8)
        if nums and context is None and _shape(t):
            return result("place_order", 0.8)
        if _has(t, ["मिल गया", "मिल गए", "received", "delivered", "पहुंच गया"]):
            return result("confirm_delivery", 0.8)

    if context in AFFIRM_BY_CONTEXT:
        if is_no(t):
            return result(DENY_BY_CONTEXT[context], 0.9, reason=text.strip()[:200])
        if is_yes(t):
            return result(AFFIRM_BY_CONTEXT[context], 0.9)

    if role in ("member", "leader") and num is not None and _has(t, PROGRESS_WORDS):
        return result("report_progress", num["confidence"] if len(nums) == 1 else 0.6, qty=int(num["value"]))

    if is_yes(t):
        return result("approve", 0.6)
    if is_no(t):
        return result("reject", 0.6)
    if role == "buyer" and nums:
        return result("place_order", 0.5)
    return result("other", 0.3)


# ---------- order details from buyer text ----------

MONTHS = {"जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8,
          "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "अक्तूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12,
          "दिसम्बर": 12, "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
          "oct": 10, "nov": 11, "dec": 12}
MONTHS_N = {normalize(k): v for k, v in MONTHS.items()}


def extract_order(text: str, today: date, product_aliases: dict[str, list[str]]) -> dict:
    """Best-effort spec from a buyer message. Missing fields stay None."""
    t = normalize(text)
    out: dict = {"product_id": None, "qty": None, "deadline": None, "delivery_place": None}
    for pid, aliases in product_aliases.items():
        if any(normalize(a) in t for a in aliases if a):
            out["product_id"] = pid
            break

    deadline = None
    m = re.search(r"(\S+(?:\s\S+)?)\s+(?:दिन|din|days?)\s*(?:में|me|mein|के अंदर|tak|तक|in)?", t)
    if m:
        n = first_number(m.group(1))
        if n:
            deadline = today + timedelta(days=int(n["value"]))
    if deadline is None:
        m = re.search(r"(\d{1,2})\s*(?:तारीख|tarikh|tareekh|th|st|nd|rd)?\s*(\S+)?\s*(?:तक|tak|by)?", t)
        mm = re.search(r"(\d{1,2})\s*(?:तारीख|tarikh|tareekh)", t)
        if mm:
            day = int(mm.group(1))
            month = today.month
            mon = next((v for k, v in MONTHS_N.items() if k in t), None)
            if mon:
                month = mon
            year = today.year
            try:
                d = date(year, month, day)
                if d <= today:
                    d = date(year + (1 if month == 12 or mon else 0), (month % 12) + (0 if mon else 1), day) if not mon else date(year + 1, month, day)
                deadline = d
            except ValueError:
                deadline = None
        elif m and m.group(2) and normalize(m.group(2)) in MONTHS_N:
            try:
                d = date(today.year, MONTHS_N[normalize(m.group(2))], int(m.group(1)))
                deadline = d if d > today else date(today.year + 1, d.month, d.day)
            except ValueError:
                pass
    if deadline is None and ("हफ्ते" in t or "week" in t):
        n = first_number(t.split("हफ्ते")[0].split("week")[0][-12:])
        deadline = today + timedelta(days=7 * int(n["value"]) if n and n["value"] < 10 else 7)
    out["deadline"] = deadline

    # quantity = the first number that is not the day count / date
    deadline_tokens = set()
    if m and m.group(1):
        deadline_tokens.add(normalize(m.group(1)))
    for n in parse_numbers(t):
        v = n["value"]
        if deadline is not None and (today + timedelta(days=int(v)) == deadline or (deadline.day == v and v <= 31 and len(parse_numbers(t)) > 1)):
            continue
        if v >= 1:
            out["qty"] = int(v)
            break
    pm = re.search(r"(?:डिलीवरी|delivery|पहुंचाना|भेजना)\s+(\S+(?:\s\S+)?)\s*(?:में|पर|tak|तक)?", t)
    if pm:
        out["delivery_place"] = pm.group(1)
    return out
