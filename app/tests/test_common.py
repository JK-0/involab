"""
Phase 2 tests — common package.

Groups:
  TestMockInvoiceContext   — mock_invoice_context() returns well-formed data
  TestInvoiceItemInlineMixin — mixin has correct field config
  TestInvoiceRenderHtml    — render_invoice_html() with a real Django Template
  TestInvoiceRenderPdfSignature — render_invoice_pdf() bytes start with %PDF
  TestA4ScreenCSS          — CSS constant is non-empty string
"""
import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch, PropertyMock

from django.test import TestCase


class TestMockInvoiceContext(TestCase):

    def _ctx(self):
        from common.admin_mixins import mock_invoice_context
        return mock_invoice_context()

    def test_returns_dict_with_required_keys(self):
        ctx = self._ctx()
        for key in ('invoice', 'company', 'brand'):
            with self.subTest(key=key):
                self.assertIn(key, ctx)

    def test_invoice_has_invoice_number(self):
        self.assertEqual(self._ctx()['invoice'].invoice_number, 'INV-2026-001')

    def test_invoice_items_all_returns_list(self):
        items = list(self._ctx()['invoice'].items.all())
        self.assertEqual(len(items), 3)

    def test_each_item_has_required_fields(self):
        for item in self._ctx()['invoice'].items.all():
            with self.subTest(item=item.description):
                self.assertTrue(hasattr(item, 'description'))
                self.assertTrue(hasattr(item, 'quantity'))
                self.assertTrue(hasattr(item, 'unit_price'))
                self.assertTrue(hasattr(item, 'amount'))

    def test_company_has_name(self):
        self.assertTrue(bool(self._ctx()['company'].name))

    def test_brand_is_same_object_as_company(self):
        ctx = self._ctx()
        self.assertIs(ctx['brand'], ctx['company'])

    def test_invoice_date_is_date_object(self):
        self.assertIsInstance(self._ctx()['invoice'].date, datetime.date)

    def test_decimal_amounts(self):
        inv = self._ctx()['invoice']
        self.assertIsInstance(inv.total_amount, Decimal)
        self.assertIsInstance(inv.subtotal, Decimal)


class TestInvoiceItemInlineMixin(TestCase):

    def _mixin(self):
        from common.admin_mixins import InvoiceItemInlineMixin
        return InvoiceItemInlineMixin

    def test_fields_contains_required_columns(self):
        for f in ('description', 'unit', 'quantity', 'unit_price', 'amount'):
            with self.subTest(field=f):
                self.assertIn(f, self._mixin().fields)

    def test_amount_is_readonly(self):
        self.assertIn('amount', self._mixin().readonly_fields)

    def test_extra_is_one(self):
        self.assertEqual(self._mixin().extra, 1)


class TestA4ScreenCSS(TestCase):

    def test_is_non_empty_string(self):
        from common.admin_mixins import A4_SCREEN_CSS
        self.assertIsInstance(A4_SCREEN_CSS, str)
        self.assertTrue(len(A4_SCREEN_CSS) > 0)

    def test_contains_style_tag(self):
        from common.admin_mixins import A4_SCREEN_CSS
        self.assertIn('<style>', A4_SCREEN_CSS)

    def test_targets_screen_media(self):
        from common.admin_mixins import A4_SCREEN_CSS
        self.assertIn('@media screen', A4_SCREEN_CSS)


class TestInvoiceRenderHtml(TestCase):

    def _make_invoice(self, html_content='<p>{{ invoice.invoice_number }}</p>'):
        template = SimpleNamespace(html_content=html_content)
        company = SimpleNamespace(name='ACME')
        invoice = SimpleNamespace(
            invoice_number='INV-TEST-001',
            template=template,
            company=company,
        )
        return invoice

    def test_returns_string(self):
        from common.invoice_render import render_invoice_html
        result = render_invoice_html(self._make_invoice())
        self.assertIsInstance(result, str)

    def test_renders_invoice_number(self):
        from common.invoice_render import render_invoice_html
        result = render_invoice_html(self._make_invoice())
        self.assertIn('INV-TEST-001', result)

    def test_raises_value_error_when_no_template(self):
        from common.invoice_render import render_invoice_html
        invoice = SimpleNamespace(invoice_number='INV-X', template=None, company=None)
        with self.assertRaises(ValueError):
            render_invoice_html(invoice)

    def test_error_message_contains_invoice_number(self):
        from common.invoice_render import render_invoice_html
        invoice = SimpleNamespace(invoice_number='INV-ERR-42', template=None, company=None)
        with self.assertRaises(ValueError) as cm:
            render_invoice_html(invoice)
        self.assertIn('INV-ERR-42', str(cm.exception))


class TestInvoiceRenderPdf(TestCase):

    def _make_invoice(self):
        template = SimpleNamespace(html_content='<html><head></head><body>Test PDF</body></html>')
        company = SimpleNamespace(name='ACME')
        return SimpleNamespace(
            invoice_number='INV-PDF-001',
            template=template,
            company=company,
        )

    def test_returns_bytes_starting_with_pdf_signature(self):
        from common.invoice_render import render_invoice_pdf
        try:
            result = render_invoice_pdf(self._make_invoice(), 'http://testserver/')
            self.assertIsInstance(result, bytes)
            self.assertTrue(result.startswith(b'%PDF'))
        except Exception as e:
            if 'weasyprint' in str(e).lower() or 'cairo' in str(e).lower():
                self.skipTest(f'weasyprint not available in this environment: {e}')
            raise

    def test_raises_value_error_when_no_template(self):
        from common.invoice_render import render_invoice_pdf
        invoice = SimpleNamespace(invoice_number='INV-X', template=None, company=None)
        with self.assertRaises(ValueError):
            render_invoice_pdf(invoice, 'http://testserver/')
