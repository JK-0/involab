"""Thin Stripe API client — Checkout Sessions and webhook verification.

All calls run on the *connected* account: in OAuth mode via the platform
key plus a ``Stripe-Account`` header, in direct mode via the user's own
stored secret key.
"""
import stripe
from django.conf import settings

from apps.invoice_payments import crypto_utils

# Currencies Stripe treats as zero-decimal — amounts are not multiplied by 100.
_ZERO_DECIMAL = {
    'bif', 'clp', 'djf', 'gnf', 'jpy', 'kmf', 'krw', 'mga', 'pyg',
    'rwf', 'ugx', 'vnd', 'vuv', 'xaf', 'xof', 'xpf',
}


def _auth(gateway_cfg):
    """Return (api_key, stripe_account_or_None) for calls on the connected account."""
    if gateway_cfg.mode == 'oauth':
        return settings.STRIPE_PLATFORM_SECRET_KEY, gateway_cfg.account_id
    creds = crypto_utils.decrypt_creds(gateway_cfg.encrypted_credentials)
    return creds.get('secret_key', ''), None


def _minor_units(amount, currency: str) -> int:
    """Convert a decimal amount to Stripe's integer minor units for the currency."""
    if currency.lower() in _ZERO_DECIMAL:
        return int(round(amount))
    return int(round(amount * 100))


def create_checkout_session(*, gateway_cfg, invoice, success_url, cancel_url):
    """Create a Stripe Checkout Session for *invoice* on the connected account."""
    api_key, account = _auth(gateway_cfg)
    currency = (invoice.currency or 'usd').lower()
    extra = {'stripe_account': account} if account else {}
    return stripe.checkout.Session.create(
        api_key=api_key,
        mode='payment',
        line_items=[{
            'price_data': {
                'currency': currency,
                'product_data': {'name': f'Invoice {invoice.invoice_number}'},
                'unit_amount': _minor_units(invoice.total_amount, currency),
            },
            'quantity': 1,
        }],
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={'invoice_id': str(invoice.pk)},
        **extra,
    )


def retrieve_session(*, gateway_cfg, session_id):
    """Fetch a Checkout Session from the connected account."""
    api_key, account = _auth(gateway_cfg)
    extra = {'stripe_account': account} if account else {}
    return stripe.checkout.Session.retrieve(session_id, api_key=api_key, **extra)


def verify_webhook(*, payload_bytes, sig_header, webhook_secret):
    """Verify a webhook payload's signature and return the parsed event.

    Raises ``stripe.error.SignatureVerificationError`` (or ValueError) on a
    bad signature or malformed payload.
    """
    return stripe.Webhook.construct_event(payload_bytes, sig_header, webhook_secret)
