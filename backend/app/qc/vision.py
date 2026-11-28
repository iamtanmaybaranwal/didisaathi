"""Assistive photo quality check. The AI suggests; the leader decides.

Gemini compares a member's photo with the product's reference photo and checklist.
Without Gemini, the bundled demo photos return a scripted verdict labelled SIMULATED,
and any other photo goes to the leader for a manual look."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from ..config import ASSETS_DIR, settings
from ..integrations import llm

log = logging.getLogger("didi.qc")
DEMO_DIR = ASSETS_DIR / "demo"
DEMO_VERDICTS = {
    "bag_good.png": {"verdict": "pass", "reasons": ["straight stitching", "handles attached", "clean"], "reason_hi": ""},
    "bag_reference.png": {"verdict": "pass", "reasons": ["matches reference"], "reason_hi": ""},
    "bag_loose_handle.png": {"verdict": "flag", "reasons": ["one handle is loose / not firmly attached"],
                             "reason_hi": "एक हैंडल ढीला"},
}

SYSTEM = """You are a careful quality checker for handmade products from a women's self-help group.
Compare the PHOTO with the REFERENCE photo (if given) and the CHECKLIST. Be fair: lighting and angle differences
are not defects. Flag only clear, visible problems.
Return JSON only: {"verdict": "pass" | "flag", "reasons": [short English reasons], "reason_hi": "<the main problem in
3-6 simple Hindi words, empty if pass>"}"""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_demo_hashes: dict[str, str] | None = None


def demo_verdict(photo: Path) -> dict | None:
    global _demo_hashes
    if _demo_hashes is None:
        _demo_hashes = {_sha(DEMO_DIR / n): n for n in DEMO_VERDICTS if (DEMO_DIR / n).exists()}
    name = _demo_hashes.get(_sha(photo))
    return dict(DEMO_VERDICTS[name]) if name else None


def _mime(p: Path) -> str:
    return {".png": "image/png", ".webp": "image/webp"}.get(p.suffix.lower(), "image/jpeg")


def check(photo: Path, reference: Path | None, checklist: list[str], product_name: str) -> dict:
    if llm.available():
        try:
            items: list = []
            if reference and reference.exists():
                items += ["REFERENCE photo:", llm.Blob(reference.read_bytes(), _mime(reference))]
            items += ["PHOTO to check:", llm.Blob(photo.read_bytes(), _mime(photo)),
                      f"Product: {product_name}\nCHECKLIST:\n- " + "\n- ".join(checklist or ["looks like the reference"])]
            out = llm.generate_json(SYSTEM, items, fast=True, timeout=25)  # lite model first: quick and accurate enough
            verdict = out.get("verdict") if out.get("verdict") in ("pass", "flag") else "review"
            reasons = [str(r)[:120] for r in (out.get("reasons") or [])][:5]
            reason_hi = str(out.get("reason_hi") or "")[:80] or ("कुछ कमी" if verdict != "pass" else "")
            return {"verdict": verdict, "reasons": reasons, "reason_hi": reason_hi, "source": "gemini"}
        except Exception as e:  # noqa: BLE001
            log.warning("vision QC failed: %s", e)
            fallback_err = str(e)[:200]
    else:
        fallback_err = "Gemini not configured"
    d = demo_verdict(photo) if settings.demo_mode else None
    if d:
        return {**d, "source": "simulated"}
    return {"verdict": "review", "reasons": [f"AI check unavailable: {fallback_err}"],
            "reason_hi": "AI जाँच उपलब्ध नहीं, ख़ुद देखिए", "source": "unavailable"}
