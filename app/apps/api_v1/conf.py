"""Module configuration merged by core.loader at startup."""

INSTALLED_APPS = [
    'apps.api_v1',
    'django_ratelimit',
]

MODULE_SETTINGS = {
    'RATELIMIT_USE_CACHE': 'default',
    'SILENCED_SYSTEM_CHECKS': ['django_ratelimit.E003', 'django_ratelimit.W001'],
}
