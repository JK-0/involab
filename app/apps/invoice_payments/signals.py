"""Signal handlers — best-effort payment receipt email.

The durable status change is done synchronously in the webhook handler
(see ``selectors.apply_payment_succeeded``). This signal only adds a
best-effort courtesy receipt; any failure here is logged, never raised.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.invoice_payments.models import InvoicePayment

logger = logging.getLogger(__name__)


@receiver(post_save, sender=InvoicePayment, dispatch_uid='invoice_payment_receipt')
def send_payment_receipt(sender, instance, created, **kwargs):
    """Email the payer a receipt once a payment reaches the succeeded state."""
    if created or instance.status != 'succeeded' or not instance.payer_email:
        return
    try:
        invoice = instance.invoice
        site_name = getattr(settings, 'SITE_NAME', 'InvoLab')
        send_mail(
            subject=f'Payment received — invoice {invoice.invoice_number}',
            message=(
                f'Thank you. Your payment of {instance.currency} {instance.amount} '
                f'for invoice {invoice.invoice_number} has been received.'
            ),
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
            recipient_list=[instance.payer_email],
            fail_silently=True,
        )
    except Exception as e:  # never let a receipt failure break the webhook
        logger.warning('Receipt email for payment %s failed: %s', instance.pk, e)
