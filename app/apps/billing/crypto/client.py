"""NOWPayments API client — crypto invoice creation and status polling."""
import requests
from django.conf import settings


def _base_url():
    """Return the NOWPayments API base URL based on environment setting."""
    env = getattr(settings, 'NOWPAYMENTS_ENV', 'production')
    if env == 'sandbox':
        return 'https://api-sandbox.nowpayments.io/v1'
    return 'https://api.nowpayments.io/v1'


def _headers():
    """Return authentication headers for NOWPayments API requests."""
    return {
        'x-api-key': settings.NOWPAYMENTS_API_KEY,
        'Content-Type': 'application/json',
    }


def _raise_for_status(resp):
    """Raise a descriptive error on non-2xx responses."""
    if not resp.ok:
        raise Exception(f'NOWPayments {resp.status_code}: {resp.text}')


def create_payment(price_usd, pay_currency):
    """Create a NOWPayments invoice. Returns payment_id, pay_address, pay_amount."""
    resp = requests.post(
        f'{_base_url()}/payment',
        json={
            'price_amount': float(price_usd),
            'price_currency': 'usd',
            'pay_currency': pay_currency,
            'order_description': 'InvoLab 10 credits pack',
        },
        headers=_headers(),
        timeout=15,
    )
    _raise_for_status(resp)
    return resp.json()


def get_payment_status(payment_id):
    """Fetch the current status of a NOWPayments invoice."""
    resp = requests.get(
        f'{_base_url()}/payment/{payment_id}',
        headers=_headers(),
        timeout=10,
    )
    _raise_for_status(resp)
    return resp.json()
