"""Tests for the api_v1 module — auth, rate limiting, and CRUD endpoints."""
import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.test import TestCase, RequestFactory, override_settings

from apps.api_v1.models import APIKey

User = get_user_model()

API_PREFIX = '/api/v1/'


def _api(client, method, path, data=None, api_key=None):
    """Shortcut for making API requests with optional X-API-Key header."""
    headers = {}
    if api_key:
        headers['HTTP_X_API_KEY'] = api_key
    fn = getattr(client, method)
    kwargs = {'content_type': 'application/json', **headers}
    if data is not None:
        kwargs['data'] = json.dumps(data)
    return fn(f'{API_PREFIX}{path}', **kwargs)


class TestAPIKeyModel(TestCase):
    """APIKey auto-generates a 64-char hex token on creation only."""

    def setUp(self):
        self.user = User.objects.create_user('apiuser@test.com', password='pass')

    def test_key_auto_generated(self):
        key = APIKey.objects.create(user=self.user, name='Test')
        self.assertEqual(len(key.key), 64)
        self.assertTrue(all(c in '0123456789abcdef' for c in key.key))

    def test_key_not_regenerated_on_update(self):
        key = APIKey.objects.create(user=self.user, name='Test')
        original = key.key
        key.name = 'Renamed'
        key.save()
        key.refresh_from_db()
        self.assertEqual(key.key, original)

    def test_str_representation(self):
        key = APIKey.objects.create(user=self.user, name='Prod')
        self.assertIn('Prod', str(key))
        self.assertIn(self.user.email, str(key))


