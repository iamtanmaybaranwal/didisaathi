"""Intent parsing: rules first, Gemini when the rules are unsure, then read-back when still unsure."""
from __future__ import annotations

import logging
from datetime import date

from ..integrations import llm
from . import rules

log = logging.getLogger("didi.nlu")
CONFIDENT = 0.75

MEMBER_INTENTS = ["accept_task", "decline_task", "report_progress", "report_capacity", "unavailable", "material_issue",
                  "ask_statement", "approve", "reject", "ask_status", "edit_split", "set_price", "other"]
BUYER_INTENTS = ["place_order", "accept_quote", "counter_offer", "cancel_order", "ask_status", "confirm_delivery",
                 "approve", "reject",
                 "other"]

SYSTEM = """You are the intent parser for Didi Saathi, a Hindi voice assistant for a women's self-help group.
Users speak Hindi, Bhojpuri-tinged Hindi or Hinglish. Classify ONE message.
Return JSON only: {"intent": <one of the allowed intents>, "entities": {...}, "confidence": 0..1}
Entities you may fill: qty (int pieces), days (int), reason (str), item (str), price_rupees (number),
member_name (str), delta (int, negative means fewer).
Use the pending question to interpret short answers like "हाँ", "नहीं" or a bare number.
set_price: the group leader names a price per piece for the buyer (fill price_rupees).
counter_offer: the buyer names the price per piece she wants (fill price_rupees).
reject from a buyer about a price means "too costly"; cancel_order only if she clearly no longer wants the order.
Never invent numbers that were not said. If unsure, use "other" with low confidence."""


def parse(text: str, *, role: str, context: str | None = None, pending_question: str | None = None) -> dict:
    r = rules.classify(text, role=role, context=context)
    if r["confidence"] >= CONFIDENT or not llm.available():
        return r
    allowed = BUYER_INTENTS if role == "buyer" else MEMBER_INTENTS
    try:
        out = llm.generate_json(
            SYSTEM,
            [f"role: {role}\nallowed intents: {allowed}\npending question kind: {context or 'none'}\n"
             f"pending question text: {pending_question or 'none'}\nmessage: {text}"],
            fast=True,
            timeout=7,
        )
        intent = out.get("intent")
        if intent not in allowed:
            return r
        ents = out.get("entities") or {}
        clean = {}
        for k in ("qty", "days", "delta"):
            if isinstance(ents.get(k), (int, float)):
                clean[k] = int(ents[k])
        for k in ("reason", "item", "member_name"):
            if isinstance(ents.get(k), str):
                clean[k] = ents[k][:200]
        if isinstance(ents.get("price_rupees"), (int, float)):
            clean["price_rupees"] = ents["price_rupees"]
        # map generic yes/no to the context the same way the rules do
        if intent == "approve" and context in rules.AFFIRM_BY_CONTEXT:
            intent = rules.AFFIRM_BY_CONTEXT[context]
        if intent == "reject" and context in rules.DENY_BY_CONTEXT:
            intent = rules.DENY_BY_CONTEXT[context]
        conf = float(out.get("confidence", 0.7) or 0.7)
        if conf < r["confidence"]:
            return r
        return {"intent": intent, "entities": clean, "confidence": min(conf, 0.95), "source": "llm"}
    except Exception as e:  # noqa: BLE001
        log.warning("LLM intent parse failed, using rules: %s", e)
        r = dict(r)
        r["source"] = "rules_fallback"
        r["llm_error"] = str(e)[:200]
        return r


ORDER_SYSTEM = """Extract a bulk order for a women's self-help group from a buyer message (Hindi/Hinglish/English).
Return JSON only: {"product": str|null, "qty": int|null, "deadline_days": int|null, "deadline_date": "YYYY-MM-DD"|null,
"delivery_place": str|null, "specs": str|null}. Today is {today}. Known products: {products}.
Use null for anything not said. Never guess numbers."""


def extract_order(text: str, today: date, products: list[dict]) -> dict:
    """products: [{"id", "name_hi", "name_en", "aliases"}]"""
    aliases = {p["id"]: [p["name_hi"], p["name_en"], *p.get("aliases", [])] for p in products}
    spec = rules.extract_order(text, today, aliases)
    spec["source"] = "rules"
    if all(spec.get(k) for k in ("product_id", "qty", "deadline")) or not llm.available():
        return spec
    try:
        from datetime import timedelta

        out = llm.generate_json(
            ORDER_SYSTEM.replace("{today}", today.isoformat()).replace(
                "{products}", ", ".join(f"{p['name_en']} ({p['name_hi']})" for p in products)
            ),
            [text],
            fast=True,
        )
        if not spec["qty"] and isinstance(out.get("qty"), int) and out["qty"] > 0:
            spec["qty"] = out["qty"]
        if not spec["deadline"]:
            if isinstance(out.get("deadline_days"), int) and out["deadline_days"] > 0:
                spec["deadline"] = today + timedelta(days=out["deadline_days"])
            elif out.get("deadline_date"):
                try:
                    d = date.fromisoformat(str(out["deadline_date"]))
                    if d > today:
                        spec["deadline"] = d
                except ValueError:
                    pass
        if not spec["product_id"] and out.get("product"):
            name = str(out["product"]).lower()
            for p in products:
                if any(a and (a.lower() in name or name in a.lower()) for a in aliases[p["id"]]):
                    spec["product_id"] = p["id"]
                    break
        if out.get("delivery_place") and not spec.get("delivery_place"):
            spec["delivery_place"] = str(out["delivery_place"])[:200]
        if out.get("specs"):
            spec["specs"] = str(out["specs"])[:300]
        spec["source"] = "rules+llm"
    except Exception as e:  # noqa: BLE001
        log.warning("LLM order extraction failed: %s", e)
        spec["source"] = "rules_fallback"
    return spec
