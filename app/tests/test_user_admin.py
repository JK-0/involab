"""
Phase 5 tests — user_admin module.

Groups:
  TestUserAdminRegistrations      — expected models registered on user_admin_site
  TestAuthenticatedAccess         — authenticated user can GET every changelist (200)
  TestAnonymousAccess             — anonymous users are redirected (302)
  TestQuerysetScoping             — users only see their own records
  TestCreditGate                  — invoice creation deducts credit, zero blocks creation
  TestInvoiceTemplatePermissions  — global templates are read-only, user templates editable
  TestOTPRequest                  — OTP request page and email sending
  TestOTPVerify                   — OTP verification and login
  TestAdminLoginRedirect          — admin login redirects to OTP flow
  TestDashboardOnboarding         — onboarding checklist and invoice statistics
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, Client as HttpClient, override_settings

_SIMPLE_STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

User = get_user_model()


def make_user(email='user@example.com', password='userpass'):
    """Create a regular (non-staff) user."""
    return User.objects.create_user(username=email, email=email, password=password)


# ── Admin registrations ──────────────────────────────────────────────────────


class TestUserAdminRegistrations(TestCase):
    """Verify the correct models are registered on the user_admin_site."""

    def _registered(self):
        """Return a set of model class names registered on user_admin_site."""
        from apps.user_admin.admin import user_admin_site
        return {m.__name__ for m in user_admin_site._registry}

    def test_invoice_template_registered(self):
        """InvoiceTemplate should be available in the user dashboard."""
        self.assertIn('InvoiceTemplate', self._registered())

    def test_client_registered(self):
        """Client should be available in the user dashboard."""
        self.assertIn('Client', self._registered())

    def test_company_registered(self):
        """Company should be available in the user dashboard."""
        self.assertIn('Company', self._registered())

    def test_invoice_registered(self):
        """Invoice should be available in the user dashboard."""
        self.assertIn('Invoice', self._registered())

    def test_user_balance_not_registered(self):
        """UserBalance should NOT be exposed in the user dashboard."""
        self.assertNotIn('UserBalance', self._registered())

    def test_otp_token_not_registered(self):
        """OTPToken should NOT be exposed in the user dashboard."""
        self.assertNotIn('OTPToken', self._registered())


# ── Authenticated access ─────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestAuthenticatedAccess(TestCase):
    """Non-staff authenticated users should be able to access all user_admin pages."""

    def setUp(self):
        """Create a regular user and log in."""
        self.user = make_user()
        self.http = HttpClient()
        self.http.force_login(self.user)

    def test_user_admin_index_200(self):
        """Dashboard index page should return 200."""
        self.assertEqual(self.http.get('/user_admin/').status_code, 200)

    def test_invoice_template_changelist_200(self):
        """InvoiceTemplate changelist should return 200."""
        self.assertEqual(self.http.get('/user_admin/db/invoicetemplate/').status_code, 200)

    def test_client_changelist_200(self):
        """Client changelist should return 200."""
        self.assertEqual(self.http.get('/user_admin/db/client/').status_code, 200)

    def test_company_changelist_200(self):
        """Company changelist should return 200."""
        self.assertEqual(self.http.get('/user_admin/db/company/').status_code, 200)

    def test_invoice_changelist_200(self):
        """Invoice changelist should return 200."""
        self.assertEqual(self.http.get('/user_admin/db/invoice/').status_code, 200)


# ── Anonymous access ─────────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestAnonymousAccess(TestCase):
    """Anonymous users should be redirected to the login page."""

    def test_index_redirects(self):
        """Dashboard index should redirect anonymous users."""
        self.assertEqual(HttpClient().get('/user_admin/').status_code, 302)

    def test_changelist_redirects(self):
        """Model changelist should redirect anonymous users."""
        self.assertEqual(HttpClient().get('/user_admin/db/invoice/').status_code, 302)


# ── Queryset scoping ─────────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestQuerysetScoping(TestCase):
    """Users should only see records they own."""

    def setUp(self):
        """Create two users, each with their own company."""
        from apps.db.models import Company
        self.user_a = make_user('a@example.com')
        self.user_b = make_user('b@example.com')
        Company.objects.create(name='A Corp', address='A St', created_by=self.user_a)
        Company.objects.create(name='B Corp', address='B St', created_by=self.user_b)

    def test_user_a_sees_only_own_company(self):
        """User A should see 'A Corp' but not 'B Corp' in the changelist."""
        http = HttpClient()
        http.force_login(self.user_a)
        response = http.get('/user_admin/db/company/')
        self.assertContains(response, 'A Corp')
        self.assertNotContains(response, 'B Corp')

    def test_user_b_sees_only_own_company(self):
        """User B should see 'B Corp' but not 'A Corp' in the changelist."""
        http = HttpClient()
        http.force_login(self.user_b)
        response = http.get('/user_admin/db/company/')
        self.assertContains(response, 'B Corp')
        self.assertNotContains(response, 'A Corp')


# ── Credit gate ──────────────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestCreditGate(TestCase):
    """Invoice creation must deduct one credit; zero credits must block creation."""

    def setUp(self):
        """Create a user with a company for invoice creation."""
        from apps.db.models import Company
        self.user = make_user('credit@example.com')
        self.company = Company.objects.create(
            name='CreditCo', address='St', created_by=self.user,
        )
        self.http = HttpClient()
        self.http.force_login(self.user)

    def _invoice_form_data(self, invoice_number='INV-001'):
        """Return minimal valid form data for creating an invoice."""
        return {
            'company': self.company.pk,
            'invoice_number': invoice_number,
            'date': '2026-04-26',
            'status': 'draft',
            'currency': 'USD',
            'tax_rate': '0',
            'discount_amount': '0',
            'items-TOTAL_FORMS': '0',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '0',
            'items-MAX_NUM_FORMS': '1000',
        }

    def test_invoice_creation_deducts_one_credit(self):
        """Creating an invoice should reduce the user's credit balance by one."""
        from apps.db.models import UserBalance
        before = UserBalance.objects.get(user=self.user).credits
        self.http.post('/user_admin/db/invoice/add/', self._invoice_form_data())
        after = UserBalance.objects.get(user=self.user).credits
        self.assertEqual(after, before - 1)

    def test_zero_credits_blocks_invoice_creation(self):
        """A user with zero credits should receive 403 when attempting to create an invoice."""
        from apps.db.models import UserBalance
        UserBalance.objects.filter(user=self.user).update(credits=0)
        response = self.http.post(
            '/user_admin/db/invoice/add/', self._invoice_form_data('INV-BLOCKED'),
        )
        self.assertEqual(response.status_code, 403)

    def test_zero_credits_does_not_create_invoice(self):
        """A blocked creation attempt should not leave an invoice in the database."""
        from apps.db.models import Invoice, UserBalance
        UserBalance.objects.filter(user=self.user).update(credits=0)
        self.http.post(
            '/user_admin/db/invoice/add/', self._invoice_form_data('INV-GHOST'),
        )
        self.assertFalse(Invoice.objects.filter(invoice_number='INV-GHOST').exists())


