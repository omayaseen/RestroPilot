import hashlib
import hmac
import secrets
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppError


def compute_payment_signature(order_id: str, payment_id: str, secret: str) -> str:
    msg = f"{order_id}|{payment_id}".encode()
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_payment_signature(
    order_id: str,
    payment_id: str,
    signature: str,
    secret: str,
) -> bool:
    if not order_id or not payment_id or not signature:
        return False
    expected = compute_payment_signature(order_id, payment_id, secret)
    return hmac.compare_digest(expected, signature.strip())


def verify_webhook_signature(
    raw_body: bytes,
    signature: str,
    webhook_secret: str,
) -> bool:
    if not raw_body or not signature or not webhook_secret:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


async def create_razorpay_order(
    *,
    amount_paise: int,
    currency: str,
    receipt: str,
    notes: dict[str, str],
) -> dict[str, Any]:
    """Create a Razorpay order in mock mode (default) or live_test mode."""
    settings = get_settings()
    if settings.razorpay_mode == "mock":
        return {
            "id": f"order_mock_{secrets.token_hex(8)}",
            "amount": amount_paise,
            "currency": currency.upper(),
            "receipt": receipt,
            "status": "created",
            "notes": notes,
            "mode": "mock",
        }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.razorpay.com/v1/orders",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            json={
                "amount": amount_paise,
                "currency": currency.upper(),
                "receipt": receipt,
                "notes": notes,
            },
        )
        if resp.status_code >= 400:
            raise AppError(
                "Razorpay order creation failed",
                status_code=502,
                code="payment_gateway_error",
                details={"status": resp.status_code},
            )
        return resp.json()
