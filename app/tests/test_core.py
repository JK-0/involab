"""
Phase 1 tests — core bootstrap.

Groups:
  TestLoadModuleSettings  — loader.py unit tests (no Django needed)
  TestLoadModuleUrls      — url-discovery unit tests (no Django needed)
  TestDatabaseConfig      — DB engine matches DEBUG flag
  TestEmailConfig         — email is always Gmail SMTP
  TestStorageConfig       — storage defaults to filesystem without AWS creds
  TestCoreSettings        — sanity checks on core settings values
"""
import sys
import types
import unittest

from django.conf import settings
from django.test import TestCase


# ── Loader unit tests (pure Python, no Django) ────────────────────────────────

class TestLoadModuleSettings(unittest.TestCase):

    def _call(self, paths):
        from core.loader import load_module_settings
        return load_module_settings(paths)

    def test_empty_list_returns_empty_collections(self):
        result = self._call([])
        self.assertEqual(result['INSTALLED_APPS'], [])
        self.assertEqual(result['MIDDLEWARE'], [])
        self.assertEqual(result['AUTHENTICATION_BACKENDS'], [])

    def test_blank_and_whitespace_strings_are_skipped(self):
        result = self._call(['', '  ', '\t'])
        self.assertEqual(result['INSTALLED_APPS'], [])

    def test_nonexistent_module_is_silently_skipped(self):
        result = self._call(['apps._no_such_module_xyz'])
        self.assertEqual(result['INSTALLED_APPS'], [])

    def test_installed_apps_from_conf_are_merged(self):
        fake = types.ModuleType('_t_mod_a.conf')
        fake.INSTALLED_APPS = ['_t_mod_a']
        sys.modules['_t_mod_a.conf'] = fake
        try:
            result = self._call(['_t_mod_a'])
            self.assertIn('_t_mod_a', result['INSTALLED_APPS'])
        finally:
            del sys.modules['_t_mod_a.conf']

    def test_module_settings_dict_is_merged(self):
        fake = types.ModuleType('_t_mod_b.conf')
        fake.INSTALLED_APPS = []
        fake.MODULE_SETTINGS = {'MY_FLAG': True, 'MY_VALUE': 99}
        sys.modules['_t_mod_b.conf'] = fake
        try:
            result = self._call(['_t_mod_b'])
            self.assertTrue(result['MY_FLAG'])
            self.assertEqual(result['MY_VALUE'], 99)
        finally:
            del sys.modules['_t_mod_b.conf']

    def test_multiple_modules_installed_apps_are_concatenated(self):
        for name in ('_t_multi_a', '_t_multi_b'):
            fake = types.ModuleType(f'{name}.conf')
            fake.INSTALLED_APPS = [name]
            sys.modules[f'{name}.conf'] = fake
        try:
            result = self._call(['_t_multi_a', '_t_multi_b'])
            self.assertIn('_t_multi_a', result['INSTALLED_APPS'])
            self.assertIn('_t_multi_b', result['INSTALLED_APPS'])
        finally:
            for name in ('_t_multi_a', '_t_multi_b'):
                del sys.modules[f'{name}.conf']

    def test_authentication_backends_are_merged(self):
        fake = types.ModuleType('_t_auth.conf')
        fake.INSTALLED_APPS = []
        fake.AUTHENTICATION_BACKENDS = ['_t_auth.backends.MyBackend']
        sys.modules['_t_auth.conf'] = fake
        try:
            result = self._call(['_t_auth'])
            self.assertIn('_t_auth.backends.MyBackend', result['AUTHENTICATION_BACKENDS'])
        finally:
            del sys.modules['_t_auth.conf']

    def test_middleware_from_conf_is_merged(self):
        fake = types.ModuleType('_t_mw.conf')
        fake.INSTALLED_APPS = []
        fake.MIDDLEWARE = ['_t_mw.middleware.MyMiddleware']
        sys.modules['_t_mw.conf'] = fake
        try:
            result = self._call(['_t_mw'])
            self.assertIn('_t_mw.middleware.MyMiddleware', result['MIDDLEWARE'])
        finally:
            del sys.modules['_t_mw.conf']

    def test_later_module_settings_overwrite_earlier(self):
        for name, val in (('_t_o1', 'first'), ('_t_o2', 'second')):
            fake = types.ModuleType(f'{name}.conf')
            fake.INSTALLED_APPS = []
            fake.MODULE_SETTINGS = {'SHARED_KEY': val}
            sys.modules[f'{name}.conf'] = fake
        try:
            result = self._call(['_t_o1', '_t_o2'])
            self.assertEqual(result['SHARED_KEY'], 'second')
        finally:
            for name in ('_t_o1', '_t_o2'):
                del sys.modules[f'{name}.conf']