# ── Invoice template permissions ─────────────────────────────────────────────


class TestInvoiceTemplatePermissions(TestCase):
    """Global templates should be read-only; user-owned templates should be editable."""

    def setUp(self):
        """Create a global template and a user-owned template."""
        from apps.db.models import InvoiceTemplate
        self.user = make_user('tmpl@example.com')
        self.global_tmpl = InvoiceTemplate.objects.create(
            name='Global', slug='global', html_content='<p>g</p>', created_by=None,
        )
        self.user_tmpl = InvoiceTemplate.objects.create(
            name='Mine', slug='mine', html_content='<p>m</p>', created_by=self.user,
        )

    def _get_admin(self):
        """Return the InvoiceTemplateAdmin instance from user_admin_site."""
        from apps.user_admin.admin import user_admin_site
        from apps.db.models import InvoiceTemplate
        return user_admin_site._registry[InvoiceTemplate]

    def _make_request(self):
        """Return a minimal request-like object with the test user."""
        return type('Request', (), {'user': self.user})()

    def test_global_template_not_changeable(self):
        """Global templates (created_by=None) should not be editable."""
        ma = self._get_admin()
        self.assertFalse(ma.has_change_permission(self._make_request(), self.global_tmpl))

    def test_global_template_not_deletable(self):
        """Global templates (created_by=None) should not be deletable."""
        ma = self._get_admin()
        self.assertFalse(ma.has_delete_permission(self._make_request(), self.global_tmpl))

    def test_user_template_is_changeable(self):
        """User-owned templates should be editable."""
        ma = self._get_admin()
        self.assertTrue(ma.has_change_permission(self._make_request(), self.user_tmpl))

    def test_user_template_is_deletable(self):
        """User-owned templates should be deletable."""
        ma = self._get_admin()
        self.assertTrue(ma.has_delete_permission(self._make_request(), self.user_tmpl))


