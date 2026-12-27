"""invoice_payments models — gateway configs, pay links, and payment records.

All three tables are new. This module FKs *into* ``db.Invoice`` but never
modifies it.
"""
from django.contrib.auth import get_user_model
from django.db import models


class PaymentGatewayConfig(models.Model):
    """A user's connected Stripe account. One row per (user, connected account).

    ``is_active=True`` means: when the user enables online payment on an
    invoice, this is the config we pick.
    """

    PROVIDER_CHOICES = [('stripe', 'Stripe'), ('paypal', 'PayPal')]
    MODE_CHOICES = [('oauth', 'OAuth'), ('direct', 'Direct keys')]

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE,
        related_name='payment_gateways',
        help_text='Owner of this gateway connection.',
    )
    provider = models.CharField(
        max_length=20, choices=PROVIDER_CHOICES, default='stripe',
    )
    mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    account_id = models.CharField(
        max_length=255, blank=True,
        help_text='Stripe connected-account id (acct_...), or a direct-mode placeholder.',
    )
    display_label = models.CharField(
        max_length=120, blank=True,
        help_text='Optional human label, e.g. "My UK Stripe".',
    )
    encrypted_credentials = models.BinaryField(
        help_text='Fernet-encrypted JSON blob of secret/webhook/publishable keys.',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('user', 'provider', 'account_id')]
        indexes = [models.Index(fields=['user', 'provider', 'is_active'])]
        verbose_name = 'Payment gateway'
        verbose_name_plural = 'Payment gateways'

    def __str__(self):
        return f'{self.user} — {self.get_provider_display()} ({self.mode})'


class InvoicePayLink(models.Model):
    """A signed, shareable token the public pay URL consumes.

    Decouples the external URL from the invoice PK and allows per-link
    revoke / expiry without touching ``Invoice``.
    """

    invoice = models.ForeignKey(
        'db.Invoice', on_delete=models.CASCADE, related_name='pay_links',
    )
    token = models.CharField(max_length=43, unique=True, db_index=True)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Invoice pay link'
        verbose_name_plural = 'Invoice pay links'

    def __str__(self):
        return f'PayLink for invoice {self.invoice_id}'

    def is_usable(self):
        """True if the link is active and not past its expiry."""
        from django.utils import timezone
        if not self.is_active:
            return False
        return self.expires_at is None or self.expires_at > timezone.now()


class InvoicePayment(models.Model):
    """A provider-side payment attempt and its final state.

    The webhook is the source of truth — status is only flipped to
    ``succeeded`` from a verified webhook event, never the browser redirect.
    """

    PROVIDER_CHOICES = [('stripe', 'Stripe'), ('paypal', 'PayPal')]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('succeeded', 'Succeeded'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    invoice = models.ForeignKey(
        'db.Invoice', on_delete=models.PROTECT, related_name='payments',
    )
    gateway = models.ForeignKey(
        PaymentGatewayConfig, on_delete=models.PROTECT, related_name='payments',
    )
    provider = models.CharField(
        max_length=20, choices=PROVIDER_CHOICES, default='stripe',
    )
    provider_payment_id = models.CharField(
        max_length=255, unique=True,
        help_text='Stripe Checkout Session id. Idempotency key.',
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=10)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True,
    )
    payer_email = models.EmailField(blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['invoice', 'status']),
            models.Index(fields=['provider', 'status']),
        ]
        verbose_name = 'Invoice payment'
        verbose_name_plural = 'Invoice payments'

    def __str__(self):
        return f'{self.provider} {self.provider_payment_id} ({self.status})'
