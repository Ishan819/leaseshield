"""Stripe embedded checkout, adapted from Fetch.ai's official stripe-horoscope-agent example.

Stripe's newest API (2026-09-30) renamed/removed some Checkout parameters. We first pin the API
version Fetch's example was written for; if Stripe rejects that, we retry with the new parameters.
"""
import time

import config

PINNED_API_VERSION = "2025-03-31.basil"


def _stripe():
    import stripe

    stripe.api_key = config.STRIPE_SECRET_KEY
    return stripe


def create_embedded_checkout_session(*, user_address: str, chat_session_id: str, description: str) -> dict:
    stripe = _stripe()
    return_url = (f"{config.STRIPE_SUCCESS_URL}?session_id={{CHECKOUT_SESSION_ID}}"
                  f"&chat_session_id={chat_session_id}&user={user_address}")
    common = dict(
        mode="payment",
        return_url=return_url,
        expires_at=int(time.time()) + 1800,
        line_items=[{
            "price_data": {
                "currency": config.STRIPE_CURRENCY,
                "product_data": {"name": config.STRIPE_PRODUCT_NAME, "description": description},
                "unit_amount": config.PRICE_USD_CENTS,
            },
            "quantity": 1,
        }],
        metadata={"user_address": user_address, "session_id": chat_session_id, "service": "leaseshield_full_audit"},
    )
    try:
        # Attempt 1: same parameters as Fetch's example, on the API version it was written for.
        session = stripe.checkout.Session.create(
            ui_mode="embedded", redirect_on_completion="if_required", payment_method_types=["card"],
            stripe_version=PINNED_API_VERSION, **common)
    except stripe.error.InvalidRequestError as exc:
        print(f"[LeaseShield] Stripe rejected pinned-version checkout ({exc.user_message or exc}); retrying with new API params")
        # Attempt 2: current API parameter names.
        session = stripe.checkout.Session.create(ui_mode="embedded_page", **common)

    # Never put the secret key in this dict: it is sent to the user's client.
    return {
        "client_secret": session.client_secret,
        "id": session.id,
        "checkout_session_id": session.id,
        "publishable_key": config.STRIPE_PUBLISHABLE_KEY,
        "currency": config.STRIPE_CURRENCY,
        "amount_cents": str(config.PRICE_USD_CENTS),
        "ui_mode": "embedded",
    }


def create_hosted_checkout_session(*, user_address: str, chat_session_id: str, description: str) -> dict:
    """Backup: a normal Stripe-hosted checkout page the user opens from a link in the chat."""
    stripe = _stripe()
    session = stripe.checkout.Session.create(
        mode="payment",
        success_url=config.STRIPE_SUCCESS_URL,
        expires_at=int(time.time()) + 1800,
        line_items=[{
            "price_data": {
                "currency": config.STRIPE_CURRENCY,
                "product_data": {"name": config.STRIPE_PRODUCT_NAME, "description": description},
                "unit_amount": config.PRICE_USD_CENTS,
            },
            "quantity": 1,
        }],
        metadata={"user_address": user_address, "session_id": chat_session_id, "service": "leaseshield_full_audit"},
    )
    return {"id": session.id, "url": session.url}


def verify_checkout_session_paid(checkout_session_id: str) -> bool:
    session = _stripe().checkout.Session.retrieve(checkout_session_id)
    return getattr(session, "payment_status", None) == "paid"
