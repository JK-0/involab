"""
Phase 8 tests — billing module.

Groups:
  TestChoosePlan              — gateway selector page access and content
  TestBuyPages                — individual gateway buy pages render correctly
  TestCashfreeApplyPayment    — atomic credit application, idempotency
  TestLSApplyPayment          — atomic credit application, idempotency
  TestCryptoApplyPayment      — atomic credit application, idempotency, flag tracking
  TestCashfreeCreateOrder     — AJAX order creation with mocked client
  TestLSCreateCheckout        — AJAX checkout creation with mocked client
  TestCryptoCreatePayment     — AJAX payment creation with mocked client
  TestCryptoStatusPoll        — status polling and credit application
  TestCashfreeReturn          — payment return flow with mocked client
  TestCashfreeRecover         — recovery flow with mocked client
"""
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, Client as HttpClient, override_settings
from django.utils import timezone

from apps.billing.models import CFPaymentRecord, CryptoPayment, LSPaymentRecord
from apps.db.models import UserBalance

_SIMPLE_STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

User = get_user_model()


def make_user(email='billing@example.com', password='testpass'):
    return User.objects.create_user(username=email, email=email, password=password)


# ── Choose plan page ────────────────────────────────────────────────────────


@override_settings(
    STORAGES=_SIMPLE_STORAGES,
    CF_ENABLED=True, LS_ENABLED=True, CRYPTO_ENABLED=True,
)
class TestChoosePlan(TestCase):

    def setUp(self):
        self.user = make_user()
        self.http = HttpClient()
        self.http.force_login(self.user)

    def test_anonymous_redirected(self):
        resp = HttpClient().get('/billing/')
        self.assertEqual(resp.status_code, 302)

    def test_authenticated_200(self):
        resp = self.http.get('/billing/')
        self.assertEqual(resp.status_code, 200)

    def test_shows_crypto_option(self):
        resp = self.http.get('/billing/')
        self.assertContains(resp, 'Pay with Crypto')

    def test_shows_card_option(self):
        resp = self.http.get('/billing/')
        self.assertContains(resp, 'Visa, Mastercard')

    def test_shows_upi_option(self):
        resp = self.http.get('/billing/')
        self.assertContains(resp, 'UPI')

    def test_shows_all_three_credit_counts(self):
        resp = self.http.get('/billing/')
        self.assertContains(resp, '10 invoice credits')

    def test_ls_card_hidden_when_disabled(self):
        with self.settings(LS_ENABLED=False):
            resp = self.http.get('/billing/')
        self.assertNotContains(resp, 'Visa, Mastercard')

    def test_crypto_card_hidden_when_disabled(self):
        with self.settings(CRYPTO_ENABLED=False):
            resp = self.http.get('/billing/')
        self.assertNotContains(resp, 'Pay with Crypto')


# ── Buy pages ───────────────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestBuyPages(TestCase):

    def setUp(self):
        self.user = make_user('buy@example.com')
        self.http = HttpClient()
        self.http.force_login(self.user)

    def test_cashfree_buy_page(self):
        resp = self.http.get('/billing/cf/buy/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Buy Credits')

    def test_lemonsqueezy_buy_page(self):
        resp = self.http.get('/billing/ls/buy/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Buy Credits')

    def test_crypto_buy_page(self):
        resp = self.http.get('/billing/crypto/buy/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Pay with Crypto')

    def test_buy_pages_require_login(self):
        anon = HttpClient()
        self.assertEqual(anon.get('/billing/cf/buy/').status_code, 302)
        self.assertEqual(anon.get('/billing/ls/buy/').status_code, 302)
        self.assertEqual(anon.get('/billing/crypto/buy/').status_code, 302)


# ── Cashfree _apply_payment ─────────────────────────────────────────────────


