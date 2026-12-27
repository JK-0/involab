import os
from pathlib import Path

from dotenv import load_dotenv

APP_VERSION = '2.1.0'

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

DEBUG = os.environ.get('DEBUG', 'true').lower() == 'true'

# ── Secret key ────────────────────────────────────────────────────────────────
_secret_key = os.environ.get('SECRET_KEY')
if not _secret_key:
    if DEBUG:
        _secret_key = 'django-insecure-dev-only-do-not-use-in-production'
    else:
        raise RuntimeError('SECRET_KEY environment variable is required when DEBUG=False.')
SECRET_KEY = _secret_key

# ── Site metadata ────────────────────────────────────────────────────────────
SITE_URL = os.environ.get('SITE_URL', 'https://involab.io')
SITE_NAME = os.environ.get('SITE_NAME', 'InvoLab')
SITE_DESCRIPTION = os.environ.get(
    'SITE_DESCRIPTION',
    'Create and manage professional invoices for your clients. '
    'Multiple company profiles, client directory, PDF export, and status tracking.',
)

# ── Analytics ─────────────────────────────────────────────────────────────────
GA_MEASUREMENT_ID = os.environ.get('GA_MEASUREMENT_ID', '')
# AdSense client id in ca-pub-... form. Drives the adsense meta tag and ads.txt;
# blank disables both.
ADSENSE_PUBLISHER_ID = os.environ.get('ADSENSE_PUBLISHER_ID', '')

# ── Hosts / HTTPS ─────────────────────────────────────────────────────────────
ALLOWED_HOSTS = os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
CSRF_TRUSTED_ORIGINS = [
    f'https://{h}' for h in ALLOWED_HOSTS
    if h not in ('localhost', '127.0.0.1', '*')
]
if not DEBUG:
    # HTTPS hardening. Default ON; override to False only for local HTTP runs
    # (e.g. docker-compose). Production deploy does not set these, so it stays
    # fully hardened.
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', 'true').lower() == 'true'
    CSRF_COOKIE_SECURE = os.environ.get('CSRF_COOKIE_SECURE', 'true').lower() == 'true'
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'true').lower() == 'true'
    SECURE_REDIRECT_EXEMPT = [r'^health/$']
    SECURE_HSTS_SECONDS = 31536000 if SECURE_SSL_REDIRECT else 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# ── Error reporting — Sentry ──────────────────────────────────────────────────
# Centralizes runtime errors across projects in one dashboard. Off unless
# SENTRY_DSN is set, so dev makes no outbound calls. DjangoIntegration
# auto-enables via sentry-sdk[django]. PII and local-variable capture are
# disabled so customer business data / SQL never leave.
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')
if SENTRY_DSN:
    import sentry_sdk
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=os.environ.get('SENTRY_ENVIRONMENT', 'development' if DEBUG else 'production'),
        release=os.environ.get('SENTRY_RELEASE') or APP_VERSION,
        traces_sample_rate=0.0,         # errors only — no perf overhead/quota
        send_default_pii=False,         # don't ship user/IP data
        include_local_variables=False,  # don't ship business data / SQL in stack frames
    )

# ── Database ──────────────────────────────────────────────────────────────────
# DEBUG=True  → SQLite (no env var needed, great for local dev and testing)
# DEBUG=False → PostgreSQL via DATABASE_URL (required in production)
if DEBUG:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    _db_url = os.environ.get('DATABASE_URL')
    if not _db_url:
        raise RuntimeError('DATABASE_URL environment variable is required when DEBUG=False.')
    import dj_database_url
    DATABASES = {'default': dj_database_url.parse(_db_url, conn_max_age=600)}

# ── Email ─────────────────────────────────────────────────────────────────────
# DEBUG=True  → Gmail SMTP  (fast local setup, no extra account needed)
# DEBUG=False → Resend SMTP (production deliverability)
EMAIL_USE_TLS = True
EMAIL_USE_SSL = False
EMAIL_TIMEOUT = 10

# _EMAIL_MODE captures the load-time value so tests can check it even after
# Django's test runner forces settings.DEBUG = False.
_EMAIL_MODE = 'debug' if DEBUG else 'production'

if DEBUG:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
    EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
    DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@example.com')
else:
    EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.resend.com')
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', 'resend')
    EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@involab.io')

