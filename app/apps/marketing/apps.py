"""AppConfig for the marketing module."""
from django.apps import AppConfig


class MarketingConfig(AppConfig):
    """Public-facing marketing pages and SEO routes."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.marketing'
    label = 'marketing'
