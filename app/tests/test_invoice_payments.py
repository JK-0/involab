"""
Phase 9 tests — invoice_payments module.

Groups:
  TestRouting               — module routes are mounted and resolve
  TestCryptoAndConfig       — credential encryption + gateway config constraints
  TestPayLink               — pay-link minting, expiry, and public-page gating
  TestStripeCheckout        — Checkout Session creation (mocked client)
  TestStripeWebhook         — webhook verification + idempotent apply
  TestApplyPayment          — apply_payment_succeeded transaction
  TestPermissions           — public vs login-gated surfaces, cross-user isolation
"""
import datetime
import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client as HttpClient, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.db.models import Company, Invoice
from apps.invoice_payments import crypto_utils, selectors
from apps.invoice_payments.models import InvoicePayLink, InvoicePayment, PaymentGatewayConfig

_FERNET_KEY = Fernet.generate_key().decode()

_SIMPLE_STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

_SETTINGS = dict(
    STORAGES=_SIMPLE_STORAGES,
    STRIPE_ENABLED=True,
    INVOICE_PAYMENTS_FERNET_KEY=_FERNET_KEY,
    STRIPE_CONNECT_CLIENT_ID='ca_test',
    STRIPE_PLATFORM_SECRET_KEY='sk_test_platform',
    STRIPE_WEBHOOK_SECRET='whsec_test',
)

User = get_user_model()


def make_user(email='payer@example.com'):
    return User.objects.create_user(username=email, email=email, password='testpass123')


def make_company(user, name='ACME Ltd'):
    return Company.objects.create(name=name, address='123 Main St', created_by=user)


def make_invoice(user, number='INV-900', total=Decimal('50.00'), status='sent'):
    company = make_company(user)
    return Invoice.objects.create(
        company=company,
        invoice_number=number,
        date=datetime.date.today(),
        currency='USD',
        total_amount=total,
        status=status,
        created_by=user,
    )


def make_gateway(user, mode='oauth', account_id='acct_test', is_active=True):
    creds = {'secret_key': 'sk_test_user', 'webhook_secret': 'whsec_user'}
    return PaymentGatewayConfig.objects.create(
        user=user, provider='stripe', mode=mode, account_id=account_id,
        is_active=is_active, encrypted_credentials=crypto_utils.encrypt_creds(creds),
    )


def make_paypal_gateway(user, account_id='paypal-direct-test', is_active=True):
    creds = {'client_id': 'AY_test', 'secret': 'EL_test',
             'webhook_id': 'WH-TEST', 'environment': 'sandbox'}
    return PaymentGatewayConfig.objects.create(
        user=user, provider='paypal', mode='direct', account_id=account_id,
        is_active=is_active, encrypted_credentials=crypto_utils.encrypt_creds(creds),
    )


def make_link(invoice, active=True, expires_at=None):
    import secrets
    return InvoicePayLink.objects.create(
        invoice=invoice, token=secrets.token_urlsafe(32),
        is_active=active, expires_at=expires_at,
    )


