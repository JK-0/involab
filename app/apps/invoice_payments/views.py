"""invoice_payments views — public pay pages and the issuer-side settings UI."""
import logging
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.db.models import Invoice
from apps.invoice_payments import crypto_utils, selectors
from apps.invoice_payments.models import InvoicePayLink, InvoicePayment, PaymentGatewayConfig
from apps.invoice_payments.stripe import oauth as stripe_oauth

logger = logging.getLogger(__name__)


# ── Public pay pages (no login) ───────────────────────────────────────────────


def _get_link(token):
    """Return the InvoicePayLink for *token* regardless of state, or raise Http404.

    Used by the terminal success/cancelled pages, which must still render
    after the link has been deactivated — a paid invoice retires its links.
    """
    link = (
        InvoicePayLink.objects
        .select_related('invoice', 'invoice__company', 'invoice__client')
        .filter(token=token)
        .first()
    )
    if link is None:
        raise Http404('Payment link not found.')
    return link


def _get_usable_link(token):
    """Return a still-usable InvoicePayLink for *token*, or raise Http404."""
    link = _get_link(token)
    if not link.is_usable():
        raise Http404('Payment link is no longer active.')
    return link


def pay_invoice(request, token):
    """Public, read-only invoice view with a Pay button.

    The issuer has at most one active gateway (Stripe or PayPal); the Pay
    button posts to whichever provider that gateway uses.
    """
    link = _get_usable_link(token)
    invoice = link.invoice
    config = selectors.active_config_for(invoice.created_by)
    already_paid = invoice.status == 'paid'

    checkout_url, provider_label = '', ''
    if config is not None:
        if config.provider == 'stripe' and getattr(settings, 'STRIPE_ENABLED', False):
            checkout_url = reverse('ip_stripe_checkout', args=[token])
            provider_label = 'Stripe'
        elif config.provider == 'paypal' and getattr(settings, 'PAYPAL_ENABLED', False):
            checkout_url = reverse('ip_paypal_checkout', args=[token])
            provider_label = 'PayPal'

    return render(request, 'invoice_payments/pay/invoice.html', {
        'invoice': invoice,
        'token': token,
        'payable': bool(checkout_url) and not already_paid,
        'already_paid': already_paid,
        'checkout_url': checkout_url,
        'provider_label': provider_label,
        'site_name': getattr(settings, 'SITE_NAME', 'InvoLab'),
    })


def pay_success(request, token):
    """Public thank-you page shown after a successful Stripe redirect.

    The webhook is the primary path to 'paid'. As a fallback for a missed or
    delayed webhook, this page verifies the Checkout Session directly with
    Stripe and applies the payment if it has settled — so a payer never sees
    a stale 'unpaid' state after actually paying.
    """
    link = _get_link(token)
    session_id = request.GET.get('session_id', '').strip()
    if session_id:
        try:
            selectors.reconcile_checkout_session(session_id)
        except Exception as e:
            logger.warning(
                'Success-page reconciliation failed for session %s: %s', session_id, e,
            )
    invoice = link.invoice
    invoice.refresh_from_db(fields=['status'])
    return render(request, 'invoice_payments/pay/success.html', {
        'invoice': invoice,
        'paid': invoice.status == 'paid',
        'site_name': getattr(settings, 'SITE_NAME', 'InvoLab'),
    })


def pay_cancelled(request, token):
    """Public page shown when the payer abandons checkout."""
    link = _get_link(token)
    return render(request, 'invoice_payments/pay/cancelled.html', {
        'invoice': link.invoice,
        'token': token,
        'site_name': getattr(settings, 'SITE_NAME', 'InvoLab'),
    })


# ── Issuer-side settings (login required) ─────────────────────────────────────


def _admin_context(request):
    """Return the user_admin AdminSite context so settings pages render inside
    the same navbar/breadcrumb chrome as the rest of /user_admin/."""
    from apps.user_admin.admin import user_admin_site
    return user_admin_site.each_context(request)


@login_required
def gateway_list(request):
    """List the user's connected payment accounts and offer to connect more."""
    configs = PaymentGatewayConfig.objects.filter(
        user=request.user,
    ).order_by('-is_active', '-updated_at')
    context = _admin_context(request)
    context.update({
        'configs': configs,
        'stripe_enabled': getattr(settings, 'STRIPE_ENABLED', False),
        'paypal_enabled': getattr(settings, 'PAYPAL_ENABLED', False),
    })
    return render(request, 'invoice_payments/settings/list.html', context)


def _connect_stripe_direct(request):
    """Save a direct-keys Stripe gateway from a POST submission."""
    if not getattr(settings, 'STRIPE_ENABLED', False):
        messages.error(request, 'Stripe payments are not enabled.')
        return redirect('ip_gateway_list')
    secret_key = request.POST.get('secret_key', '').strip()
    if not secret_key:
        messages.error(request, 'A Stripe secret key is required.')
        return redirect('ip_gateway_connect')
    creds = {
        'secret_key': secret_key,
        'publishable_key': request.POST.get('publishable_key', '').strip(),
        'webhook_secret': request.POST.get('webhook_secret', '').strip(),
    }
    config = PaymentGatewayConfig.objects.create(
        user=request.user,
        provider='stripe',
        mode='direct',
        account_id=f'direct-{secrets.token_hex(8)}',
        display_label=request.POST.get('display_label', '').strip(),
        encrypted_credentials=crypto_utils.encrypt_creds(creds),
    )
    selectors.make_sole_active_gateway(request.user, config)
    messages.success(request, 'Your Stripe keys have been saved and set as active.')
    return redirect('ip_gateway_list')


