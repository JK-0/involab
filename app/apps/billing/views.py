"""Billing views — unified pricing page and transaction history."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.billing.models import CFPaymentRecord, CryptoPayment, LSPaymentRecord


_CRYPTO_ACTIVE_STATUSES = ('waiting', 'confirming', 'confirmed', 'sending', 'partially_paid')


def _pending_crypto_payment(user):
    """Return the user's most recent unapplied crypto payment in an active state."""
    return (
        CryptoPayment.objects
        .filter(
            user=user,
            credits_applied=False,
            status__in=_CRYPTO_ACTIVE_STATUSES,
        )
        .order_by('-created_at')
        .first()
    )


@login_required
def choose_plan(request):
    """Render the gateway selection page with cards for each enabled gateway."""
    return render(request, 'billing/choose.html', {
        'cf_enabled': getattr(settings, 'CF_ENABLED', True),
        'ls_enabled': getattr(settings, 'LS_ENABLED', False),
        'crypto_enabled': getattr(settings, 'CRYPTO_ENABLED', True),
        'crypto_price_usd': getattr(settings, 'CRYPTO_PRICE_USD', '20.00'),
        'crypto_credits': getattr(settings, 'CRYPTO_CREDITS_PER_PACK', 10),
        'pending_cf': bool(request.session.get('pending_cf_order_id')),
        'pending_ls': bool(request.session.get('pending_ls_checkout')),
        'pending_crypto': _pending_crypto_payment(request.user),
    })


@login_required
def transaction_history(request):
    """
    Render the current user's payment history merged across all gateways.

    Self-contained inside the billing module — no dependency on user_admin
    or any other module's admin site. Lives at /billing/history/.
    """
    user = request.user
    rows = []

    for r in CFPaymentRecord.objects.filter(user=user):
        rows.append({
            'date': r.created_at,
            'gateway': 'Cashfree',
            'amount': '₹100',
            'credits': r.credits_added,
            'status': 'Paid',
            'reference': r.cf_order_id,
        })
    for r in LSPaymentRecord.objects.filter(user=user):
        rows.append({
            'date': r.created_at,
            'gateway': 'LemonSqueezy',
            'amount': '$1',
            'credits': r.credits_added,
            'status': 'Paid',
            'reference': r.ls_order_id,
        })
    for r in CryptoPayment.objects.filter(user=user):
        rows.append({
            'date': r.created_at,
            'gateway': 'Crypto',
            'amount': f'{r.pay_amount} {r.pay_currency.upper()}',
            'credits': r.credits_to_add if r.credits_applied else 0,
            'status': 'Confirmed' if r.credits_applied else r.status.title(),
            'reference': r.nowpayments_id,
        })
    rows.sort(key=lambda x: x['date'], reverse=True)
    return render(request, 'billing/transaction_history.html', {'transactions': rows})
