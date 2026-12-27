"""invoice_payments module — Stripe-backed invoice payment collection."""
from django.apps import AppConfig


class InvoicePaymentsConfig(AppConfig):
    """Configuration for the invoice_payments module."""

    name = 'apps.invoice_payments'
    label = 'invoice_payments'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        """Wire up signal handlers once the app registry is populated."""
        from . import signals  # noqa: F401
