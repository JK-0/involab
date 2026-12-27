"""Stripe Connect (Standard) OAuth onboarding helpers."""
import urllib.parse

import stripe
from django.conf import settings

_AUTHORIZE_URL = 'https://connect.stripe.com/oauth/authorize'


def connect_url(*, state: str, redirect_uri: str) -> str:
    """Build the Stripe Connect authorize URL the user is redirected to."""
    params = {
        'response_type': 'code',
        'client_id': settings.STRIPE_CONNECT_CLIENT_ID,
        'scope': 'read_write',
        'stripe_landing': 'login',
        'state': state,
        'redirect_uri': redirect_uri,
    }
    return f'{_AUTHORIZE_URL}?{urllib.parse.urlencode(params)}'


def exchange_code(*, code: str):
    """Exchange the OAuth ``code`` for the connected account.

    Returns the Stripe OAuth token response; ``.stripe_user_id`` is the
    connected account id (``acct_...``).
    """
    stripe.api_key = settings.STRIPE_PLATFORM_SECRET_KEY
    stripe.client_id = settings.STRIPE_CONNECT_CLIENT_ID
    return stripe.OAuth.token(grant_type='authorization_code', code=code)