class TestCashfreeApplyPayment(TestCase):

    def setUp(self):
        self.user = make_user('cf@example.com')
        UserBalance.objects.filter(user=self.user).update(credits=0)

    def test_credits_added(self):
        from apps.billing.cashfree.views import _apply_payment
        result = _apply_payment(self.user, 'order_001')
        self.assertEqual(result, 10)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)

    def test_payment_record_created(self):
        from apps.billing.cashfree.views import _apply_payment
        _apply_payment(self.user, 'order_002')
        self.assertTrue(CFPaymentRecord.objects.filter(cf_order_id='order_002').exists())

    def test_idempotency(self):
        from apps.billing.cashfree.views import _apply_payment
        _apply_payment(self.user, 'order_dup')
        result = _apply_payment(self.user, 'order_dup')
        self.assertEqual(result, 0)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)
        self.assertEqual(CFPaymentRecord.objects.filter(cf_order_id='order_dup').count(), 1)

    def test_multiple_distinct_orders(self):
        from apps.billing.cashfree.views import _apply_payment
        _apply_payment(self.user, 'order_a')
        _apply_payment(self.user, 'order_b')
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 20)


# ── LemonSqueezy _apply_ls_payment ──────────────────────────────────────────


class TestLSApplyPayment(TestCase):

    def setUp(self):
        self.user = make_user('ls@example.com')
        UserBalance.objects.filter(user=self.user).update(credits=0)

    def test_credits_added(self):
        from apps.billing.lemonsqueezy.views import _apply_ls_payment
        result = _apply_ls_payment(self.user, 'ls_order_001')
        self.assertEqual(result, 10)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)

    def test_payment_record_created(self):
        from apps.billing.lemonsqueezy.views import _apply_ls_payment
        _apply_ls_payment(self.user, 'ls_order_002')
        self.assertTrue(LSPaymentRecord.objects.filter(ls_order_id='ls_order_002').exists())

    def test_idempotency(self):
        from apps.billing.lemonsqueezy.views import _apply_ls_payment
        _apply_ls_payment(self.user, 'ls_dup')
        result = _apply_ls_payment(self.user, 'ls_dup')
        self.assertEqual(result, 0)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)
        self.assertEqual(LSPaymentRecord.objects.filter(ls_order_id='ls_dup').count(), 1)


# ── Crypto _apply_crypto_payment ────────────────────────────────────────────


class TestCryptoApplyPayment(TestCase):

    def setUp(self):
        self.user = make_user('crypto@example.com')
        UserBalance.objects.filter(user=self.user).update(credits=0)
        self.payment = CryptoPayment.objects.create(
            user=self.user,
            nowpayments_id='np_001',
            pay_currency='btc',
            pay_amount=Decimal('0.00001'),
            pay_address='1BitcoinAddress',
            price_usd=Decimal('1.00'),
            credits_to_add=10,
            status='finished',
            expires_at=timezone.now() + timedelta(minutes=20),
        )

    def test_credits_added(self):
        from apps.billing.crypto.views import _apply_crypto_payment
        result = _apply_crypto_payment(self.payment)
        self.assertEqual(result, 10)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)

    def test_credits_applied_flag_set(self):
        from apps.billing.crypto.views import _apply_crypto_payment
        _apply_crypto_payment(self.payment)
        self.payment.refresh_from_db()
        self.assertTrue(self.payment.credits_applied)

    def test_idempotency(self):
        from apps.billing.crypto.views import _apply_crypto_payment
        _apply_crypto_payment(self.payment)
        result = _apply_crypto_payment(self.payment)
        self.assertEqual(result, 0)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)