class TestLoadModuleUrls(unittest.TestCase):

    def _call(self, paths):
        from core.loader import load_module_urls
        return load_module_urls(paths)

    def test_empty_list_returns_empty_routes(self):
        self.assertEqual(self._call([]), [])

    def test_blank_strings_are_skipped(self):
        self.assertEqual(self._call(['', '  ']), [])

    def test_nonexistent_module_urls_are_skipped(self):
        self.assertEqual(self._call(['apps._ghost_module']), [])

    def test_module_with_urls_returns_route_tuple(self):
        fake = types.ModuleType('_t_urls_a.urls')
        fake.urlpatterns = []
        fake.URL_PREFIX = 'test/'
        sys.modules['_t_urls_a.urls'] = fake
        try:
            routes = self._call(['_t_urls_a'])
            self.assertEqual(len(routes), 1)
            prefix, urlconf = routes[0]
            self.assertEqual(prefix, 'test/')
            self.assertEqual(urlconf, '_t_urls_a.urls')
        finally:
            del sys.modules['_t_urls_a.urls']

    def test_missing_url_prefix_defaults_to_empty_string(self):
        fake = types.ModuleType('_t_urls_b.urls')
        fake.urlpatterns = []
        sys.modules['_t_urls_b.urls'] = fake
        try:
            routes = self._call(['_t_urls_b'])
            self.assertEqual(routes[0][0], '')
        finally:
            del sys.modules['_t_urls_b.urls']

    def test_multiple_modules_returns_multiple_routes(self):
        for name, prefix in (('_t_r1', 'a/'), ('_t_r2', 'b/')):
            fake = types.ModuleType(f'{name}.urls')
            fake.urlpatterns = []
            fake.URL_PREFIX = prefix
            sys.modules[f'{name}.urls'] = fake
        try:
            routes = self._call(['_t_r1', '_t_r2'])
            self.assertEqual(len(routes), 2)
            prefixes = [r[0] for r in routes]
            self.assertIn('a/', prefixes)
            self.assertIn('b/', prefixes)
        finally:
            for name in ('_t_r1', '_t_r2'):
                del sys.modules[f'{name}.urls']


# ── Django settings checks ────────────────────────────────────────────────────

class TestDatabaseConfig(TestCase):

    def test_databases_default_key_exists(self):
        self.assertIn('default', settings.DATABASES)

    def test_engine_key_is_present(self):
        self.assertIn('ENGINE', settings.DATABASES['default'])

    def test_debug_true_uses_sqlite(self):
        if settings.DEBUG:
            self.assertIn('sqlite3', settings.DATABASES['default']['ENGINE'])

    def test_debug_true_db_name_is_path_object_or_string(self):
        if settings.DEBUG:
            name = settings.DATABASES['default'].get('NAME', '')
            self.assertTrue(str(name).endswith('.sqlite3'))


class TestEmailConfig(TestCase):

    def test_debug_backend_is_console(self):
        """DEBUG=True uses console backend; DEBUG=False uses SMTP."""
        import core.settings as _s
        if _s._EMAIL_MODE == 'debug':
            self.assertEqual(_s.EMAIL_BACKEND, 'django.core.mail.backends.console.EmailBackend')
        else:
            self.assertEqual(_s.EMAIL_BACKEND, 'django.core.mail.backends.smtp.EmailBackend')

    def test_port_is_587(self):
        self.assertEqual(settings.EMAIL_PORT, 587)

    def test_tls_enabled(self):
        self.assertTrue(settings.EMAIL_USE_TLS)

    def test_ssl_disabled(self):
        self.assertFalse(settings.EMAIL_USE_SSL)

    def test_debug_mode_uses_gmail(self):
        # Use _EMAIL_MODE (load-time flag) — settings.DEBUG is always False
        # during tests because Django's test runner forces it.
        import core.settings as _s
        if _s._EMAIL_MODE == 'debug':
            self.assertEqual(settings.EMAIL_HOST, 'smtp.gmail.com')

    def test_production_mode_uses_resend(self):
        import core.settings as _s
        if _s._EMAIL_MODE == 'production':
            self.assertEqual(settings.EMAIL_HOST, 'smtp.resend.com')
            self.assertEqual(settings.EMAIL_HOST_USER, 'resend')


class TestStorageConfig(TestCase):

    def test_storages_key_exists(self):
        self.assertIn('default', settings.STORAGES)
        self.assertIn('staticfiles', settings.STORAGES)

    def test_staticfiles_storage_is_whitenoise(self):
        self.assertIn('whitenoise', settings.STORAGES['staticfiles']['BACKEND'])

    def test_default_storage_is_filesystem_without_aws(self):
        import os
        if not os.environ.get('AWS_ACCESS_KEY_ID'):
            self.assertIn('FileSystemStorage', settings.STORAGES['default']['BACKEND'])


class TestCoreSettings(TestCase):

    def test_secret_key_is_set(self):
        self.assertTrue(bool(settings.SECRET_KEY))

    def test_allowed_hosts_is_non_empty_list(self):
        self.assertIsInstance(settings.ALLOWED_HOSTS, list)
        self.assertGreater(len(settings.ALLOWED_HOSTS), 0)

    def test_time_zone_is_utc(self):
        self.assertEqual(settings.TIME_ZONE, 'UTC')

    def test_use_tz_is_true(self):
        self.assertTrue(settings.USE_TZ)

    def test_root_urlconf_points_to_core(self):
        self.assertEqual(settings.ROOT_URLCONF, 'core.urls')

    def test_required_django_apps_present(self):
        for app in (
            'django.contrib.auth',
            'django.contrib.contenttypes',
            'django.contrib.sessions',
            'django.contrib.messages',
            'django.contrib.staticfiles',
        ):
            with self.subTest(app=app):
                self.assertIn(app, settings.INSTALLED_APPS)

    def test_whitenoise_in_middleware(self):
        self.assertTrue(
            any('WhiteNoise' in m for m in settings.MIDDLEWARE)
        )

    def test_security_middleware_is_first(self):
        self.assertEqual(
            settings.MIDDLEWARE[0],
            'django.middleware.security.SecurityMiddleware',
        )

    def test_default_auto_field_is_bigautofield(self):
        self.assertEqual(
            settings.DEFAULT_AUTO_FIELD,
            'django.db.models.BigAutoField',
        )

    def test_enabled_modules_is_list(self):
        self.assertIsInstance(settings.ENABLED_MODULES, list)