# ── OTP request ──────────────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestOTPRequest(TestCase):
    """OTP request page should render a form and generate tokens on valid POST."""

    def test_get_returns_200(self):
        """GET to the OTP request page should render the email form."""
        self.assertEqual(HttpClient().get('/otp_login/').status_code, 200)

    def test_post_creates_otp_token(self):
        """POST with a valid email should create an OTPToken and redirect to verify."""
        from apps.db.models import OTPToken
        response = HttpClient().post('/otp_login/', {'email': 'new@example.com'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/otp_login/verify/', response['Location'])
        self.assertEqual(OTPToken.objects.filter(user__email='new@example.com').count(), 1)

    def test_post_auto_creates_user(self):
        """POST with an unknown email should auto-create the user account."""
        HttpClient().post('/otp_login/', {'email': 'fresh@example.com'})
        self.assertTrue(User.objects.filter(email='fresh@example.com').exists())

    def test_auto_created_user_is_not_staff(self):
        """Auto-created users should not have staff privileges."""
        HttpClient().post('/otp_login/', {'email': 'nostaff@example.com'})
        self.assertFalse(User.objects.get(email='nostaff@example.com').is_staff)

    def test_auto_created_user_has_unusable_password(self):
        """Auto-created users should not have a usable password."""
        HttpClient().post('/otp_login/', {'email': 'nopwd@example.com'})
        self.assertFalse(User.objects.get(email='nopwd@example.com').has_usable_password())

    def test_post_empty_email_shows_error(self):
        """POST with an empty email should re-render the form (200), not redirect."""
        response = HttpClient().post('/otp_login/', {'email': ''})
        self.assertEqual(response.status_code, 200)

    def test_existing_user_gets_otp(self):
        """POST with an existing user's email should create a token without error."""
        from apps.db.models import OTPToken
        make_user('existing@example.com')
        HttpClient().post('/otp_login/', {'email': 'existing@example.com'})
        self.assertEqual(OTPToken.objects.filter(user__email='existing@example.com').count(), 1)


# ── OTP verify ───────────────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestOTPVerify(TestCase):
    """OTP verification should validate tokens and log users in."""

    def test_no_session_redirects_to_request(self):
        """Visiting verify without a session should redirect back to the request page."""
        response = HttpClient().get('/otp_login/verify/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('otp_login', response['Location'])

    def test_valid_token_logs_in_and_redirects(self):
        """Submitting a valid OTP should log the user in and redirect to user_admin."""
        from apps.db.models import OTPToken
        user = make_user('otp@example.com')
        otp = OTPToken.objects.create(user=user)
        http = HttpClient()
        session = http.session
        session['otp_user_id'] = user.pk
        session.save()
        response = http.post('/otp_login/verify/', {'token': otp.token})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/user_admin/', response['Location'])

    def test_valid_token_marks_otp_used(self):
        """After successful verification the OTPToken should be marked as used."""
        from apps.db.models import OTPToken
        user = make_user('used@example.com')
        otp = OTPToken.objects.create(user=user)
        http = HttpClient()
        session = http.session
        session['otp_user_id'] = user.pk
        session.save()
        http.post('/otp_login/verify/', {'token': otp.token})
        otp.refresh_from_db()
        self.assertTrue(otp.is_used)

    def test_invalid_token_shows_error(self):
        """Submitting a wrong code should re-render the form (200), not redirect."""
        user = make_user('bad@example.com')
        http = HttpClient()
        session = http.session
        session['otp_user_id'] = user.pk
        session.save()
        response = http.post('/otp_login/verify/', {'token': '000000'})
        self.assertEqual(response.status_code, 200)

    def test_expired_token_rejected(self):
        """An expired OTP should not log the user in."""
        from apps.db.models import OTPToken
        from django.utils import timezone
        user = make_user('expired@example.com')
        otp = OTPToken.objects.create(user=user)
        OTPToken.objects.filter(pk=otp.pk).update(
            expires_at=timezone.now() - timezone.timedelta(minutes=1),
        )
        http = HttpClient()
        session = http.session
        session['otp_user_id'] = user.pk
        session.save()
        response = http.post('/otp_login/verify/', {'token': otp.token})
        self.assertEqual(response.status_code, 200)

    def _superuser_otp_login(self):
        """Log a fresh superuser in through the OTP flow and return the response."""
        from apps.db.models import OTPToken
        su = User.objects.create_superuser(
            username='su@example.com', email='su@example.com', password='supass',
        )
        otp = OTPToken.objects.create(user=su)
        http = HttpClient()
        session = http.session
        session['otp_user_id'] = su.pk
        session.save()
        return http.post('/otp_login/verify/', {'token': otp.token})

    @override_settings(SUPERUSER_HOME_URL='/user_admin/')
    def test_superuser_redirects_to_dashboard_by_default(self):
        """With the default setting, superusers land on the user dashboard."""
        response = self._superuser_otp_login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/user_admin/')

    @override_settings(SUPERUSER_HOME_URL='/somewhere/')
    def test_superuser_redirect_is_configurable(self):
        """SUPERUSER_HOME_URL controls where superusers land after OTP login."""
        response = self._superuser_otp_login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/somewhere/')


# ── Admin login redirect ─────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestAdminLoginRedirect(TestCase):
    """The user_admin login page should redirect to the OTP flow."""

    def test_login_page_redirects_to_otp(self):
        """GET /user_admin/login/ should redirect to /otp_login/."""
        response = HttpClient().get('/user_admin/login/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('otp_login', response['Location'])


# ── Dashboard onboarding and statistics ─────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestDashboardOnboarding(TestCase):
    """Dashboard should show onboarding checklist until setup is complete, and invoice stats."""

    def setUp(self):
        self.user = make_user('dash@example.com')
        self.http = HttpClient()
        self.http.force_login(self.user)

    def test_new_user_sees_onboarding(self):
        """A fresh user with no data should see the onboarding checklist."""
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'Get started')
        self.assertContains(response, 'Add your company profile')

    def test_onboarding_hidden_when_complete(self):
        """After creating company + client + invoice the checklist should disappear."""
        from apps.db.models import Company, Client, Invoice
        co = Company.objects.create(name='Co', address='St', created_by=self.user)
        cl = Client.objects.create(name='Cl', created_by=self.user)
        Invoice.objects.create(
            company=co, client=cl, invoice_number='INV-1',
            date='2026-01-01', created_by=self.user,
        )
        response = self.http.get('/user_admin/')
        self.assertNotContains(response, 'Get started')

    def test_step_2_pending_without_company(self):
        """Step 2 (add client) should be pending when no company exists yet."""
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'step-text pending')

    def test_step_2_active_after_company(self):
        """Step 2 should become active once a company is created."""
        from apps.db.models import Company
        Company.objects.create(name='Co', address='St', created_by=self.user)
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'Add client')

    def test_stats_show_correct_counts(self):
        """Invoice stats should reflect actual invoice statuses."""
        from apps.db.models import Company, Invoice
        co = Company.objects.create(name='Co', address='St', created_by=self.user)
        Invoice.objects.create(company=co, invoice_number='I1', date='2026-01-01', status='paid', created_by=self.user)
        Invoice.objects.create(company=co, invoice_number='I2', date='2026-01-01', status='sent', created_by=self.user)
        Invoice.objects.create(company=co, invoice_number='I3', date='2026-01-01', status='overdue', created_by=self.user)
        Invoice.objects.create(company=co, invoice_number='I4', date='2026-01-01', status='draft', created_by=self.user)
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'Total Invoices')
        content = response.content.decode()
        self.assertIn('>4<', content)
        self.assertIn('>1<', content)
        self.assertIn('>2<', content)

    def test_credits_displayed_on_dashboard(self):
        """The user's credit balance should appear on the dashboard."""
        from apps.db.models import UserBalance
        balance = UserBalance.objects.get(user=self.user)
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'Credits Left')
        self.assertContains(response, str(balance.credits))

    def test_zero_credits_shows_warning(self):
        """Zero credits should show the 'Out of credits' banner."""
        from apps.db.models import UserBalance
        UserBalance.objects.filter(user=self.user).update(credits=0)
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'Out of credits')

    def test_low_credits_shows_warning(self):
        """Credits at 3 or below should show the 'Running low' banner."""
        from apps.db.models import UserBalance
        UserBalance.objects.filter(user=self.user).update(credits=2)
        response = self.http.get('/user_admin/')
        self.assertContains(response, 'Running low')


