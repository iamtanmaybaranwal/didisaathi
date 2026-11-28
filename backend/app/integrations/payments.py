"""Buyer payments: Razorpay payment links in TEST MODE (when keys are set) or a built-in mock page.
Member payouts are always simulated."""
from __future__ import annotations

import hashlib
import hmac
import logging

import httpx

from ..config import settings

log = logging.getLogger("didi.payments")
RZP = "https://api.razorpay.com/v1"


class PaymentError(Exception):
    pass


def create_link(payment_id: str, order_id: str, amount_paise: int, description: str) -> dict:
    if settings.razorpay_enabled:
        try:
            r = httpx.post(
                f"{RZP}/payment_links",
                auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                json={
                    "amount": amount_paise, "currency": "INR", "description": description[:2048],
                    "reference_id": payment_id, "notify": {"sms": False, "email": False}, "reminder_enable": False,
                    "notes": {"order_id": order_id, "app": "didi-saathi", "mode": "TEST"},
                },
                timeout=20,
            )
            if r.status_code >= 400:
                raise PaymentError(f"razorpay {r.status_code}: {r.text[:300]}")
            j = r.json()
            return {"provider": "razorpay_test", "url": j["short_url"], "ref": j["id"], "simulated": False}
        except Exception as e:  # noqa: BLE001
            log.warning("razorpay failed, using mock link: %s", e)
            return {**_mock(payment_id), "fallback_error": str(e)[:200]}
    return _mock(payment_id)


def _mock(payment_id: str) -> dict:
    return {"provider": "mock", "url": f"{settings.public_base_url.rstrip('/')}/pay/{payment_id}", "ref": payment_id,
            "simulated": True}


def fetch_status(ref: str) -> str:
    r = httpx.get(f"{RZP}/payment_links/{ref}", auth=(settings.razorpay_key_id, settings.razorpay_key_secret), timeout=15)
    r.raise_for_status()
    return r.json().get("status", "unknown")


def verify_webhook(body: bytes, signature: str | None) -> bool:
    if not settings.razorpay_webhook_secret:
        return False
    digest = hmac.new(settings.razorpay_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(signature) and hmac.compare_digest(digest, signature)


def health() -> dict:
    if not settings.razorpay_key_id:
        return {"configured": False, "ok": False, "detail": "RAZORPAY keys empty (built-in TEST MODE page is used)"}
    if not settings.razorpay_key_id.startswith("rzp_test_"):
        return {"configured": True, "ok": False, "detail": "Only rzp_test_ keys are allowed"}
    try:
        r = httpx.get(f"{RZP}/payment_links?count=1", auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                      timeout=15)
        return {"configured": True, "ok": r.status_code < 400, "detail": f"HTTP {r.status_code}"}
    except Exception as e:  # noqa: BLE001
        return {"configured": True, "ok": False, "detail": str(e)[:200]}
