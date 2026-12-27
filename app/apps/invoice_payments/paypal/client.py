"""Thin PayPal Orders v2 client — direct-credentials mode.

Each merchant supplies their own REST app credentials (client id + secret),
so every call runs against the merchant's own PayPal account and funds settle
there directly. No PayPal Partner / PPCP onboarding is required.
"""
import base64

import requests

from apps.invoice_payments import crypto_utils

_TIMEOUT = 20
_HOSTS = {
    'sandbox': 'https://api-m.sandbox.paypal.com',
    'live': 'https://api-m.paypal.com',
}
# PayPal currencies that do not accept decimal amounts.
_NO_DECIMAL = {'HUF', 'JPY', 'TWD'}

# Webhook signature header names PayPal sends, used for verification.
SIGNATURE_HEADERS = (
    'Paypal-Auth-Algo', 'Paypal-Cert-Url', 'Paypal-Transmission-Id',
    'Paypal-Transmission-Sig', 'Paypal-Transmission-Time',
)


def _creds(gateway_cfg) -> dict:
    """Decrypt the merchant's stored PayPal credentials."""
    return crypto_utils.decrypt_creds(gateway_cfg.encrypted_credentials)


def _base_url(creds) -> str:
    env = (creds.get('environment') or 'live').lower()
    return _HOSTS.get(env, _HOSTS['live'])


def _access_token(creds) -> str:
    """Exchange the client id + secret for a short-lived OAuth2 access token."""
    basic = base64.b64encode(
        f"{creds.get('client_id', '')}:{creds.get('secret', '')}".encode()
    ).decode()
    resp = requests.post(
        f'{_base_url(creds)}/v1/oauth2/token',
        headers={'Authorization': f'Basic {basic}'},
        data={'grant_type': 'client_credentials'},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()['access_token']


def _api_headers(creds) -> dict:
    return {
        'Authorization': f'Bearer {_access_token(creds)}',
        'Content-Type': 'application/json',
    }


def _amount_value(amount, currency: str) -> str:
    """Format a decimal amount as a PayPal amount string for the currency."""
    return f'{amount:.0f}' if currency in _NO_DECIMAL else f'{amount:.2f}'


def create_order(*, gateway_cfg, invoice, return_url, cancel_url):
    """Create a CAPTURE-intent PayPal Order for *invoice*.

    Returns ``(order_id, approve_url)`` — redirect the payer to *approve_url*.
    """
    creds = _creds(gateway_cfg)
    currency = (invoice.currency or 'USD').upper()
    payload = {
        'intent': 'CAPTURE',
        'purchase_units': [{
            'reference_id': str(invoice.pk),
            'description': f'Invoice {invoice.invoice_number}',
            'amount': {
                'currency_code': currency,
                'value': _amount_value(invoice.total_amount, currency),
            },
        }],
        'application_context': {
            'return_url': return_url,
            'cancel_url': cancel_url,
            'shipping_preference': 'NO_SHIPPING',
            'user_action': 'PAY_NOW',
        },
    }
    resp = requests.post(
        f'{_base_url(creds)}/v2/checkout/orders',
        headers=_api_headers(creds), json=payload, timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    approve_url = next(
        (l['href'] for l in data.get('links', []) if l.get('rel') == 'approve'),
        '',
    )
    return data['id'], approve_url


def capture_order(*, gateway_cfg, order_id):
    """Capture an approved PayPal Order. Returns the capture response dict."""
    creds = _creds(gateway_cfg)
    resp = requests.post(
        f'{_base_url(creds)}/v2/checkout/orders/{order_id}/capture',
        headers=_api_headers(creds), json={}, timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def verify_webhook(*, gateway_cfg, signature_headers, event) -> bool:
    """Verify a webhook with PayPal's verify-webhook-signature API.

    *signature_headers* is a dict of the ``Paypal-*`` headers; *event* is the
    parsed webhook body. Returns True only if PayPal reports SUCCESS.
    """
    creds = _creds(gateway_cfg)
    webhook_id = creds.get('webhook_id', '')
    if not webhook_id:
        return False
    payload = {
        'auth_algo': signature_headers.get('Paypal-Auth-Algo', ''),
        'cert_url': signature_headers.get('Paypal-Cert-Url', ''),
        'transmission_id': signature_headers.get('Paypal-Transmission-Id', ''),
        'transmission_sig': signature_headers.get('Paypal-Transmission-Sig', ''),
        'transmission_time': signature_headers.get('Paypal-Transmission-Time', ''),
        'webhook_id': webhook_id,
        'webhook_event': event,
    }
    resp = requests.post(
        f'{_base_url(creds)}/v1/notifications/verify-webhook-signature',
        headers=_api_headers(creds), json=payload, timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json().get('verification_status') == 'SUCCESS'
