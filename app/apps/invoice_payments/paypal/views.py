"""PayPal HTTP views — order creation, return-URL capture, and webhook.

Direct-credentials mode only: the merchant connects by pasting their own
PayPal REST app credentials. The return-URL capture is the primary settle
path; the webhook is a fallback for a payer who never returns.
"""
import json
import logging

from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.invoice_payments import selectors
from apps.invoice_payments.models import InvoicePayLink, InvoicePayment
from . import client as paypal_client

logger = logging.getLogger(__name__)


def _capture_and_apply(order_id):
    """Capture an approved PayPal order and mark its payment paid. Idempotent.

    Returns the InvoicePayment, or None if the order is unknown to us.
    """
    ip = (
        InvoicePayment.objects
        .select_related('gateway')
        .filter(provider='paypal', provider_payment_id=order_id)
        .first()
    )
    if ip is None or ip.status == 'succeeded':
        return ip
    capture = paypal_client.capture_order(gateway_cfg=ip.gateway, order_id=order_id)
    if capture.get('status') == 'COMPLETED':
        return selectors.apply_payment_succeeded(
            provider='paypal', provider_payment_id=order_id, raw_payload=capture,
        )
    return ip


@require_POST
def create_checkout(request, token):
    """Public: create a PayPal Order for a pay link, return its approval URL."""
    if not getattr(settings, 'PAYPAL_ENABLED', False):
        return JsonResponse({'error': 'Online payment is not available.'}, status=503)

    link = get_object_or_404(InvoicePayLink, token=token)
    if not link.is_usable():
        return JsonResponse({'error': 'This payment link is no longer active.'}, status=410)

    invoice = link.invoice
    if invoice.status == 'paid':
        return JsonResponse({'error': 'This invoice has already been paid.'}, status=409)

    config = selectors.active_config_for(invoice.created_by, provider='paypal')
    if config is None:
        return JsonResponse({'error': 'The issuer has no active PayPal account.'}, status=409)

    return_url = request.build_absolute_uri(f'/paypal/return/{token}/')
    cancel_url = request.build_absolute_uri(f'/pay/{token}/cancelled/')

    try:
        order_id, approve_url = paypal_client.create_order(
            gateway_cfg=config, invoice=invoice,
            return_url=return_url, cancel_url=cancel_url,
        )
    except Exception as e:
        logger.error('PayPal order creation failed for invoice %s: %s', invoice.pk, e)
        return JsonResponse({'error': 'Could not start checkout. Please try again.'}, status=502)

    if not approve_url:
        return JsonResponse({'error': 'Could not start checkout. Please try again.'}, status=502)

    InvoicePayment.objects.get_or_create(
        provider='paypal',
        provider_payment_id=order_id,
        defaults={
            'invoice': invoice,
            'gateway': config,
            'amount': invoice.total_amount,
            'currency': invoice.currency or 'USD',
            'status': 'pending',
        },
    )
    return JsonResponse({'url': approve_url})


def capture_return(request, token):
    """PayPal return URL — capture the approved order, then show the result."""
    get_object_or_404(InvoicePayLink, token=token)
    order_id = request.GET.get('token', '').strip()
    if order_id:
        try:
            _capture_and_apply(order_id)
        except Exception as e:
            logger.warning('PayPal capture-on-return failed for order %s: %s', order_id, e)
    return redirect('ip_pay_success', token=token)


def _order_id_from_event(event_type, resource):
    """Extract the PayPal order id from a webhook resource."""
    if event_type.startswith('CHECKOUT.ORDER'):
        return resource.get('id', '')
    related = (resource.get('supplementary_data') or {}).get('related_ids') or {}
    return related.get('order_id', '')


@csrf_exempt
@require_POST
def webhook(request):
    """PayPal → us. A fallback for a payer who approves but never returns."""
    try:
        event = json.loads(request.body)
    except ValueError:
        return HttpResponseBadRequest('Invalid payload.')

    event_type = event.get('event_type', '')
    resource = event.get('resource') or {}
    order_id = _order_id_from_event(event_type, resource)
    if not order_id:
        return HttpResponse(status=200)

    ip = (
        InvoicePayment.objects
        .select_related('gateway')
        .filter(provider='paypal', provider_payment_id=order_id)
        .first()
    )
    if ip is None:
        logger.warning('PayPal webhook for unknown order %s — ignored.', order_id)
        return HttpResponse(status=200)

    sig_headers = {h: request.headers.get(h, '') for h in paypal_client.SIGNATURE_HEADERS}
    try:
        verified = paypal_client.verify_webhook(
            gateway_cfg=ip.gateway, signature_headers=sig_headers, event=event,
        )
    except Exception as e:
        logger.warning('PayPal webhook verification errored for order %s: %s', order_id, e)
        verified = False
    if not verified:
        return HttpResponseBadRequest('Signature verification failed.')

    # Settle best-effort. A failure here (e.g. a capture race with the
    # return-URL flow) must not 500 — that would make PayPal retry the
    # webhook in a loop; the return flow or a later event settles it anyway.
    try:
        if event_type == 'CHECKOUT.ORDER.APPROVED':
            _capture_and_apply(order_id)
        elif event_type in ('PAYMENT.CAPTURE.COMPLETED', 'CHECKOUT.ORDER.COMPLETED'):
            if ip.status != 'succeeded':
                selectors.apply_payment_succeeded(
                    provider='paypal', provider_payment_id=order_id, raw_payload=event,
                )
        elif event_type in ('PAYMENT.CAPTURE.DENIED', 'PAYMENT.CAPTURE.DECLINED'):
            InvoicePayment.objects.filter(
                provider='paypal', provider_payment_id=order_id,
                status__in=('pending', 'processing'),
            ).update(status='failed')
    except Exception as e:
        logger.warning('PayPal webhook handling failed for order %s: %s', order_id, e)

    return HttpResponse(status=200)
