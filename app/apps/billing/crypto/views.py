"""NOWPayments crypto payment views — $10 in BTC for 10 invoice credits."""
import json
import logging
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.billing.models import CryptoPayment
from apps.db.models import UserBalance
from . import client as nowpayments

logger = logging.getLogger(__name__)

CREDITS_PER_PACK = getattr(settings, 'CRYPTO_CREDITS_PER_PACK', 10)
PRICE_USD = getattr(settings, 'CRYPTO_PRICE_USD', '20.00')

PAYMENT_EXPIRY_MINUTES = 60

SUPPORTED_COINS = [
    {'id': 'btc', 'name': 'Bitcoin', 'symbol': 'BTC'},
]

# Wallet-scannable URI inputs per coin. Bitcoin wallets read BIP-21,
# EVM wallets read EIP-681 — pick by 'kind'.
COIN_PAYMENT_INFO = {
    'btc': {
        'kind': 'btc',
    },
}

FINISHED_STATUSES = {'finished', 'confirmed', 'sending'}


def _build_payment_uri(coin_id, pay_address, pay_amount):
    """Return a wallet-scannable URI (BIP-21 for BTC, EIP-681 for ERC-20)."""
    info = COIN_PAYMENT_INFO.get(coin_id)
    if not info:
        return pay_address
    if info['kind'] == 'btc':
        return f'bitcoin:{pay_address}?amount={pay_amount}'
    if info['kind'] == 'erc20':
        units = int(Decimal(str(pay_amount)) * (Decimal(10) ** info['decimals']))
        return (
            f"ethereum:{info['contract']}@{info['chain_id']}"
            f"/transfer?address={pay_address}&uint256={units}"
        )
    return pay_address


@login_required
def buy_crypto(request):
    """Render the crypto buy page with coin selector."""
    return render(request, 'billing/crypto/buy.html', {
        'coins': SUPPORTED_COINS,
        'credits_per_pack': CREDITS_PER_PACK,
        'price_usd': PRICE_USD,
    })


@login_required
@require_POST
def create_payment_view(request):
    """Create a NOWPayments invoice and return the payment address to the frontend."""
    try:
        data = json.loads(request.body)
        pay_currency = data['pay_currency'].lower().strip()
    except (KeyError, json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Invalid payload'}, status=400)

    valid_coins = {c['id'] for c in SUPPORTED_COINS}
    if pay_currency not in valid_coins:
        return JsonResponse({'error': 'Unsupported currency'}, status=400)

    try:
        result = nowpayments.create_payment(PRICE_USD, pay_currency)
    except Exception as e:
        logger.error('NOWPayments create_payment failed: %s', e)
        return JsonResponse({'error': 'Payment creation failed. Please try again.'}, status=502)

    expires_at = timezone.now() + timedelta(minutes=PAYMENT_EXPIRY_MINUTES)
    payment = CryptoPayment.objects.create(
        user=request.user,
        nowpayments_id=str(result['payment_id']),
        pay_currency=result.get('pay_currency', pay_currency),
        pay_amount=result['pay_amount'],
        pay_address=result['pay_address'],
        price_usd=PRICE_USD,
        credits_to_add=CREDITS_PER_PACK,
        status=result.get('payment_status', 'waiting'),
        expires_at=expires_at,
    )

    return JsonResponse({
        'payment_id': payment.nowpayments_id,
        'pay_address': payment.pay_address,
        'pay_amount': str(payment.pay_amount),
        'pay_currency': payment.pay_currency.upper(),
        'qr_uri': _build_payment_uri(pay_currency, payment.pay_address, payment.pay_amount),
        'expires_at': expires_at.isoformat(),
    })


@login_required
def payment_status_view(request, nowpayments_id):
    """Poll NOWPayments for current payment status. Apply credits when confirmed."""
    try:
        payment = CryptoPayment.objects.get(
            nowpayments_id=nowpayments_id,
            user=request.user,
        )
    except CryptoPayment.DoesNotExist:
        return JsonResponse({'error': 'Not found'}, status=404)

    if payment.credits_applied:
        return JsonResponse({
            'status': payment.status,
            'credits_applied': True,
            'credits_added': payment.credits_to_add,
        })

    try:
        data = nowpayments.get_payment_status(nowpayments_id)
        new_status = data.get('payment_status', payment.status)
    except Exception as e:
        logger.warning('NOWPayments status fetch failed for %s: %s', nowpayments_id, e)
        return JsonResponse({'status': payment.status, 'credits_applied': False, 'credits_added': 0})

    if new_status != payment.status:
        payment.status = new_status
        payment.save(update_fields=['status'])

    credits_added = 0
    if new_status in FINISHED_STATUSES:
        credits_added = _apply_crypto_payment(payment)

    return JsonResponse({
        'status': new_status,
        'credits_applied': credits_added > 0 or payment.credits_applied,
        'credits_added': credits_added,
    })


_ACTIVE_STATUSES = ('waiting', 'confirming', 'confirmed', 'sending', 'partially_paid')


@login_required
def recover_crypto_payment(request):
    """Re-poll NOWPayments for the user's latest unapplied payment and credit if confirmed."""
    payment = (
        CryptoPayment.objects
        .filter(user=request.user, credits_applied=False, status__in=_ACTIVE_STATUSES)
        .order_by('-created_at')
        .first()
    )
    if not payment:
        messages.info(request, 'No pending crypto payment found.')
        return redirect('billing_choose')

    try:
        data = nowpayments.get_payment_status(payment.nowpayments_id)
        new_status = data.get('payment_status', payment.status)
    except Exception as e:
        logger.warning('NOWPayments status fetch (recover) failed for %s: %s', payment.nowpayments_id, e)
        messages.error(request, 'Could not reach NOWPayments. Please try again in a minute.')
        return redirect('billing_choose')

    if new_status != payment.status:
        payment.status = new_status
        payment.save(update_fields=['status'])

    if new_status in FINISHED_STATUSES:
        credits_added = _apply_crypto_payment(payment)
        if credits_added > 0:
            messages.success(request, f'{credits_added} credits recovered to your account!')
        else:
            messages.info(request, 'Credits were already applied to your account.')
        return redirect('/user_admin/')

    if new_status == 'waiting':
        messages.warning(
            request,
            "We haven't received your crypto payment yet. If you already sent funds, "
            "wait a few minutes and click Resume Crypto again. If you haven't paid yet, "
            "start a new payment to get a fresh wallet address.",
        )
    elif new_status == 'partially_paid':
        messages.warning(
            request,
            'We received only part of the payment. Please send the remaining amount to the '
            'same wallet address, then click Resume Crypto again.',
        )
    else:
        messages.warning(
            request,
            f'Payment status is "{new_status}". The blockchain is still confirming — '
            'try again in a few minutes.',
        )
    return redirect('billing_choose')


def _apply_crypto_payment(payment):
    """Atomically add credits for a confirmed crypto payment. Returns 0 if already processed."""
    with transaction.atomic():
        locked = CryptoPayment.objects.select_for_update().get(pk=payment.pk)
        if locked.credits_applied:
            return 0
        balance, _ = UserBalance.objects.select_for_update().get_or_create(
            user=locked.user, defaults={'credits': 0},
        )
        balance.credits += locked.credits_to_add
        balance.save()
        locked.credits_applied = True
        locked.save(update_fields=['credits_applied'])
    return locked.credits_to_add
