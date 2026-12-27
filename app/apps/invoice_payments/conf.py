"""invoice_payments module settings — Stripe credentials and feature flag.

The STRIPE_CONNECT_* / STRIPE_PLATFORM_* values are the *platform's own*
credentials (created once by the platform operator with Connect enabled).
They authenticate API calls and run the OAuth handshake — they are not a
path for money. Every charge settles into the connected user's account.
"""
import os

INSTALLED_APPS = ['apps.invoice_payments']


def _flag(name: str, default: bool) -> bool:
    """Read a boolean env var. Truthy values: 1, true, yes, on (case-insensitive)."""
    return os.environ.get(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


MODULE_SETTINGS = {
    # Per-provider feature flags — disabled → routes stay registered, UI hidden.
    'STRIPE_ENABLED': _flag('STRIPE_ENABLED', False),
    'PAYPAL_ENABLED': _flag('PAYPAL_ENABLED', False),

    # Encryption key for stored gateway credentials (REQUIRED if the flag is on).
    'INVOICE_PAYMENTS_FERNET_KEY': os.environ.get('INVOICE_PAYMENTS_FERNET_KEY', ''),

    # Stripe Connect — platform-level credentials.
    'STRIPE_CONNECT_CLIENT_ID': os.environ.get('STRIPE_CONNECT_CLIENT_ID', ''),
    'STRIPE_PLATFORM_SECRET_KEY': os.environ.get('STRIPE_PLATFORM_SECRET_KEY', ''),
    'STRIPE_API_VERSION': os.environ.get('STRIPE_API_VERSION', '2025-01-27'),

    # Signing secret of the platform's Connect webhook endpoint.
    'STRIPE_WEBHOOK_SECRET': os.environ.get('STRIPE_WEBHOOK_SECRET', ''),
}