# ── Invoice duplication ───────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestInvoiceDuplicate(TestCase):
    """Duplicating an invoice clones items into a draft copy and charges one credit."""

    def setUp(self):
        """Create a user with a company and a sent invoice carrying one line item."""
        from apps.db.models import Company, Invoice, InvoiceItem
        self.user = make_user('dup@example.com')
        self.company = Company.objects.create(
            name='DupCo', address='St', created_by=self.user,
        )
        self.invoice = Invoice.objects.create(
            company=self.company, invoice_number='INV-DUP', date='2026-01-01',
            currency='USD', status='sent', created_by=self.user,
        )
        InvoiceItem.objects.create(
            invoice=self.invoice, description='Work', quantity=2, unit_price=50,
        )
        self.invoice.refresh_from_db()
        self.http = HttpClient()
        self.http.force_login(self.user)

    def _url(self, pk=None):
        return f'/user_admin/db/invoice/{pk or self.invoice.pk}/duplicate/'

    def test_get_renders_confirmation(self):
        """GET shows the confirmation page without creating a copy."""
        from apps.db.models import Invoice
        response = self.http.get(self._url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.filter(created_by=self.user).count(), 1)

    def test_post_creates_draft_copy_with_items(self):
        """POST clones the invoice as a draft with a fresh number and copied items."""
        from apps.db.models import Invoice
        self.http.post(self._url())
        copy = Invoice.objects.filter(created_by=self.user).exclude(pk=self.invoice.pk).get()
        self.assertEqual(copy.invoice_number, 'INV-DUP-COPY')
        self.assertEqual(copy.status, 'draft')
        self.assertIsNone(copy.sent_at)
        self.assertEqual(copy.items.count(), 1)
        self.assertEqual(copy.total_amount, self.invoice.total_amount)

    def test_post_deducts_one_credit(self):
        """Duplicating reduces the credit balance by one."""
        from apps.db.models import UserBalance
        before = UserBalance.objects.get(user=self.user).credits
        self.http.post(self._url())
        after = UserBalance.objects.get(user=self.user).credits
        self.assertEqual(after, before - 1)

    def test_zero_credits_does_not_create_copy(self):
        """With no credits, no copy is created and the balance stays at zero."""
        from apps.db.models import Invoice, UserBalance
        UserBalance.objects.filter(user=self.user).update(credits=0)
        self.http.post(self._url())
        self.assertEqual(Invoice.objects.filter(created_by=self.user).count(), 1)
        self.assertEqual(UserBalance.objects.get(user=self.user).credits, 0)

    def test_cannot_duplicate_another_users_invoice(self):
        """A user cannot duplicate an invoice they do not own (404)."""
        from apps.db.models import Company, Invoice
        other = make_user('other-dup@example.com')
        other_company = Company.objects.create(
            name='OtherCo', address='St', created_by=other,
        )
        other_invoice = Invoice.objects.create(
            company=other_company, invoice_number='INV-OTHER', date='2026-01-01',
            created_by=other,
        )
        response = self.http.post(self._url(other_invoice.pk))
        self.assertEqual(response.status_code, 404)


# ── Invoice list columns ──────────────────────────────────────────────────────


@override_settings(STORAGES=_SIMPLE_STORAGES)
class TestInvoiceListColumns(TestCase):
    """The invoice changelist shows the ship-to recipient and first line item."""

    def setUp(self):
        from apps.db.models import Company, Invoice, InvoiceItem
        self.user = make_user('cols@example.com')
        self.company = Company.objects.create(
            name='ColCo', address='St', created_by=self.user,
        )
        self.invoice = Invoice.objects.create(
            company=self.company, invoice_number='INV-COL', date='2026-01-01',
            currency='USD', ship_to_name='Jane Doe', ship_to_country='India',
            created_by=self.user,
        )
        InvoiceItem.objects.create(
            invoice=self.invoice, description='Consulting', quantity=3, unit_price=20,
        )
        self.http = HttpClient()
        self.http.force_login(self.user)

    def test_changelist_shows_ship_to(self):
        response = self.http.get('/user_admin/db/invoice/')
        self.assertContains(response, 'Jane Doe')
        self.assertContains(response, 'India')

    def test_changelist_shows_first_item(self):
        response = self.http.get('/user_admin/db/invoice/')
        self.assertContains(response, 'Consulting')
