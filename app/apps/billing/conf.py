"""Billing module settings — gateway credentials and pricing constants."""
import os

INSTALLED_APPS = ['apps.billing']


def _flag(name: str, default: bool) -> bool:
    """Read a boolean env var. Truthy values: 1, true, yes, on (case-insensitive)."""
    return os.environ.get(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


MODULE_SETTINGS = {
    # ── Gateway feature flags ─────────────────────────────────────────────────
    # Toggle each gateway via env var. Set to '1' / 'true' to enable.
    'CF_ENABLED': _flag('CF_ENABLED', True),
    'LS_ENABLED': _flag('LS_ENABLED', False),
    'CRYPTO_ENABLED': _flag('CRYPTO_ENABLED', True),

    # Cashfree (INR gateway)
    'CASHFREE_APP_ID': os.environ.get('CASHFREE_APP_ID', ''),
    'CASHFREE_SECRET_KEY': os.environ.get('CASHFREE_SECRET_KEY', ''),
    'CASHFREE_ENV': os.environ.get('CASHFREE_ENV', 'sandbox'),
    'CF_CREDITS_PER_PACK': int(os.environ.get('CF_CREDITS_PER_PACK', '10')),
    'CF_PRICE_INR': os.environ.get('CF_PRICE_INR', '100'),

    # LemonSqueezy (USD gateway)
    'LEMONSQUEEZY_API_KEY': os.environ.get('LEMONSQUEEZY_API_KEY', ''),
    'LEMONSQUEEZY_STORE_ID': os.environ.get('LEMONSQUEEZY_STORE_ID', ''),
    'LEMONSQUEEZY_VARIANT_ID': os.environ.get('LEMONSQUEEZY_VARIANT_ID', ''),
    'LS_CREDITS_PER_PACK': int(os.environ.get('LS_CREDITS_PER_PACK', '10')),

    # NOWPayments (crypto gateway)
    'NOWPAYMENTS_API_KEY': os.environ.get('NOWPAYMENTS_API_KEY', ''),
    'NOWPAYMENTS_ENV': os.environ.get('NOWPAYMENTS_ENV', 'production'),
    'CRYPTO_CREDITS_PER_PACK': int(os.environ.get('CRYPTO_CREDITS_PER_PACK', '10')),
    'CRYPTO_PRICE_USD': os.environ.get('CRYPTO_PRICE_USD', '20.00'),
}
