"""Query helpers and the atomic payment-applied transaction.

Mirrors the idempotent ``select_for_update`` pattern used by the billing
module: the provider payment id is the idempotency key, so webhook retries
are safe to re-run.
"""
import logging

from django.db import transaction
from django.utils import timezone

from apps.invoice_payments.models import InvoicePayment, PaymentGatewayConfig

logger = logging.getLogger(__name__)


def active_config_for(user, provider=None):
    """Return the user's active gateway config, or None.

    Only one gateway is ever active per user (see make_sole_active_gateway).
    With *provider* given, restricts to that provider; otherwise returns the
    active gateway whatever its provider.
    """
    qs = PaymentGatewayConfig.objects.filter(user=user, is_active=True)
    if provider:
        qs = qs.filter(provider=provider)
    return qs.order_by('-updated_at').first()


def user_owns_invoice(user, invoice) -> bool:
    """True if *invoice* was created by *user*."""
    return invoice.created_by_id == user.pk


def make_sole_active_gateway(user, config):
    """Make *config* the user's only active gateway, across every provider.

    Enforces the one-active-at-a-time rule: every other active config for the
    user — Stripe or PayPal — is disabled, and *config* itself is activated if
    it was not already.
    """
    PaymentGatewayConfig.objects.filter(
        user=user, is_active=True,
    ).exclude(pk=config.pk).update(is_active=False)
    if not config.is_active:
        config.is_active = True
        config.save(update_fields=['is_active', 'updated_at'])
    return config


def _payer_email_from(payload) -> str:
    """Best-effort pull the payer's email from a Stripe or PayPal payload."""
    if not isinstance(payload, dict):
        return ''
    details = payload.get('customer_details')          # Stripe Checkout Session
    if isinstance(details, dict) and details.get('email'):
        return details['email']
    payer = payload.get('payer')                        # PayPal order / capture
    if isinstance(payer, dict) and payer.get('email_address'):
        return payer['email_address']
    return payload.get('customer_email') or ''


def apply_payment_succeeded(*, provider, provider_payment_id, raw_payload):
    """Idempotently mark an InvoicePayment succeeded and its Invoice paid.

    Safe to re-run on webhook retries — a payment already in ``succeeded``
    state is returned unchanged.
    """
    with transaction.atomic():
        ip = (
            InvoicePayment.objects
            .select_for_update()
            .select_related('invoice')
            .get(provider=provider, provider_payment_id=provider_payment_id)
        )
        if ip.status == 'succeeded':
            return ip

        ip.status = 'succeeded'
        ip.paid_at = timezone.now()
        ip.raw_payload = raw_payload
        if not ip.payer_email:
            ip.payer_email = _payer_email_from(raw_payload)
        ip.save(update_fields=[
            'status', 'paid_at', 'raw_payload', 'payer_email', 'updated_at',
        ])

        inv = ip.invoice
        if inv.status != 'paid':
            inv.status = 'paid'
            inv.save(update_fields=['status'])

        # The invoice is settled — retire every pay link so the public pay
        # page and a fresh checkout can no longer be reached for it.
        deactivated = inv.pay_links.filter(is_active=True).update(is_active=False)

    logger.info(
        'InvoicePayment %s applied; invoice %s marked paid, %s pay link(s) deactivated',
        ip.pk, inv.pk, deactivated,
    )
    return ip


def reconcile_checkout_session(session_id):
    """Verify a Checkout Session with Stripe and apply payment if it has settled.

    Best-effort fallback for a missed or delayed webhook — the webhook stays
    the source of truth. Idempotent: a payment already ``succeeded`` is left
    untouched. Returns the InvoicePayment, or None if the session is unknown.
    """
    from apps.invoice_payments.stripe import client as stripe_client

    ip = (
        InvoicePayment.objects
        .select_related('gateway')
        .filter(provider='stripe', provider_payment_id=session_id)
        .first()
    )
    if ip is None or ip.status == 'succeeded':
        return ip

    session = stripe_client.retrieve_session(
        gateway_cfg=ip.gateway, session_id=session_id,
    )
    if session.get('payment_status') == 'paid':
        return apply_payment_succeeded(
            provider='stripe',
            provider_payment_id=session_id,
            raw_payload=dict(session),
        )
    return ip
