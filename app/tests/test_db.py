"""
Phase 3 tests — db module.

Groups:
  TestEmailBackend      — authenticate() by email, wrong password, inactive user
  TestOTPToken          — is_valid(), expired, used
  TestUserBalanceSignal — auto-created with 10 credits on new user
  TestCompany           — CRUD
  TestClient            — CRUD
  TestInvoice           — CRUD, recalculate(), status choices
  TestInvoiceItem       — save() triggers recalculate, delete() triggers recalculate
"""
import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

User = get_user_model()


# ── helpers ───────────────────────────────────────────────────────────────────

def make_user(email='test@example.com', password='pass1234'):
    user = User.objects.create_user(username=email, email=email, password=password)
    return user


def make_company(user=None, name='ACME Ltd'):
    from apps.db.models import Company
    return Company.objects.create(name=name, address='123 Main St', created_by=user)


def make_client(user=None, name='Bob'):
    from apps.db.models import Client
    return Client.objects.create(name=name, created_by=user)


def make_invoice(company, user=None, number='INV-001'):
    from apps.db.models import Invoice
    return Invoice.objects.create(
        company=company,
        invoice_number=number,
        date=datetime.date.today(),
        created_by=user,
    )


# ── EmailBackend ──────────────────────────────────────────────────────────────

class TestEmailBackend(TestCase):

    def setUp(self):
        self.user = make_user('auth@example.com', 'secret123')

    def _auth(self, email, password):
        from apps.db.backends import EmailBackend
        return EmailBackend().authenticate(None, username=email, password=password)

    def test_correct_credentials_return_user(self):
        result = self._auth('auth@example.com', 'secret123')
        self.assertEqual(result, self.user)

    def test_wrong_password_returns_none(self):
        self.assertIsNone(self._auth('auth@example.com', 'wrong'))

    def test_unknown_email_returns_none(self):
        self.assertIsNone(self._auth('nobody@example.com', 'secret123'))

    def test_inactive_user_returns_none(self):
        self.user.is_active = False
        self.user.save()
        self.assertIsNone(self._auth('auth@example.com', 'secret123'))


# ── OTPToken ──────────────────────────────────────────────────────────────────

class TestOTPToken(TestCase):

    def setUp(self):
        self.user = make_user('otp@example.com')

    def _make_otp(self):
        from apps.db.models import OTPToken
        return OTPToken.objects.create(user=self.user)

    def test_token_is_6_digits(self):
        otp = self._make_otp()
        self.assertEqual(len(otp.token), 6)
        self.assertTrue(otp.token.isdigit())

    def test_fresh_token_is_valid(self):
        self.assertTrue(self._make_otp().is_valid())

    def test_used_token_is_invalid(self):
        otp = self._make_otp()
        otp.is_used = True
        otp.save()
        self.assertFalse(otp.is_valid())

    def test_expired_token_is_invalid(self):
        from apps.db.models import OTPToken
        otp = OTPToken.objects.create(user=self.user)
        otp.expires_at = timezone.now() - timezone.timedelta(seconds=1)
        otp.save()
        self.assertFalse(otp.is_valid())

    def test_expires_at_is_set_on_create(self):
        otp = self._make_otp()
        self.assertGreater(otp.expires_at, timezone.now())

    def test_token_not_regenerated_on_update(self):
        otp = self._make_otp()
        original_token = otp.token
        otp.is_used = True
        otp.save()
        otp.refresh_from_db()
        self.assertEqual(otp.token, original_token)

    def test_str_contains_email(self):
        self.assertIn('otp@example.com', str(self._make_otp()))


# ── UserBalance signal ────────────────────────────────────────────────────────

class TestUserBalanceSignal(TestCase):

    def test_balance_created_with_10_credits_on_new_user(self):
        from apps.db.models import UserBalance
        user = make_user('newuser@example.com')
        balance = UserBalance.objects.get(user=user)
        self.assertEqual(balance.credits, 10)

    def test_balance_not_duplicated_on_user_save(self):
        from apps.db.models import UserBalance
        user = make_user('once@example.com')
        user.first_name = 'Updated'
        user.save()
        self.assertEqual(UserBalance.objects.filter(user=user).count(), 1)

    def test_str_contains_email_and_credits(self):
        from apps.db.models import UserBalance
        user = make_user('bal@example.com')
        balance = UserBalance.objects.get(user=user)
        s = str(balance)
        self.assertIn('bal@example.com', s)
        self.assertIn('10', s)


# ── Company ───────────────────────────────────────────────────────────────────