class TestRequireAPIKey(TestCase):
    """The @require_api_key decorator rejects unauthenticated requests."""

    def setUp(self):
        self.user = User.objects.create_user('authtest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Active')

    def test_missing_header_returns_401(self):
        resp = self.client.get(f'{API_PREFIX}clients/')
        self.assertEqual(resp.status_code, 401)
        self.assertIn('Missing', resp.json()['error'])

    def test_invalid_key_returns_401(self):
        resp = _api(self.client, 'get', 'clients/', api_key='bad' * 16)
        self.assertEqual(resp.status_code, 401)
        self.assertIn('Invalid', resp.json()['error'])

    def test_inactive_key_returns_401(self):
        self.api_key.is_active = False
        self.api_key.save()
        resp = _api(self.client, 'get', 'clients/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 401)

    def test_valid_key_succeeds(self):
        resp = _api(self.client, 'get', 'clients/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 200)


class TestRateLimit(TestCase):
    """Exceeding the rate limit returns 429."""

    def setUp(self):
        self.user = User.objects.create_user('ratetest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Rate')

    def test_exceeding_rate_returns_429(self):
        def fake_ratelimit(**kwargs):
            """Simulate django_ratelimit marking the request as limited."""
            def decorator(fn):
                import functools
                @functools.wraps(fn)
                def wrapper(request, *args, **kw):
                    request.limited = True
                    return fn(request, *args, **kw)
                return wrapper
            return decorator
        fake_ratelimit.ALL = None

        with patch('apps.api_v1.auth.ratelimit', fake_ratelimit):
            from apps.api_v1.auth import require_api_key, rate_limit

            @require_api_key
            @rate_limit()
            def dummy_view(request):
                return JsonResponse({'ok': True})

        factory = RequestFactory()
        req = factory.get('/', HTTP_X_API_KEY=self.api_key.key)
        resp = dummy_view(req)
        self.assertEqual(resp.status_code, 429)


class TestClientsCRUD(TestCase):
    """CRUD operations on the clients endpoint."""

    def setUp(self):
        self.user = User.objects.create_user('clienttest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Key')

    def test_get_empty_list(self):
        resp = _api(self.client, 'get', 'clients/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['results'], [])
        self.assertEqual(body['count'], 0)

    def test_post_create_client(self):
        resp = _api(self.client, 'post', 'clients/', {'name': 'Acme Corp'}, self.api_key.key)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data['name'], 'Acme Corp')
        self.assertIn('id', data)

    def test_post_missing_name_returns_400(self):
        resp = _api(self.client, 'post', 'clients/', {'email': 'x@x.com'}, self.api_key.key)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('name', resp.json()['error'])

    def test_scoped_to_user(self):
        from apps.db.models import Client
        other = User.objects.create_user('other@test.com', password='pass')
        Client.objects.create(name='Other Client', created_by=other)
        Client.objects.create(name='My Client', created_by=self.user)
        resp = _api(self.client, 'get', 'clients/', api_key=self.api_key.key)
        names = [c['name'] for c in resp.json()['results']]
        self.assertIn('My Client', names)
        self.assertNotIn('Other Client', names)


class TestCompaniesCRUD(TestCase):
    """CRUD operations on the companies endpoint."""

    def setUp(self):
        self.user = User.objects.create_user('companytest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Key')

    def test_get_empty_list(self):
        resp = _api(self.client, 'get', 'companies/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['results'], [])
        self.assertEqual(body['count'], 0)

    def test_post_create_company(self):
        resp = _api(self.client, 'post', 'companies/', {'name': 'My Co'}, self.api_key.key)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['name'], 'My Co')

    def test_post_missing_name_returns_400(self):
        resp = _api(self.client, 'post', 'companies/', {'address': '123 St'}, self.api_key.key)
        self.assertEqual(resp.status_code, 400)


class TestInvoicesCRUD(TestCase):
    """CRUD operations on the invoices endpoint."""

    def setUp(self):
        from apps.db.models import Company
        self.user = User.objects.create_user('invtest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Key')
        self.company = Company.objects.create(name='TestCo', address='Addr', created_by=self.user)

    def test_get_empty_list(self):
        resp = _api(self.client, 'get', 'invoices/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['results'], [])
        self.assertEqual(body['count'], 0)

    def test_post_create_invoice_with_items(self):
        data = {
            'invoice_number': 'INV-001',
            'company': self.company.pk,
            'date': '2026-01-15',
            'items': [
                {'description': 'Widget', 'quantity': 2, 'unit_price': 50},
                {'description': 'Gadget', 'quantity': 1, 'unit_price': 100},
            ],
        }
        resp = _api(self.client, 'post', 'invoices/', data, self.api_key.key)
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body['invoice_number'], 'INV-001')
        self.assertEqual(len(body['items']), 2)
        self.assertEqual(body['subtotal'], '200.00')

    def test_get_invoice_detail(self):
        resp = _api(self.client, 'post', 'invoices/', {
            'invoice_number': 'INV-002', 'company': self.company.pk, 'date': '2026-01-15',
        }, self.api_key.key)
        inv_id = resp.json()['id']
        resp = _api(self.client, 'get', f'invoices/{inv_id}/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['invoice_number'], 'INV-002')

    def test_status_filter(self):
        _api(self.client, 'post', 'invoices/', {
            'invoice_number': 'INV-D', 'company': self.company.pk, 'date': '2026-01-15',
        }, self.api_key.key)
        resp = _api(self.client, 'get', 'invoices/?status=sent', api_key=self.api_key.key)
        self.assertEqual(resp.json()['results'], [])
        resp = _api(self.client, 'get', 'invoices/?status=draft', api_key=self.api_key.key)
        self.assertEqual(len(resp.json()['results']), 1)

    def test_post_missing_required_fields(self):
        resp = _api(self.client, 'post', 'invoices/', {'notes': 'hi'}, self.api_key.key)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Missing', resp.json()['error'])

    def test_invoice_not_found(self):
        resp = _api(self.client, 'get', 'invoices/99999/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 404)


class TestInvoiceStatus(TestCase):
    """PATCH status updates on invoices."""

    def setUp(self):
        from apps.db.models import Company
        self.user = User.objects.create_user('stattest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Key')
        self.company = Company.objects.create(name='Co', address='A', created_by=self.user)
        resp = _api(self.client, 'post', 'invoices/', {
            'invoice_number': 'INV-S', 'company': self.company.pk, 'date': '2026-01-15',
        }, self.api_key.key)
        self.inv_id = resp.json()['id']

    def test_patch_valid_status(self):
        resp = _api(self.client, 'patch', f'invoices/{self.inv_id}/status/',
                    {'status': 'sent'}, self.api_key.key)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'sent')

    def test_patch_invalid_status_returns_400(self):
        resp = _api(self.client, 'patch', f'invoices/{self.inv_id}/status/',
                    {'status': 'bogus'}, self.api_key.key)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Invalid status', resp.json()['error'])

    def test_patch_not_found_returns_404(self):
        resp = _api(self.client, 'patch', 'invoices/99999/status/',
                    {'status': 'paid'}, self.api_key.key)
        self.assertEqual(resp.status_code, 404)


class TestInvoicePDF(TestCase):
    """PDF download endpoint."""

    def setUp(self):
        from apps.db.models import Company
        self.user = User.objects.create_user('pdftest@test.com', password='pass')
        self.api_key = APIKey.objects.create(user=self.user, name='Key')
        self.company = Company.objects.create(name='Co', address='A', created_by=self.user)
        resp = _api(self.client, 'post', 'invoices/', {
            'invoice_number': 'INV-P', 'company': self.company.pk, 'date': '2026-01-15',
        }, self.api_key.key)
        self.inv_id = resp.json()['id']

    def test_pdf_no_template_returns_400(self):
        resp = _api(self.client, 'get', f'invoices/{self.inv_id}/pdf/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 400)

    def test_pdf_returns_pdf_content_type(self):
        from apps.db.models import InvoiceTemplate, Invoice
        tpl = InvoiceTemplate.objects.create(
            name='Simple', slug='simple',
            html_content='<h1>{{ invoice.invoice_number }}</h1>',
        )
        Invoice.objects.filter(pk=self.inv_id).update(template=tpl)
        with patch('common.invoice_render.render_invoice_pdf', return_value=b'%PDF-fake'):
            resp = _api(self.client, 'get', f'invoices/{self.inv_id}/pdf/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertIn('INV-P', resp['Content-Disposition'])

    def test_pdf_not_found_returns_404(self):
        resp = _api(self.client, 'get', 'invoices/99999/pdf/', api_key=self.api_key.key)
        self.assertEqual(resp.status_code, 404)