# ── Enabled modules ───────────────────────────────────────────────────────────
# Add or remove dotted paths here to plug modules in or out.
# Same idea as INSTALLED_APPS — edit this file, no env var needed.
#
# EXTRA_MODULES (comma-separated dotted paths) plugs in add-on modules for custom
# builds. They load right after apps.db, so their URLs take precedence over the
# catch-all marketing routes.
_EXTRA_MODULES = [m.strip() for m in os.environ.get('EXTRA_MODULES', '').split(',') if m.strip()]

ENABLED_MODULES = [
    'apps.db',
    *_EXTRA_MODULES,
    'apps.user_admin',
    'apps.marketing',
    'apps.api_v1',
    'apps.billing',
    'apps.invoice_payments',
    'apps.assistant',
]

# Where superusers land after OTP login (everyone else goes to /user_admin/).
SUPERUSER_HOME_URL = os.environ.get('SUPERUSER_HOME_URL', '/user_admin/')

from core.loader import load_module_settings  # noqa: E402
_module_conf = load_module_settings(ENABLED_MODULES)

# ── Installed apps ────────────────────────────────────────────────────────────
_BASE_INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'whitenoise.runserver_nostatic',
    'django.contrib.staticfiles',
    'storages',
]

INSTALLED_APPS = _BASE_INSTALLED_APPS + _module_conf['INSTALLED_APPS']

# ── Authentication backends ───────────────────────────────────────────────────
AUTHENTICATION_BACKENDS = (
    _module_conf['AUTHENTICATION_BACKENDS']
    or ['django.contrib.auth.backends.ModelBackend']
)

# ── Middleware ────────────────────────────────────────────────────────────────
_BASE_MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

MIDDLEWARE = _BASE_MIDDLEWARE + _module_conf['MIDDLEWARE']

# ── Merge any extra settings declared by modules ──────────────────────────────
for _k, _v in _module_conf.items():
    if _k not in ('INSTALLED_APPS', 'MIDDLEWARE', 'AUTHENTICATION_BACKENDS'):
        globals()[_k] = _v

# ── URLs / WSGI / Templates ───────────────────────────────────────────────────
ROOT_URLCONF = 'core.urls'
WSGI_APPLICATION = 'core.wsgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.app_version',
            ],
        },
    },
]

# ── Static files ──────────────────────────────────────────────────────────────
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
_static_dir = BASE_DIR / 'static'
STATICFILES_DIRS = [_static_dir] if _static_dir.exists() else []

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

# ── Media / S3-compatible storage (same for debug and production) ─────────────
if os.environ.get('AWS_ACCESS_KEY_ID'):
    STORAGES['default'] = {'BACKEND': 'storages.backends.s3boto3.S3Boto3Storage'}
    AWS_ACCESS_KEY_ID = os.environ['AWS_ACCESS_KEY_ID']
    AWS_SECRET_ACCESS_KEY = os.environ['AWS_SECRET_ACCESS_KEY']
    AWS_STORAGE_BUCKET_NAME = os.environ['AWS_STORAGE_BUCKET_NAME']
    AWS_S3_ENDPOINT_URL = os.environ.get('AWS_S3_ENDPOINT_URL')
    AWS_S3_REGION_NAME = os.environ.get('AWS_S3_REGION_NAME', 'us-east-1')
    AWS_DEFAULT_ACL = None
    AWS_S3_FILE_OVERWRITE = False
    AWS_QUERYSTRING_AUTH = (
        os.environ.get('AWS_QUERYSTRING_AUTH', 'true').lower() in {'1', 'true', 'yes', 'on'}
    )
    _custom_domain = os.environ.get('AWS_S3_CUSTOM_DOMAIN')
    if _custom_domain and not AWS_QUERYSTRING_AUTH:
        AWS_S3_CUSTOM_DOMAIN = _custom_domain
        MEDIA_URL = f'https://{_custom_domain}/'
    else:
        _endpoint = (AWS_S3_ENDPOINT_URL or '').rstrip('/')
        MEDIA_URL = f'{_endpoint}/{AWS_STORAGE_BUCKET_NAME}/'
else:
    MEDIA_URL = '/media/'
    MEDIA_ROOT = BASE_DIR / 'media'

# ── Internationalisation ──────────────────────────────────────────────────────
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ── Password validation ───────────────────────────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