# ── Cashfree create_order AJAX ──────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestCashfreeCreateOrder(TestCase):

    def setUp(self):
        self.user = make_user('cf_ajax@example.com')
        self.http = HttpClient()
        self.http.force_login(self.user)

    @patch('apps.billing.cashfree.views.cashfree.create_order')
    def test_success(self, mock_create):
        mock_create.return_value = {
            'order_id': 'involab_1_1234567890',
            'payment_session_id': 'session_abc',
        }
        resp = self.http.post(
            '/billing/cf/create-order/',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn('payment_session_id', data)
        self.assertEqual(data['payment_session_id'], 'session_abc')

    @patch('apps.billing.cashfree.views.cashfree.create_order')
    def test_api_failure_returns_502(self, mock_create):
        mock_create.side_effect = Exception('API down')
        resp = self.http.post(
            '/billing/cf/create-order/',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 502)

    def test_get_not_allowed(self):
        resp = self.http.get('/billing/cf/create-order/')
        self.assertEqual(resp.status_code, 405)

    def test_anonymous_redirected(self):
        resp = HttpClient().post('/billing/cf/create-order/')
        self.assertEqual(resp.status_code, 302)


# ── LemonSqueezy create_checkout AJAX ───────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestLSCreateCheckout(TestCase):

    def setUp(self):
        self.user = make_user('ls_ajax@example.com')
        self.http = HttpClient()
        self.http.force_login(self.user)

    @patch('apps.billing.lemonsqueezy.views.lemonsqueezy.create_checkout')
    def test_success(self, mock_create):
        mock_create.return_value = {
            'data': {'attributes': {'url': 'https://checkout.lemonsqueezy.com/pay/abc'}},
        }
        resp = self.http.post(
            '/billing/ls/create-checkout/',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn('checkout_url', data)

    @patch('apps.billing.lemonsqueezy.views.lemonsqueezy.create_checkout')
    def test_api_failure_returns_502(self, mock_create):
        mock_create.side_effect = Exception('API down')
        resp = self.http.post(
            '/billing/ls/create-checkout/',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 502)

    def test_get_not_allowed(self):
        resp = self.http.get('/billing/ls/create-checkout/')
        self.assertEqual(resp.status_code, 405)


# ── Crypto create_payment AJAX ──────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestCryptoCreatePayment(TestCase):

    def setUp(self):
        self.user = make_user('crypto_ajax@example.com')
        self.http = HttpClient()
        self.http.force_login(self.user)

    @patch('apps.billing.crypto.views.nowpayments.create_payment')
    def test_success(self, mock_create):
        mock_create.return_value = {
            'payment_id': 99999,
            'pay_address': '1BitcoinAddress123',
            'pay_amount': '0.00010000',
            'pay_currency': 'btc',
            'payment_status': 'waiting',
        }
        resp = self.http.post(
            '/billing/crypto/create/',
            data=json.dumps({'pay_currency': 'btc'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn('pay_address', data)
        self.assertIn('payment_id', data)
        self.assertTrue(CryptoPayment.objects.filter(nowpayments_id='99999').exists())

    @patch('apps.billing.crypto.views.nowpayments.create_payment')
    def test_api_failure_returns_502(self, mock_create):
        mock_create.side_effect = Exception('API down')
        resp = self.http.post(
            '/billing/crypto/create/',
            data=json.dumps({'pay_currency': 'btc'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 502)

    def test_unsupported_currency_returns_400(self):
        resp = self.http.post(
            '/billing/crypto/create/',
            data=json.dumps({'pay_currency': 'fakecoin'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_invalid_payload_returns_400(self):
        resp = self.http.post(
            '/billing/crypto/create/',
            data='not json',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_get_not_allowed(self):
        resp = self.http.get('/billing/crypto/create/')
        self.assertEqual(resp.status_code, 405)


# ── Crypto status polling ───────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestCryptoStatusPoll(TestCase):

    def setUp(self):
        self.user = make_user('poll@example.com')
        UserBalance.objects.filter(user=self.user).update(credits=0)
        self.http = HttpClient()
        self.http.force_login(self.user)
        self.payment = CryptoPayment.objects.create(
            user=self.user,
            nowpayments_id='poll_001',
            pay_currency='btc',
            pay_amount=Decimal('0.00001'),
            pay_address='1PollAddress',
            price_usd=Decimal('1.00'),
            credits_to_add=10,
            status='waiting',
            expires_at=timezone.now() + timedelta(minutes=20),
        )

    @patch('apps.billing.crypto.views.nowpayments.get_payment_status')
    def test_waiting_status(self, mock_status):
        mock_status.return_value = {'payment_status': 'waiting'}
        resp = self.http.get(f'/billing/crypto/status/{self.payment.nowpayments_id}/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'waiting')
        self.assertFalse(data['credits_applied'])

    @patch('apps.billing.crypto.views.nowpayments.get_payment_status')
    def test_finished_applies_credits(self, mock_status):
        mock_status.return_value = {'payment_status': 'finished'}
        resp = self.http.get(f'/billing/crypto/status/{self.payment.nowpayments_id}/')
        data = resp.json()
        self.assertEqual(data['status'], 'finished')
        self.assertTrue(data['credits_applied'])
        self.assertEqual(data['credits_added'], 10)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)

    @patch('apps.billing.crypto.views.nowpayments.get_payment_status')
    def test_confirmed_applies_credits(self, mock_status):
        mock_status.return_value = {'payment_status': 'confirmed'}
        resp = self.http.get(f'/billing/crypto/status/{self.payment.nowpayments_id}/')
        data = resp.json()
        self.assertTrue(data['credits_applied'])

    def test_already_applied_returns_cached(self):
        self.payment.credits_applied = True
        self.payment.status = 'finished'
        self.payment.save()
        resp = self.http.get(f'/billing/crypto/status/{self.payment.nowpayments_id}/')
        data = resp.json()
        self.assertTrue(data['credits_applied'])

    def test_wrong_user_gets_404(self):
        other = make_user('other@example.com')
        http2 = HttpClient()
        http2.force_login(other)
        resp = http2.get(f'/billing/crypto/status/{self.payment.nowpayments_id}/')
        self.assertEqual(resp.status_code, 404)

    def test_nonexistent_payment_gets_404(self):
        resp = self.http.get('/billing/crypto/status/nonexistent/')
        self.assertEqual(resp.status_code, 404)


# ── Cashfree payment return ─────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestCashfreeReturn(TestCase):

    def setUp(self):
        self.user = make_user('cfreturn@example.com')
        UserBalance.objects.filter(user=self.user).update(credits=0)
        self.http = HttpClient()
        self.http.force_login(self.user)

    @patch('apps.billing.cashfree.views.cashfree.get_order')
    def test_paid_order_applies_credits(self, mock_get):
        mock_get.return_value = {'order_status': 'PAID'}
        order_id = f'involab_{self.user.pk}_123'
        resp = self.http.get(f'/billing/cf/return/?order_id={order_id}')
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)
        self.assertTrue(CFPaymentRecord.objects.filter(cf_order_id=order_id).exists())

    @patch('apps.billing.cashfree.views.cashfree.get_order')
    def test_expired_order_no_credits(self, mock_get):
        mock_get.return_value = {'order_status': 'EXPIRED'}
        order_id = f'involab_{self.user.pk}_456'
        self.http.get(f'/billing/cf/return/?order_id={order_id}')
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 0)

    def test_missing_order_id_redirects(self):
        resp = self.http.get('/billing/cf/return/')
        self.assertEqual(resp.status_code, 302)

    def test_wrong_user_prefix_rejected(self):
        resp = self.http.get('/billing/cf/return/?order_id=involab_99999_123')
        self.assertEqual(resp.status_code, 302)


# ── Cashfree recovery ──────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestCashfreeRecover(TestCase):

    def setUp(self):
        self.user = make_user('cfrecover@example.com')
        UserBalance.objects.filter(user=self.user).update(credits=0)
        self.http = HttpClient()
        self.http.force_login(self.user)

    @patch('apps.billing.cashfree.views.cashfree.get_order')
    def test_recover_paid_order(self, mock_get):
        mock_get.return_value = {'order_status': 'PAID'}
        order_id = f'involab_{self.user.pk}_789'
        session = self.http.session
        session['pending_cf_order_id'] = order_id
        session.save()
        resp = self.http.get('/billing/cf/recover/')
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 10)

    def test_no_pending_order(self):
        resp = self.http.get('/billing/cf/recover/')
        self.assertEqual(resp.status_code, 302)


# ── Payment model str/meta ──────────────────────────────────────────────────


class TestPaymentModels(TestCase):

    def setUp(self):
        self.user = make_user('model@example.com')

    def test_payment_record_str(self):
        rec = CFPaymentRecord(user=self.user, cf_order_id='test_123', credits_added=10)
        self.assertIn('test_123', str(rec))
        self.assertIn('+10', str(rec))

    def test_ls_payment_record_str(self):
        rec = LSPaymentRecord(user=self.user, ls_order_id='ls_123', credits_added=10)
        self.assertIn('ls_123', str(rec))

    def test_crypto_payment_str(self):
        rec = CryptoPayment(
            user=self.user, nowpayments_id='np_123', pay_currency='btc',
            pay_amount=Decimal('0.001'), pay_address='addr', status='waiting',
            expires_at=timezone.now(),
        )
        self.assertIn('BTC', str(rec))
        self.assertIn('waiting', str(rec))

    def test_payment_record_ordering(self):
        self.assertEqual(CFPaymentRecord._meta.ordering, ['-created_at'])

    def test_crypto_status_choices(self):
        choices = [c[0] for c in CryptoPayment.STATUS_CHOICES]
        self.assertIn('finished', choices)
        self.assertIn('waiting', choices)
        self.assertIn('expired', choices)
