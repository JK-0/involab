"""LemonSqueezy payment views — $1 USD for 10 invoice credits."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.billing.models import LSPaymentRecord
from apps.db.models import UserBalance
from . import client as lemonsqueezy

logger = logging.getLogger(__name__)

CREDITS_PER_PACK = getattr(settings, 'LS_CREDITS_PER_PACK', 10)


@login_required
def buy_ls(request):
    """Render the LemonSqueezy buy page."""
    return render(request, 'billing/lemonsqueezy/buy.html', {
        'credits_per_pack': CREDITS_PER_PACK,
        'price_display': '$1 USD',
    })


@login_required
@require_POST
def create_checkout_view(request):
    """Create a LemonSqueezy checkout session and return the checkout URL."""
    return_url = request.build_absolute_uri('/billing/ls/return/')
    try:
        result = lemonsqueezy.create_checkout(
            user_id=request.user.pk,
            user_email=request.user.email,
            return_url=return_url,
        )
    except Exception as e:
        logger.error('LemonSqueezy create_checkout failed: %s', e)
        return JsonResponse({'error': 'Could not create checkout. Please try again.'}, status=502)

    request.session['pending_ls_checkout'] = True
    checkout_url = result['data']['attributes']['url']
    return JsonResponse({'checkout_url': checkout_url})


@login_required
def payment_return(request):
    """Process LemonSqueezy redirect — verify ownership and apply credits."""
    order_id = request.GET.get('order_id', '').strip()
    if not order_id:
        messages.error(request, 'Invalid return URL.')
        return redirect('ls_buy')

    try:
        order_data = lemonsqueezy.get_order(order_id)
    except Exception as e:
        logger.error('LemonSqueezy get_order failed for %s: %s', order_id, e)
        messages.error(request, 'Could not verify payment. Please contact support if you were charged.')
        return redirect('/user_admin/')

    attrs = order_data.get('data', {}).get('attributes', {})
    order_status = attrs.get('status', '')

    stored_user_id = attrs.get('meta', {}).get('custom_data', {}).get('user_id', '')
    if stored_user_id and stored_user_id != str(request.user.pk):
        messages.error(request, 'Payment reference does not match your account.')
        return redirect('ls_buy')

    if order_status == 'paid':
        credits_added = _apply_ls_payment(request.user, order_id)
        request.session.pop('pending_ls_checkout', None)
        if credits_added > 0:
            messages.success(request, f'{credits_added} credits added to your account!')
        return redirect('/user_admin/')

    if order_status in ('refunded', 'voided', 'chargebacked'):
        request.session.pop('pending_ls_checkout', None)
        messages.error(request, f'Payment was {order_status}. Please try again.')
        return redirect('ls_buy')

    messages.warning(request, 'Payment is being processed. Credits will appear shortly.')
    return redirect('/user_admin/')


@login_required
def recover_ls_payment(request):
    """Recover credits by scanning LemonSqueezy API for un-credited paid orders."""
    if not request.session.get('pending_ls_checkout'):
        messages.info(request, 'No pending LemonSqueezy payment found.')
        return redirect('/user_admin/')

    try:
        orders_data = lemonsqueezy.list_orders_by_email(request.user.email)
    except Exception as e:
        logger.error('LemonSqueezy list_orders failed for %s: %s', request.user.email, e)
        messages.error(request, 'Could not check your payment. Please contact support if you were charged.')
        return redirect('/user_admin/')

    total_credited = 0
    for order in orders_data.get('data', []):
        attrs = order.get('attributes', {})
        if attrs.get('status') != 'paid':
            continue
        order_id = str(order['id'])
        if LSPaymentRecord.objects.filter(ls_order_id=order_id).exists():
            continue
        stored_user_id = attrs.get('meta', {}).get('custom_data', {}).get('user_id', '')
        if stored_user_id and stored_user_id != str(request.user.pk):
            continue
        total_credited += _apply_ls_payment(request.user, order_id)

    if total_credited > 0:
        request.session.pop('pending_ls_checkout', None)
        messages.success(request, f'{total_credited} credits recovered to your account!')
    else:
        messages.info(request, 'No recoverable payments found. Contact support if you were charged.')

    return redirect('/user_admin/')


def _apply_ls_payment(user, order_id):
    """Atomically add credits for a confirmed LemonSqueezy order. Returns 0 if already processed."""
    with transaction.atomic():
        balance, _ = UserBalance.objects.select_for_update().get_or_create(
            user=user, defaults={'credits': 0},
        )
        if LSPaymentRecord.objects.filter(ls_order_id=order_id).exists():
            return 0
        balance.credits += CREDITS_PER_PACK
        balance.save()
        LSPaymentRecord.objects.create(
            user=user, ls_order_id=order_id, credits_added=CREDITS_PER_PACK,
        )
    return CREDITS_PER_PACK
