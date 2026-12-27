"""Tests for the marketing module — public pages, SEO, robots.txt, and sitemap."""
import xml.etree.ElementTree as ET

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

User = get_user_model()


@override_settings(
    SITE_URL='http://testserver',
    SITE_NAME='TestSite',
    SITE_DESCRIPTION='Test description',
)
class TestLandingPage(TestCase):
    """Landing page renders for all visitors (auth users see dashboard nav)."""

    def test_anonymous_sees_landing(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'TestSite')

    def test_regular_user_sees_landing(self):
        user = User.objects.create_user('user@test.com', password='pass')
        self.client.force_login(user)
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Dashboard')

    def test_superuser_sees_landing(self):
        admin = User.objects.create_superuser('admin@test.com', password='pass')
        self.client.force_login(admin)
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Dashboard')


@override_settings(
    SITE_URL='http://testserver',
    SITE_NAME='TestSite',
    SITE_DESCRIPTION='Test description',
)
class TestPublicPages(TestCase):
    """All public pages return 200."""

    def test_how_to_page(self):
        resp = self.client.get('/how-to/')
        self.assertEqual(resp.status_code, 200)

    def test_docs_page(self):
        resp = self.client.get('/docs/')
        self.assertEqual(resp.status_code, 200)

    def test_docs_mcp_page(self):
        resp = self.client.get('/docs/mcp/')
        self.assertEqual(resp.status_code, 200)

    def test_faq_page(self):
        resp = self.client.get('/faq/')
        self.assertEqual(resp.status_code, 200)

    def test_privacy_page(self):
        resp = self.client.get('/privacy/')
        self.assertEqual(resp.status_code, 200)

    def test_terms_page(self):
        resp = self.client.get('/terms/')
        self.assertEqual(resp.status_code, 200)


@override_settings(
    SITE_URL='http://testserver',
    SITE_NAME='TestSite',
    SITE_DESCRIPTION='Test description',
)
class TestRobotsTxt(TestCase):
    """robots.txt returns valid format."""

    def test_returns_200_text_plain(self):
        resp = self.client.get('/robots.txt')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'text/plain')

    def test_contains_user_agent(self):
        resp = self.client.get('/robots.txt')
        content = resp.content.decode()
        self.assertIn('User-agent: *', content)

    def test_disallows_private_areas(self):
        resp = self.client.get('/robots.txt')
        content = resp.content.decode()
        self.assertIn('Disallow: /admin/', content)
        self.assertIn('Disallow: /user_admin/', content)
        self.assertIn('Disallow: /api/', content)
        self.assertIn('Disallow: /media/', content)
        self.assertIn('Disallow: /health/', content)

    def test_contains_sitemap_url(self):
        resp = self.client.get('/robots.txt')
        self.assertIn('Sitemap: http://testserver/sitemap.xml', resp.content.decode())


class TestAdsTxt(TestCase):
    """ads.txt is driven by the ADSENSE_PUBLISHER_ID setting."""

    @override_settings(ADSENSE_PUBLISHER_ID='ca-pub-1234567890123456')
    def test_serves_bare_pub_id_when_configured(self):
        resp = self.client.get('/ads.txt')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'text/plain')
        # ca- prefix is stripped — ads.txt uses the bare pub-... form.
        self.assertIn('google.com, pub-1234567890123456, DIRECT', resp.content.decode())

    @override_settings(ADSENSE_PUBLISHER_ID='')
    def test_returns_404_when_not_configured(self):
        resp = self.client.get('/ads.txt')
        self.assertEqual(resp.status_code, 404)


@override_settings(
    SITE_URL='http://testserver',
    SITE_NAME='TestSite',
    SITE_DESCRIPTION='Test description',
)
class TestSitemap(TestCase):
    """sitemap.xml is valid XML with expected URLs."""

    def test_returns_200_xml(self):
        resp = self.client.get('/sitemap.xml')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('xml', resp['Content-Type'])

    def test_is_valid_xml(self):
        resp = self.client.get('/sitemap.xml')
        ET.fromstring(resp.content)

    def test_contains_expected_urls(self):
        resp = self.client.get('/sitemap.xml')
        content = resp.content.decode()
        self.assertIn('/', content)
        self.assertIn('/how-to/', content)
        self.assertIn('/docs/', content)
        self.assertIn('/docs/mcp/', content)
        self.assertIn('/faq/', content)
        self.assertIn('/privacy/', content)
        self.assertIn('/terms/', content)

    def test_sitemap_has_lastmod(self):
        resp = self.client.get('/sitemap.xml')
        self.assertIn('<lastmod>', resp.content.decode())

    def test_sitemap_has_priority(self):
        resp = self.client.get('/sitemap.xml')
        self.assertIn('<priority>', resp.content.decode())


@override_settings(
    SITE_URL='http://testserver',
    SITE_NAME='TestSite',
    SITE_DESCRIPTION='Test description',
)
class TestSEOMeta(TestCase):
    """Landing page contains correct SEO metadata."""

    def test_title_contains_site_name(self):
        resp = self.client.get('/')
        self.assertContains(resp, '<title>TestSite')

    def test_og_description_present(self):
        resp = self.client.get('/')
        self.assertContains(resp, 'og:description')
        self.assertContains(resp, 'Test description')

    def test_faqpage_schema_present(self):
        resp = self.client.get('/')
        self.assertContains(resp, 'FAQPage')

    def test_organization_schema_present(self):
        resp = self.client.get('/')
        self.assertContains(resp, '"Organization"')

    def test_faq_page_contains_schema(self):
        resp = self.client.get('/faq/')
        self.assertContains(resp, 'FAQPage')

    def test_footer_contains_key_links(self):
        resp = self.client.get('/')
        content = resp.content.decode()
        self.assertIn('/faq/', content)
        self.assertIn('/docs/', content)
        self.assertIn('/how-to/', content)
