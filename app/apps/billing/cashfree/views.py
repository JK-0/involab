"""Cashfree payment views — ₹100 INR for 10 invoice credits."""
import logging
import time
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.billing.models import CFPaymentRecord
from apps.db.models import UserBalance
from . import client as cashfree

logger = logging.getLogger(__name__)

CREDITS_PER_PACK = getattr(settings, 'CF_CREDITS_PER_PACK', 10)
PRICE_INR = Decimal(getattr(settings, 'CF_PRICE_INR', '100'))


@login_required
def buy_credits(request):
    """Render the Cashfree buy page with SDK environment config."""
    env = getattr(settings, 'CASHFREE_ENV', 'sandbox')
    return render(request, 'billing/cashfree/buy.html', {
        'credits_per_pack': CREDITS_PER_PACK,
        'price_display': f'₹{PRICE_INR:,.0f}',
        'cashfree_env': env,
    })


@login_required
@require_POST
def create_order(request):
    """Create a Cashfree order and return payment_session_id for the JS SDK."""
    order_id = f'involab_{request.user.pk}_{int(time.time() * 1000)}'
    return_url = request.build_absolute_uri(f'/billing/cf/return/?order_id={order_id}')
    try:
        result = cashfree.create_order(
            order_id=order_id,
            amount_inr=PRICE_INR,
            user_id=request.user.pk,
            user_email=request.user.email,
            return_url=return_url,
        )
    except Exception as e:
        logger.error('Cashfree create_order failed: %s', e)
        return JsonResponse({'error': 'Could not create order. Please try again.'}, status=502)

    order_id = result['order_id']
    request.session['pending_cf_order_id'] = order_id
    return JsonResponse({
        'order_id': order_id,
        'payment_session_id': result['payment_session_id'],
    })


@login_required
def payment_return(request):
    """Process Cashfree redirect after checkout — verify and apply credits."""
    order_id = request.GET.get('order_id', '').strip()
    if not order_id:
        messages.error(request, 'Invalid return URL.')
        return redirect('cf_buy')

    expected_prefix = f'involab_{request.user.pk}_'
    if not order_id.startswith(expected_prefix):
        messages.error(request, 'Invalid payment reference.')
        return redirect('cf_buy')

    try:
        order = cashfree.get_order(order_id)
        is_paid = cashfree.is_order_paid(order_id)
    except Exception as e:
        logger.error('Cashfree get_order failed for %s: %s', order_id, e)
        messages.error(request, 'Could not verify payment. Please contact support if you were charged.')
        return redirect('/user_admin/')

    order_status = order.get('order_status', '')

    if is_paid:
        credits_added = _apply_payment(request.user, order_id)
        request.session.pop('pending_cf_order_id', None)
        if credits_added > 0:
            messages.success(request, f'{credits_added} credits added to your account!')
        return redirect('/user_admin/')

    if order_status in ('EXPIRED', 'TERMINATED'):
        request.session.pop('pending_cf_order_id', None)
        messages.error(request, 'Payment was not completed. Please try again.')
        return redirect('cf_buy')

    messages.warning(request, 'Payment is being processed. Credits will appear once confirmed.')
    return redirect('/user_admin/')


@login_required
def recover_cf_payment(request):
    """Recover credits from a Cashfree payment that completed but wasn't applied."""
    order_id = request.session.get('pending_cf_order_id', '').strip()
    if not order_id:
        messages.info(request, 'No pending Cashfree payment found.')
        return redirect('/user_admin/')

    expected_prefix = f'involab_{request.user.pk}_'
    if not order_id.startswith(expected_prefix):
        request.session.pop('pending_cf_order_id', None)
        messages.error(request, 'Invalid payment reference.')
        return redirect('/user_admin/')

    try:
        order = cashfree.get_order(order_id)
        is_paid = cashfree.is_order_paid(order_id)
    except Exception as e:
        logger.error('Cashfree get_order (recover) failed for %s: %s', order_id, e)
        messages.error(request, 'Could not verify payment. Please contact support if you were charged.')
        return redirect('/user_admin/')

    order_status = order.get('order_status', '')

    if is_paid:
        credits_added = _apply_payment(request.user, order_id)
        request.session.pop('pending_cf_order_id', None)
        if credits_added > 0:
            messages.success(request, f'{credits_added} credits recovered to your account!')
        else:
            messages.info(request, 'Credits were already applied to your account.')
        return redirect('/user_admin/')

    if order_status in ('EXPIRED', 'TERMINATED'):
        request.session.pop('pending_cf_order_id', None)
        messages.error(request, 'That payment has expired. Please start a new payment.')
        return redirect('cf_buy')

    messages.warning(request, 'Payment is still being processed. Please try again in a moment.')
    return redirect('/user_admin/')


def _apply_payment(user, order_id):
    """Atomically add credits for a confirmed Cashfree order. Returns 0 if already processed."""
    with transaction.atomic():
        balance, _ = UserBalance.objects.select_for_update().get_or_create(
            user=user, defaults={'credits': 0},
        )
        if CFPaymentRecord.objects.filter(cf_order_id=order_id).exists():
            return 0
        balance.credits += CREDITS_PER_PACK
        balance.save()
        CFPaymentRecord.objects.create(
            user=user, cf_order_id=order_id, credits_added=CREDITS_PER_PACK,
        )
    return CREDITS_PER_PACK
