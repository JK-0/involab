"""LemonSqueezy API client — checkout creation, order retrieval, and recovery."""
import requests
from django.conf import settings

BASE_URL = 'https://api.lemonsqueezy.com/v1'


def _headers():
    """Return authentication headers for LemonSqueezy API requests."""
    return {
        'Authorization': f'Bearer {settings.LEMONSQUEEZY_API_KEY}',
        'Accept': 'application/vnd.api+json',
        'Content-Type': 'application/vnd.api+json',
    }


def create_checkout(user_id, user_email, return_url):
    """Create a one-time checkout session with user_id embedded in custom data."""
    resp = requests.post(
        f'{BASE_URL}/checkouts',
        json={
            'data': {
                'type': 'checkouts',
                'attributes': {
                    'checkout_data': {
                        'email': user_email,
                        'custom': {'user_id': str(user_id)},
                    },
                    'product_options': {
                        'redirect_url': return_url,
                    },
                },
                'relationships': {
                    'store': {
                        'data': {
                            'type': 'stores',
                            'id': str(settings.LEMONSQUEEZY_STORE_ID),
                        }
                    },
                    'variant': {
                        'data': {
                            'type': 'variants',
                            'id': str(settings.LEMONSQUEEZY_VARIANT_ID),
                        }
                    },
                },
            }
        },
        headers=_headers(),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def get_order(order_id):
    """Fetch a LemonSqueezy order by ID."""
    resp = requests.get(
        f'{BASE_URL}/orders/{order_id}',
        headers=_headers(),
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def list_orders_by_email(user_email):
    """List recent orders for a buyer email within our store (used in recovery)."""
    resp = requests.get(
        f'{BASE_URL}/orders',
        params={
            'filter[store_id]': settings.LEMONSQUEEZY_STORE_ID,
            'filter[user_email]': user_email,
        },
        headers=_headers(),
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()
