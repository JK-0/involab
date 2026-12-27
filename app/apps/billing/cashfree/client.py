"""Cashfree API client — order creation and status retrieval."""
import requests
from django.conf import settings

_API_VERSION = '2023-08-01'


def _base():
    """Return the Cashfree API base URL based on environment setting."""
    env = getattr(settings, 'CASHFREE_ENV', 'sandbox')
    return (
        'https://api.cashfree.com/pg'
        if env == 'production'
        else 'https://sandbox.cashfree.com/pg'
    )


def _headers():
    """Return authentication headers for Cashfree API requests."""
    return {
        'x-api-version': _API_VERSION,
        'x-client-id': settings.CASHFREE_APP_ID,
        'x-client-secret': settings.CASHFREE_SECRET_KEY,
        'Content-Type': 'application/json',
    }


def create_order(order_id, amount_inr, user_id, user_email, return_url):
    """Create a Cashfree order and return the response JSON with payment_session_id."""
    resp = requests.post(
        f'{_base()}/orders',
        json={
            'order_id': order_id,
            'order_amount': float(amount_inr),
            'order_currency': 'INR',
            'customer_details': {
                'customer_id': str(user_id),
                'customer_email': user_email,
                'customer_phone': '9999999999',
            },
            'order_meta': {
                'return_url': return_url,
            },
        },
        headers=_headers(),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def get_order(order_id):
    """Fetch the current status of a Cashfree order."""
    resp = requests.get(
        f'{_base()}/orders/{order_id}',
        headers=_headers(),
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def get_payments(order_id):
    """
    Fetch the list of payment attempts for an order.

    Cashfree's order_status can lag — an order may show ACTIVE while a
    payment attached to it has already succeeded. This endpoint returns
    the authoritative per-attempt state.
    """
    resp = requests.get(
        f'{_base()}/orders/{order_id}/payments',
        headers=_headers(),
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def is_order_paid(order_id):
    """
    Return True if the order is paid.

    Checks order_status first (PAID is conclusive), then falls back to the
    payments endpoint for cases where the order hasn't flipped yet but a
    payment with status SUCCESS exists.
    """
    order = get_order(order_id)
    if order.get('order_status') == 'PAID':
        return True
    try:
        payments = get_payments(order_id)
    except Exception:
        return False
    for p in payments or []:
        if p.get('payment_status') == 'SUCCESS':
            return True
    return False
