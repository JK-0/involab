"""Billing module — payment gateways for purchasing invoice credits."""
from django.apps import AppConfig


class BillingConfig(AppConfig):
    """Configuration for the billing module."""

    name = 'apps.billing'
    label = 'billing'
    default_auto_field = 'django.db.models.BigAutoField'