class TestCompany(TestCase):

    def test_create_and_retrieve(self):
        from apps.db.models import Company
        user = make_user('co@example.com')
        co = make_company(user=user, name='Widget Corp')
        self.assertEqual(Company.objects.get(pk=co.pk).name, 'Widget Corp')

    def test_str_is_name(self):
        co = make_company(name='Str Corp')
        self.assertEqual(str(co), 'Str Corp')

    def test_optional_fields_default_blank(self):
        from apps.db.models import Company
        co = Company.objects.create(name='Minimal', address='Somewhere')
        self.assertEqual(co.website, '')
        self.assertEqual(co.tax_number, '')


# ── Client ────────────────────────────────────────────────────────────────────

class TestClient(TestCase):

    def test_create_and_retrieve(self):
        from apps.db.models import Client
        client = make_client(name='Alice')
        self.assertEqual(Client.objects.get(pk=client.pk).name, 'Alice')

    def test_str_is_name(self):
        self.assertEqual(str(make_client(name='Bob')), 'Bob')

    def test_optional_fields_default_blank(self):
        client = make_client()
        self.assertEqual(client.email, '')
        self.assertEqual(client.gst_number, '')


# ── Invoice ───────────────────────────────────────────────────────────────────

class TestInvoice(TestCase):

    def setUp(self):
        self.user = make_user('inv@example.com')
        self.company = make_company(user=self.user)

    def test_create_and_retrieve(self):
        from apps.db.models import Invoice
        inv = make_invoice(self.company, self.user)
        self.assertEqual(Invoice.objects.get(pk=inv.pk).invoice_number, 'INV-001')

    def test_default_status_is_draft(self):
        inv = make_invoice(self.company, self.user)
        self.assertEqual(inv.status, 'draft')

    def test_status_choices(self):
        from apps.db.models import Invoice
        valid = {s for s, _ in Invoice.STATUS_CHOICES}
        self.assertEqual(valid, {'draft', 'sent', 'paid', 'overdue', 'cancelled'})

    def test_str_contains_invoice_number(self):
        inv = make_invoice(self.company, self.user, number='INV-STR')
        self.assertIn('INV-STR', str(inv))

    def test_unique_together_invoice_number_per_user(self):
        from django.db import IntegrityError
        make_invoice(self.company, self.user, number='INV-DUP')
        with self.assertRaises(IntegrityError):
            make_invoice(self.company, self.user, number='INV-DUP')

    def test_recalculate_with_no_items(self):
        from decimal import Decimal
        inv = make_invoice(self.company, self.user)
        inv.recalculate()
        inv.refresh_from_db()
        self.assertEqual(inv.subtotal, Decimal('0'))
        self.assertEqual(inv.total_amount, Decimal('0'))


# ── InvoiceItem ───────────────────────────────────────────────────────────────

class TestInvoiceItem(TestCase):

    def setUp(self):
        self.user = make_user('item@example.com')
        self.company = make_company(user=self.user)
        self.invoice = make_invoice(self.company, self.user)

    def _add_item(self, qty='2', price='50.00', desc='Widget'):
        from decimal import Decimal
        from apps.db.models import InvoiceItem
        return InvoiceItem.objects.create(
            invoice=self.invoice,
            description=desc,
            quantity=Decimal(qty),
            unit_price=Decimal(price),
        )

    def test_amount_computed_on_save(self):
        from decimal import Decimal
        item = self._add_item(qty='3', price='100.00')
        self.assertEqual(item.amount, Decimal('300.00'))

    def test_invoice_subtotal_updated_after_item_save(self):
        from decimal import Decimal
        self._add_item(qty='2', price='50.00')
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.subtotal, Decimal('100.00'))

    def test_two_items_sum_correctly(self):
        from decimal import Decimal
        self._add_item(qty='1', price='200.00', desc='A')
        self._add_item(qty='2', price='150.00', desc='B')
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.subtotal, Decimal('500.00'))

    def test_tax_calculated_correctly(self):
        from decimal import Decimal
        self.invoice.tax_rate = Decimal('10.00')
        self.invoice.save()
        self._add_item(qty='1', price='100.00')
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.tax_amount, Decimal('10.00'))
        self.assertEqual(self.invoice.total_amount, Decimal('110.00'))

    def test_discount_applied_in_total(self):
        from decimal import Decimal
        self.invoice.discount_amount = Decimal('20.00')
        self.invoice.save()
        self._add_item(qty='1', price='100.00')
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.total_amount, Decimal('80.00'))

    def test_delete_item_recalculates_invoice(self):
        from decimal import Decimal
        item = self._add_item(qty='1', price='100.00')
        item.delete()
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.subtotal, Decimal('0'))

    def test_str_contains_description(self):
        item = self._add_item(desc='Fancy Widget')
        self.assertIn('Fancy Widget', str(item))