def _connect_paypal_direct(request):
    """Save a direct-credentials PayPal gateway from a POST submission."""
    if not getattr(settings, 'PAYPAL_ENABLED', False):
        messages.error(request, 'PayPal payments are not enabled.')
        return redirect('ip_gateway_list')
    client_id = request.POST.get('client_id', '').strip()
    secret = request.POST.get('secret', '').strip()
    if not client_id or not secret:
        messages.error(request, 'A PayPal client ID and secret are both required.')
        return redirect('ip_gateway_connect')
    environment = request.POST.get('environment', 'live').strip().lower()
    if environment not in ('sandbox', 'live'):
        environment = 'live'
    creds = {
        'client_id': client_id,
        'secret': secret,
        'webhook_id': request.POST.get('webhook_id', '').strip(),
        'environment': environment,
    }
    config = PaymentGatewayConfig.objects.create(
        user=request.user,
        provider='paypal',
        mode='direct',
        account_id=f'paypal-direct-{secrets.token_hex(8)}',
        display_label=request.POST.get('display_label', '').strip(),
        encrypted_credentials=crypto_utils.encrypt_creds(creds),
    )
    selectors.make_sole_active_gateway(request.user, config)
    messages.success(request, 'Your PayPal credentials have been saved and set as active.')
    return redirect('ip_gateway_list')


@login_required
def gateway_connect(request):
    """Connect a payment account — Stripe (OAuth or keys) or PayPal (keys)."""
    stripe_on = bool(getattr(settings, 'STRIPE_ENABLED', False))
    paypal_on = bool(getattr(settings, 'PAYPAL_ENABLED', False))
    if not (stripe_on or paypal_on):
        messages.error(request, 'Online payments are not enabled.')
        return redirect('ip_gateway_list')

    if request.method == 'POST':
        if request.POST.get('provider') == 'paypal':
            return _connect_paypal_direct(request)
        return _connect_stripe_direct(request)

    if request.GET.get('provider') == 'paypal':
        if not paypal_on:
            messages.error(request, 'PayPal payments are not enabled.')
            return redirect('ip_gateway_list')
        return render(request, 'invoice_payments/settings/paypal_direct_form.html',
                      _admin_context(request))

    if not stripe_on:
        messages.error(request, 'Stripe payments are not enabled.')
        return redirect('ip_gateway_list')
    if request.GET.get('mode') == 'oauth':
        if not getattr(settings, 'STRIPE_CONNECT_CLIENT_ID', ''):
            messages.error(request, 'Stripe Connect is not configured on this platform.')
            return redirect('ip_gateway_list')
        state = secrets.token_urlsafe(24)
        request.session['ip_stripe_oauth_state'] = state
        redirect_uri = request.build_absolute_uri(reverse('ip_stripe_oauth_callback'))
        return redirect(stripe_oauth.connect_url(state=state, redirect_uri=redirect_uri))

    context = _admin_context(request)
    context['connect_available'] = bool(getattr(settings, 'STRIPE_CONNECT_CLIENT_ID', ''))
    return render(request, 'invoice_payments/settings/stripe_direct_form.html', context)


@login_required
@require_POST
def gateway_disable(request, pk):
    """Soft-disable one of the user's gateway configs."""
    config = get_object_or_404(PaymentGatewayConfig, pk=pk, user=request.user)
    config.is_active = False
    config.save(update_fields=['is_active', 'updated_at'])
    messages.success(request, 'Payment connection disabled.')
    return redirect('ip_gateway_list')


@login_required
@require_POST
def gateway_enable(request, pk):
    """Re-activate a disabled config — and disable any other active one."""
    config = get_object_or_404(PaymentGatewayConfig, pk=pk, user=request.user)
    selectors.make_sole_active_gateway(request.user, config)
    messages.success(request, 'Payment connection re-enabled and set as active.')
    return redirect('ip_gateway_list')


@login_required
@require_POST
def create_or_get_link(request, invoice_id):
    """Mint (or reuse) the public pay link for one of the user's invoices."""
    invoice = get_object_or_404(Invoice, pk=invoice_id, created_by=request.user)
    link = next(
        (lnk for lnk in invoice.pay_links.all() if lnk.is_usable()),
        None,
    )
    if link is None:
        link = InvoicePayLink.objects.create(
            invoice=invoice, token=secrets.token_urlsafe(32),
        )
        messages.success(request, 'Payment link created.')
    return redirect('ip_invoice_payments', invoice_id=invoice.pk)


@login_required
def invoice_payments(request, invoice_id):
    """Per-invoice payment hub — the pay link plus payment history."""
    invoice = get_object_or_404(Invoice, pk=invoice_id, created_by=request.user)
    link = next(
        (lnk for lnk in invoice.pay_links.all() if lnk.is_usable()),
        None,
    )
    pay_url = (
        request.build_absolute_uri(reverse('ip_pay', args=[link.token]))
        if link else ''
    )
    payments = InvoicePayment.objects.filter(invoice=invoice).order_by('-created_at')
    context = _admin_context(request)
    context.update({
        'invoice': invoice,
        'link': link,
        'pay_url': pay_url,
        'payments': payments,
        'has_gateway': selectors.active_config_for(request.user) is not None,
        'payments_enabled': bool(
            getattr(settings, 'STRIPE_ENABLED', False)
            or getattr(settings, 'PAYPAL_ENABLED', False)
        ),
    })
    return render(request, 'invoice_payments/settings/invoice.html', context)
