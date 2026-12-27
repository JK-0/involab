"""Module configuration merged by core.loader at startup."""
import os

INSTALLED_APPS = [
    'django.contrib.sitemaps',
    'apps.marketing',
]

MODULE_SETTINGS = {
    'SITE_URL': os.environ.get('SITE_URL', 'https://involab.io'),
    'SITE_NAME': os.environ.get('SITE_NAME', 'InvoLab'),
    'SITE_DESCRIPTION': os.environ.get(
        'SITE_DESCRIPTION', 'Create & Export Professional PDF Invoices',
    ),
    'SUPPORT_EMAIL': os.environ.get('SUPPORT_EMAIL', 'support@involab.io'),
}
