"""Stripe HTTP views — checkout creation, OAuth callback, webhook."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.invoice_payments import crypto_utils, selectors
from apps.invoice_payments.models import InvoicePayLink, InvoicePayment, PaymentGatewayConfig
from . import client as stripe_client
from . import oauth as stripe_oauth

logger = logging.getLogger(__name__)


@require_POST
def create_checkout(request, token):
    """Public: create a Stripe Checkout Session for a pay link, return its URL."""
    if not getattr(settings, 'STRIPE_ENABLED', False):
        return JsonResponse({'error': 'Online payment is not available.'}, status=503)

    link = get_object_or_404(InvoicePayLink, token=token)
    if not link.is_usable():
        return JsonResponse({'error': 'This payment link is no longer active.'}, status=410)

    invoice = link.invoice
    if invoice.status == 'paid':
        return JsonResponse({'error': 'This invoice has already been paid.'}, status=409)

    config = selectors.active_config_for(invoice.created_by, provider='stripe')
    if config is None:
        return JsonResponse({'error': 'The issuer has no active Stripe account.'}, status=409)

    # Build the absolute URL first, then append the Stripe placeholder raw —
    # build_absolute_uri() percent-encodes the braces, and Stripe only
    # substitutes the real session id when it sees a literal {CHECKOUT_SESSION_ID}.
    success_url = (
        request.build_absolute_uri(f'/pay/{token}/success/')
        + '?session_id={CHECKOUT_SESSION_ID}'
    )
    cancel_url = request.build_absolute_uri(f'/pay/{token}/cancelled/')

    try:
        session = stripe_client.create_checkout_session(
            gateway_cfg=config, invoice=invoice,
            success_url=success_url, cancel_url=cancel_url,
        )
    except Exception as e:
        logger.error('Stripe checkout creation failed for invoice %s: %s', invoice.pk, e)
        return JsonResponse({'error': 'Could not start checkout. Please try again.'}, status=502)

    InvoicePayment.objects.get_or_create(
        provider='stripe',
        provider_payment_id=session.id,
        defaults={
            'invoice': invoice,
            'gateway': config,
            'amount': invoice.total_amount,
            'currency': invoice.currency or 'USD',
            'status': 'pending',
        },
    )
    return JsonResponse({'url': session.url})


@login_required
def oauth_callback(request):
    """Stripe Connect return — exchange the code and store the gateway config."""
    error = request.GET.get('error')
    if error:
        messages.error(request, f'Stripe connection was cancelled ({error}).')
        return redirect('ip_gateway_list')

    code = request.GET.get('code', '').strip()
    state = request.GET.get('state', '').strip()
    expected = request.session.pop('ip_stripe_oauth_state', None)
    if not code or not state or state != expected:
        messages.error(request, 'Stripe connection failed: invalid or expired request.')
        return redirect('ip_gateway_list')

    try:
        token = stripe_oauth.exchange_code(code=code)
        account_id = token['stripe_user_id']
    except Exception as e:
        logger.error('Stripe OAuth exchange failed: %s', e)
        messages.error(request, 'Could not complete the Stripe connection. Please try again.')
        return redirect('ip_gateway_list')

    config, _ = PaymentGatewayConfig.objects.update_or_create(
        user=request.user, provider='stripe', account_id=account_id,
        defaults={
            'mode': 'oauth',
            'is_active': True,
            'encrypted_credentials': crypto_utils.encrypt_creds({'connected': True}),
        },
    )
    selectors.make_sole_active_gateway(request.user, config)
    messages.success(request, 'Your Stripe account is connected and set as active.')
    return redirect('ip_gateway_list')


def _candidate_secrets():
    """All webhook signing secrets to try: the platform secret + direct-mode ones."""
    secrets_seen = []
    platform = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')
    if platform:
        secrets_seen.append(platform)
    for cfg in PaymentGatewayConfig.objects.filter(provider='stripe', mode='direct', is_active=True):
        try:
            ws = crypto_utils.decrypt_creds(cfg.encrypted_credentials).get('webhook_secret', '')
        except Exception:
            ws = ''
        if ws and ws not in secrets_seen:
            secrets_seen.append(ws)
    return secrets_seen


@csrf_exempt
@require_POST
def webhook(request):
    """Stripe → us. The source of truth for payment status."""
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE', '')

    event = None
    for secret in _candidate_secrets():
        try:
            event = stripe_client.verify_webhook(
                payload_bytes=payload, sig_header=sig_header, webhook_secret=secret,
            )
            break
        except Exception:
            continue
    if event is None:
        logger.warning('Stripe webhook rejected: no signing secret verified the payload.')
        return HttpResponseBadRequest('Signature verification failed.')

    event_type = event['type']
    obj = event['data']['object']

    if event_type in ('checkout.session.completed',
                      'checkout.session.async_payment_succeeded'):
        # 'completed' fires the moment Checkout finishes — but for async
        # payment methods the money may not have settled. Only treat the
        # session as paid once Stripe reports payment_status == 'paid';
        # otherwise wait for the async_payment_succeeded/_failed event.
        if obj.get('payment_status') == 'paid':
            try:
                selectors.apply_payment_succeeded(
                    provider='stripe',
                    provider_payment_id=obj['id'],
                    raw_payload=dict(obj),
                )
            except InvoicePayment.DoesNotExist:
                logger.warning('Webhook for unknown session %s — ignored.', obj.get('id'))
        else:
            InvoicePayment.objects.filter(
                provider='stripe', provider_payment_id=obj.get('id', ''), status='pending',
            ).update(status='processing')
    elif event_type in ('checkout.session.expired', 'checkout.session.async_payment_failed'):
        InvoicePayment.objects.filter(
            provider='stripe', provider_payment_id=obj.get('id', ''),
            status__in=('pending', 'processing'),
        ).update(status='cancelled' if event_type.endswith('expired') else 'failed')

    return HttpResponse(status=200)