# ── Routing ───────────────────────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestRouting(TestCase):

    def test_module_routes_resolve(self):
        self.assertEqual(reverse('ip_gateway_list'), '/u/payments/gateways/')
        self.assertEqual(reverse('ip_pay', args=['tok']), '/pay/tok/')
        self.assertEqual(reverse('ip_stripe_webhook'), '/stripe/webhook/')

    def test_gateway_list_loads_when_flag_off(self):
        user = make_user()
        c = HttpClient()
        c.force_login(user)
        with override_settings(STRIPE_ENABLED=False):
            resp = c.get(reverse('ip_gateway_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'not enabled')

    def test_gateway_list_renders_admin_chrome(self):
        """Issuer-side settings pages extend the user_admin admin chrome."""
        c = HttpClient()
        c.force_login(make_user())
        resp = c.get(reverse('ip_gateway_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'breadcrumbs')        # admin chrome present
        self.assertContains(resp, 'Payment Gateways')   # custom navbar link

    def test_gateway_connect_renders_admin_chrome(self):
        c = HttpClient()
        c.force_login(make_user())
        resp = c.get(reverse('ip_gateway_connect'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'breadcrumbs')
        self.assertContains(resp, 'Payment Gateways')


# ── Encryption + config ─────────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestCryptoAndConfig(TestCase):

    def test_encrypt_decrypt_roundtrip(self):
        creds = {'secret_key': 'sk_live_x', 'webhook_secret': 'whsec_y', 'n': 3}
        blob = crypto_utils.encrypt_creds(creds)
        self.assertNotIn(b'sk_live_x', blob)
        self.assertEqual(crypto_utils.decrypt_creds(blob), creds)

    def test_wrong_key_fails_to_decrypt(self):
        blob = crypto_utils.encrypt_creds({'secret_key': 'sk_x'})
        with override_settings(INVOICE_PAYMENTS_FERNET_KEY=Fernet.generate_key().decode()):
            with self.assertRaises(Exception):
                crypto_utils.decrypt_creds(blob)

    def test_unique_together_user_provider_account(self):
        user = make_user()
        make_gateway(user, account_id='acct_dup')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_gateway(user, account_id='acct_dup')

    def test_active_config_for_picks_active(self):
        user = make_user()
        make_gateway(user, account_id='acct_old', is_active=False)
        live = make_gateway(user, account_id='acct_new', is_active=True)
        self.assertEqual(selectors.active_config_for(user), live)


# ── Pay links ────────────────────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestPayLink(TestCase):

    def test_mint_token_is_unique_and_long(self):
        user = make_user()
        inv = make_invoice(user)
        l1, l2 = make_link(inv), make_link(inv)
        self.assertNotEqual(l1.token, l2.token)
        self.assertGreaterEqual(len(l1.token), 40)

    def test_usable_link_renders_pay_page(self):
        user = make_user()
        make_gateway(user)
        inv = make_invoice(user)
        link = make_link(inv)
        resp = HttpClient().get(reverse('ip_pay', args=[link.token]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, inv.invoice_number)

    def test_inactive_link_404(self):
        user = make_user()
        inv = make_invoice(user)
        link = make_link(inv, active=False)
        resp = HttpClient().get(reverse('ip_pay', args=[link.token]))
        self.assertEqual(resp.status_code, 404)

    def test_expired_link_404(self):
        user = make_user()
        inv = make_invoice(user)
        link = make_link(inv, expires_at=timezone.now() - datetime.timedelta(days=1))
        resp = HttpClient().get(reverse('ip_pay', args=[link.token]))
        self.assertEqual(resp.status_code, 404)

    def test_pay_page_payable_only_with_gateway(self):
        user = make_user()
        inv = make_invoice(user)
        link = make_link(inv)
        # No gateway → not payable.
        resp = HttpClient().get(reverse('ip_pay', args=[link.token]))
        self.assertNotContains(resp, 'id="pay-btn"')
        # With gateway → pay button shown.
        make_gateway(user)
        resp = HttpClient().get(reverse('ip_pay', args=[link.token]))
        self.assertContains(resp, 'id="pay-btn"')


# ── Stripe checkout creation ─────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestStripeCheckout(TestCase):

    @patch('apps.invoice_payments.stripe.client.create_checkout_session')
    def test_create_checkout_makes_pending_payment(self, mock_create):
        mock_create.return_value = MagicMock(
            id='cs_test_123', url='https://checkout.stripe.com/c/cs_test_123',
        )
        user = make_user()
        make_gateway(user)
        inv = make_invoice(user)
        link = make_link(inv)

        resp = HttpClient().post(reverse('ip_stripe_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['url'], 'https://checkout.stripe.com/c/cs_test_123')

        payment = InvoicePayment.objects.get(provider_payment_id='cs_test_123')
        self.assertEqual(payment.status, 'pending')
        self.assertEqual(payment.invoice, inv)
        self.assertEqual(payment.amount, inv.total_amount)

    def test_checkout_without_gateway_returns_409(self):
        user = make_user()
        inv = make_invoice(user)
        link = make_link(inv)
        resp = HttpClient().post(reverse('ip_stripe_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 409)

    def test_checkout_disabled_returns_503(self):
        user = make_user()
        make_gateway(user)
        inv = make_invoice(user)
        link = make_link(inv)
        with override_settings(STRIPE_ENABLED=False):
            resp = HttpClient().post(reverse('ip_stripe_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 503)

    @patch('apps.invoice_payments.stripe.client.create_checkout_session')
    def test_checkout_blocked_when_invoice_already_paid(self, mock_create):
        """A paid invoice cannot start a fresh checkout — guards double payment."""
        user = make_user()
        make_gateway(user)
        inv = make_invoice(user, status='paid')
        link = make_link(inv)
        resp = HttpClient().post(reverse('ip_stripe_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 409)
        mock_create.assert_not_called()

    @patch('apps.invoice_payments.stripe.client.create_checkout_session')
    def test_checkout_success_url_keeps_session_placeholder(self, mock_create):
        """{CHECKOUT_SESSION_ID} must reach Stripe un-encoded so it substitutes it."""
        mock_create.return_value = MagicMock(id='cs_x', url='https://checkout/x')
        user = make_user()
        make_gateway(user)
        inv = make_invoice(user)
        link = make_link(inv)
        HttpClient().post(reverse('ip_stripe_checkout', args=[link.token]))
        success_url = mock_create.call_args.kwargs['success_url']
        self.assertIn('session_id={CHECKOUT_SESSION_ID}', success_url)
        self.assertNotIn('%7B', success_url)


# ── Stripe webhook ───────────────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestStripeWebhook(TestCase):

    def _payment(self):
        user = make_user()
        gw = make_gateway(user)
        inv = make_invoice(user, status='sent')
        return InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='stripe',
            provider_payment_id='cs_hook_1', amount=inv.total_amount,
            currency='USD', status='pending',
        )

    def _post_webhook(self):
        return HttpClient().post(
            reverse('ip_stripe_webhook'), data='{}', content_type='application/json',
            HTTP_STRIPE_SIGNATURE='t=1,v1=sig',
        )

    @patch('apps.invoice_payments.stripe.client.verify_webhook')
    def test_completed_event_marks_paid(self, mock_verify):
        payment = self._payment()
        mock_verify.return_value = {
            'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_hook_1', 'amount_total': 5000, 'payment_status': 'paid',
            }},
        }
        resp = self._post_webhook()
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        payment.invoice.refresh_from_db()
        self.assertEqual(payment.status, 'succeeded')
        self.assertIsNotNone(payment.paid_at)
        self.assertEqual(payment.invoice.status, 'paid')

    @patch('apps.invoice_payments.stripe.client.verify_webhook')
    def test_completed_event_deactivates_pay_links(self, mock_verify):
        """Paying an invoice retires its pay links so it can't be paid again."""
        payment = self._payment()
        link = make_link(payment.invoice)
        mock_verify.return_value = {
            'type': 'checkout.session.completed',
            'data': {'object': {'id': 'cs_hook_1', 'payment_status': 'paid'}},
        }
        self._post_webhook()
        link.refresh_from_db()
        self.assertFalse(link.is_active)
        # The terminal success page must still render for a retired link.
        resp = HttpClient().get(reverse('ip_pay_success', args=[link.token]))
        self.assertEqual(resp.status_code, 200)
        # ...but a fresh checkout for the now-paid invoice is rejected.
        resp = HttpClient().post(reverse('ip_stripe_checkout', args=[link.token]))
        self.assertIn(resp.status_code, (409, 410))

    @patch('apps.invoice_payments.stripe.client.verify_webhook')
    def test_webhook_replay_is_idempotent(self, mock_verify):
        payment = self._payment()
        mock_verify.return_value = {
            'type': 'checkout.session.completed',
            'data': {'object': {'id': 'cs_hook_1', 'payment_status': 'paid'}},
        }
        self._post_webhook()
        self._post_webhook()  # replay
        self.assertEqual(
            InvoicePayment.objects.filter(provider_payment_id='cs_hook_1').count(), 1,
        )
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'succeeded')

    @patch('apps.invoice_payments.stripe.client.verify_webhook')
    def test_completed_event_unpaid_stays_processing(self, mock_verify):
        """An async method not yet settled must not be marked paid prematurely."""
        payment = self._payment()
        mock_verify.return_value = {
            'type': 'checkout.session.completed',
            'data': {'object': {'id': 'cs_hook_1', 'payment_status': 'unpaid'}},
        }
        self._post_webhook()
        payment.refresh_from_db()
        payment.invoice.refresh_from_db()
        self.assertEqual(payment.status, 'processing')
        self.assertNotEqual(payment.invoice.status, 'paid')

    @patch('apps.invoice_payments.stripe.client.verify_webhook')
    def test_completed_event_captures_payer_email(self, mock_verify):
        payment = self._payment()
        mock_verify.return_value = {
            'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_hook_1', 'payment_status': 'paid',
                'customer_details': {'email': 'buyer@example.com'},
            }},
        }
        self._post_webhook()
        payment.refresh_from_db()
        self.assertEqual(payment.payer_email, 'buyer@example.com')

    @patch('apps.invoice_payments.stripe.client.verify_webhook',
           side_effect=ValueError('bad signature'))
    def test_bad_signature_returns_400(self, mock_verify):
        payment = self._payment()
        resp = self._post_webhook()
        self.assertEqual(resp.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'pending')


# ── Success-page reconciliation (webhook fallback) ───────────────────────────


@override_settings(**_SETTINGS)
class TestSuccessReconciliation(TestCase):

    def _pending_payment(self):
        user = make_user()
        gw = make_gateway(user)
        inv = make_invoice(user, status='sent')
        link = make_link(inv)
        payment = InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='stripe',
            provider_payment_id='cs_recon_1', amount=inv.total_amount,
            currency='USD', status='pending',
        )
        return link, payment

    @patch('apps.invoice_payments.stripe.client.retrieve_session')
    def test_success_page_settles_payment_when_webhook_missed(self, mock_retrieve):
        link, payment = self._pending_payment()
        mock_retrieve.return_value = {'id': 'cs_recon_1', 'payment_status': 'paid'}
        url = reverse('ip_pay_success', args=[link.token]) + '?session_id=cs_recon_1'
        resp = HttpClient().get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Payment received')
        payment.refresh_from_db()
        payment.invoice.refresh_from_db()
        self.assertEqual(payment.status, 'succeeded')
        self.assertEqual(payment.invoice.status, 'paid')

    @patch('apps.invoice_payments.stripe.client.retrieve_session')
    def test_success_page_shows_processing_when_not_yet_paid(self, mock_retrieve):
        link, payment = self._pending_payment()
        mock_retrieve.return_value = {'id': 'cs_recon_1', 'payment_status': 'unpaid'}
        url = reverse('ip_pay_success', args=[link.token]) + '?session_id=cs_recon_1'
        resp = HttpClient().get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Payment processing')
        payment.refresh_from_db()
        self.assertNotEqual(payment.status, 'succeeded')

    @patch('apps.invoice_payments.stripe.client.retrieve_session',
           side_effect=RuntimeError('Stripe down'))
    def test_success_page_renders_even_if_stripe_call_fails(self, mock_retrieve):
        link, _ = self._pending_payment()
        url = reverse('ip_pay_success', args=[link.token]) + '?session_id=cs_recon_1'
        resp = HttpClient().get(url)
        self.assertEqual(resp.status_code, 200)


# ── apply_payment_succeeded ──────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestApplyPayment(TestCase):

    def test_apply_is_idempotent(self):
        user = make_user()
        gw = make_gateway(user)
        inv = make_invoice(user, status='sent')
        InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='stripe',
            provider_payment_id='cs_x', amount=inv.total_amount,
            currency='USD', status='pending',
        )
        first = selectors.apply_payment_succeeded(
            provider='stripe', provider_payment_id='cs_x', raw_payload={'a': 1},
        )
        second = selectors.apply_payment_succeeded(
            provider='stripe', provider_payment_id='cs_x', raw_payload={'a': 2},
        )
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(second.status, 'succeeded')
        # Replay did not overwrite the first payload.
        self.assertEqual(second.raw_payload, {'a': 1})


# ── Permissions ──────────────────────────────────────────────────────────────


@override_settings(**_SETTINGS)
class TestPermissions(TestCase):

    def test_gateway_pages_require_login(self):
        resp = HttpClient().get(reverse('ip_gateway_list'))
        self.assertEqual(resp.status_code, 302)

    def test_user_cannot_mint_link_for_others_invoice(self):
        owner = make_user('owner@example.com')
        intruder = make_user('intruder@example.com')
        inv = make_invoice(owner)
        c = HttpClient()
        c.force_login(intruder)
        resp = c.post(reverse('ip_create_link', args=[inv.pk]))
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(InvoicePayLink.objects.filter(invoice=inv).exists())

    def test_owner_can_mint_link(self):
        owner = make_user('owner2@example.com')
        inv = make_invoice(owner)
        c = HttpClient()
        c.force_login(owner)
        resp = c.post(reverse('ip_create_link', args=[inv.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(InvoicePayLink.objects.filter(invoice=inv).exists())

    def test_create_link_reuses_existing_usable_link(self):
        owner = make_user('owner3@example.com')
        inv = make_invoice(owner)
        c = HttpClient()
        c.force_login(owner)
        c.post(reverse('ip_create_link', args=[inv.pk]))
        c.post(reverse('ip_create_link', args=[inv.pk]))
        self.assertEqual(InvoicePayLink.objects.filter(invoice=inv).count(), 1)


# ── Gateway management — single active, disable, re-enable ────────────────────


@override_settings(**_SETTINGS)
class TestGatewayManagement(TestCase):

    def test_connecting_new_gateway_disables_the_old_one(self):
        user = make_user()
        old = make_gateway(user, account_id='acct_old', is_active=True)
        c = HttpClient()
        c.force_login(user)
        resp = c.post(reverse('ip_gateway_connect'), {'secret_key': 'sk_test_new'})
        self.assertEqual(resp.status_code, 302)
        old.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertEqual(
            PaymentGatewayConfig.objects.filter(user=user, is_active=True).count(), 1,
        )

    def test_disable_gateway(self):
        user = make_user()
        gw = make_gateway(user, is_active=True)
        c = HttpClient()
        c.force_login(user)
        c.post(reverse('ip_gateway_disable', args=[gw.pk]))
        gw.refresh_from_db()
        self.assertFalse(gw.is_active)

    def test_reenable_activates_and_disables_others(self):
        user = make_user()
        active = make_gateway(user, account_id='acct_a', is_active=True)
        disabled = make_gateway(user, account_id='acct_b', is_active=False)
        c = HttpClient()
        c.force_login(user)
        resp = c.post(reverse('ip_gateway_enable', args=[disabled.pk]))
        self.assertEqual(resp.status_code, 302)
        active.refresh_from_db()
        disabled.refresh_from_db()
        self.assertFalse(active.is_active)
        self.assertTrue(disabled.is_active)
        self.assertEqual(
            PaymentGatewayConfig.objects.filter(user=user, is_active=True).count(), 1,
        )

    def test_enable_requires_ownership(self):
        owner = make_user('gw_owner@example.com')
        intruder = make_user('gw_intruder@example.com')
        gw = make_gateway(owner, is_active=False)
        c = HttpClient()
        c.force_login(intruder)
        resp = c.post(reverse('ip_gateway_enable', args=[gw.pk]))
        self.assertEqual(resp.status_code, 404)
        gw.refresh_from_db()
        self.assertFalse(gw.is_active)


# ── PayPal provider (direct-credentials mode) ────────────────────────────────


@override_settings(**_SETTINGS, PAYPAL_ENABLED=True)
class TestPayPal(TestCase):

    def test_paypal_routes_resolve(self):
        self.assertEqual(reverse('ip_paypal_checkout', args=['tok']), '/paypal/checkout/tok/')
        self.assertEqual(reverse('ip_paypal_return', args=['tok']), '/paypal/return/tok/')
        self.assertEqual(reverse('ip_paypal_webhook'), '/paypal/webhook/')

    @patch('apps.invoice_payments.paypal.client.create_order')
    def test_create_checkout_makes_pending_payment(self, mock_create):
        mock_create.return_value = ('PP_ORDER_1', 'https://www.paypal.com/checkoutnow?token=PP_ORDER_1')
        user = make_user()
        make_paypal_gateway(user)
        inv = make_invoice(user)
        link = make_link(inv)

        resp = HttpClient().post(reverse('ip_paypal_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['url'], 'https://www.paypal.com/checkoutnow?token=PP_ORDER_1')

        payment = InvoicePayment.objects.get(provider_payment_id='PP_ORDER_1')
        self.assertEqual(payment.provider, 'paypal')
        self.assertEqual(payment.status, 'pending')
        self.assertEqual(payment.invoice, inv)

    def test_checkout_without_paypal_gateway_returns_409(self):
        user = make_user()
        inv = make_invoice(user)
        link = make_link(inv)
        resp = HttpClient().post(reverse('ip_paypal_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 409)

    @patch('apps.invoice_payments.paypal.client.create_order')
    def test_checkout_blocked_when_invoice_already_paid(self, mock_create):
        user = make_user()
        make_paypal_gateway(user)
        inv = make_invoice(user, status='paid')
        link = make_link(inv)
        resp = HttpClient().post(reverse('ip_paypal_checkout', args=[link.token]))
        self.assertEqual(resp.status_code, 409)
        mock_create.assert_not_called()

    @patch('apps.invoice_payments.paypal.client.capture_order')
    def test_capture_return_marks_paid(self, mock_capture):
        mock_capture.return_value = {
            'status': 'COMPLETED',
            'payer': {'email_address': 'buyer@example.com'},
        }
        user = make_user()
        gw = make_paypal_gateway(user)
        inv = make_invoice(user, status='sent')
        link = make_link(inv)
        payment = InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='paypal',
            provider_payment_id='PP_ORDER_2', amount=inv.total_amount,
            currency='USD', status='pending',
        )
        url = reverse('ip_paypal_return', args=[link.token]) + '?token=PP_ORDER_2'
        resp = HttpClient().get(url)
        self.assertEqual(resp.status_code, 302)
        payment.refresh_from_db()
        payment.invoice.refresh_from_db()
        self.assertEqual(payment.status, 'succeeded')
        self.assertEqual(payment.invoice.status, 'paid')
        self.assertEqual(payment.payer_email, 'buyer@example.com')

    @patch('apps.invoice_payments.paypal.client.verify_webhook', return_value=True)
    def test_webhook_capture_completed_marks_paid(self, mock_verify):
        user = make_user()
        gw = make_paypal_gateway(user)
        inv = make_invoice(user, status='sent')
        payment = InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='paypal',
            provider_payment_id='PP_ORDER_3', amount=inv.total_amount,
            currency='USD', status='pending',
        )
        event = {
            'event_type': 'PAYMENT.CAPTURE.COMPLETED',
            'resource': {
                'id': 'CAPTURE_X',
                'supplementary_data': {'related_ids': {'order_id': 'PP_ORDER_3'}},
            },
        }
        resp = HttpClient().post(
            reverse('ip_paypal_webhook'), data=json.dumps(event),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'succeeded')
        self.assertEqual(payment.invoice.status, 'paid')

    @patch('apps.invoice_payments.paypal.client.capture_order',
           side_effect=RuntimeError('ORDER_ALREADY_CAPTURED'))
    @patch('apps.invoice_payments.paypal.client.verify_webhook', return_value=True)
    def test_webhook_survives_capture_error(self, mock_verify, mock_capture):
        """A capture failure in the webhook must not 500 — no PayPal retry loop."""
        user = make_user()
        gw = make_paypal_gateway(user)
        inv = make_invoice(user, status='sent')
        InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='paypal',
            provider_payment_id='PP_ORDER_5', amount=inv.total_amount,
            currency='USD', status='pending',
        )
        event = {'event_type': 'CHECKOUT.ORDER.APPROVED', 'resource': {'id': 'PP_ORDER_5'}}
        resp = HttpClient().post(
            reverse('ip_paypal_webhook'), data=json.dumps(event),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)

    @patch('apps.invoice_payments.paypal.client.verify_webhook', return_value=False)
    def test_webhook_bad_signature_returns_400(self, mock_verify):
        user = make_user()
        gw = make_paypal_gateway(user)
        inv = make_invoice(user, status='sent')
        InvoicePayment.objects.create(
            invoice=inv, gateway=gw, provider='paypal',
            provider_payment_id='PP_ORDER_4', amount=inv.total_amount,
            currency='USD', status='pending',
        )
        event = {'event_type': 'CHECKOUT.ORDER.APPROVED', 'resource': {'id': 'PP_ORDER_4'}}
        resp = HttpClient().post(
            reverse('ip_paypal_webhook'), data=json.dumps(event),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_connecting_paypal_disables_active_stripe(self):
        """One active gateway across providers — connecting PayPal disables Stripe."""
        user = make_user()
        stripe_gw = make_gateway(user, is_active=True)
        c = HttpClient()
        c.force_login(user)
        resp = c.post(reverse('ip_gateway_connect'), {
            'provider': 'paypal',
            'client_id': 'AY_live', 'secret': 'EL_live', 'environment': 'sandbox',
        })
        self.assertEqual(resp.status_code, 302)
        stripe_gw.refresh_from_db()
        self.assertFalse(stripe_gw.is_active)
        self.assertEqual(
            PaymentGatewayConfig.objects.filter(user=user, is_active=True).count(), 1,
        )
        active = PaymentGatewayConfig.objects.get(user=user, is_active=True)
        self.assertEqual(active.provider, 'paypal')
