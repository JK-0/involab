"""Email an invoice PDF to a recipient.

Used by the Invoice admin's "Send" action. Renders the invoice to PDF via
``common.invoice_render``, attaches it to an HTML email, sends it, and records
every attempt in an ``InvoiceEmailLog`` row.
"""
import logging
import re

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from apps.db.models import InvoiceEmailLog
from common.invoice_render import render_invoice_pdf

logger = logging.getLogger(__name__)


def _pdf_filename(invoice) -> str:
    """Build a filesystem-safe PDF filename from the invoice number."""
    safe = re.sub(r'[^A-Za-z0-9._-]+', '_', str(invoice.invoice_number)).strip('_')
    return f'invoice_{safe or invoice.pk}.pdf'


def send_invoice_email(invoice, recipient, message, sent_by, base_url):
    """Render *invoice* to PDF and email it to *recipient*.

    On success, stamps ``invoice.sent_at``, promotes a ``draft`` invoice to
    ``sent``, and writes a successful ``InvoiceEmailLog``. On failure, writes a
    failed log row and re-raises so the caller can surface an error.
    """
    try:
        pdf_bytes = render_invoice_pdf(invoice, base_url)
    except Exception as e:
        logger.error('Invoice %s PDF render failed: %s', invoice.pk, e)
        InvoiceEmailLog.objects.create(
            invoice=invoice, recipient=recipient, sent_by=sent_by, message=message,
            success=False, error=f'PDF render failed: {e}'[:255],
        )
        raise

    subject = f'Invoice {invoice.invoice_number} from {invoice.company.name}'
    html_body = render_to_string('user_admin/invoice_email.html', {
        'invoice': invoice,
        'company': invoice.company,
        'message': message,
    })

    email = EmailMultiAlternatives(
        subject=subject,
        body=strip_tags(html_body),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
        reply_to=[sent_by.email] if sent_by and sent_by.email else None,
    )
    email.attach_alternative(html_body, 'text/html')
    email.attach(_pdf_filename(invoice), pdf_bytes, 'application/pdf')

    try:
        email.send()
    except Exception as e:
        logger.error('Invoice %s email to %s failed: %s', invoice.pk, recipient, e)
        InvoiceEmailLog.objects.create(
            invoice=invoice, recipient=recipient, sent_by=sent_by, message=message,
            success=False, error=str(e)[:255],
        )
        raise

    invoice.sent_at = timezone.now()
    update_fields = ['sent_at']
    if invoice.status == 'draft':
        invoice.status = 'sent'
        update_fields.append('status')
    invoice.save(update_fields=update_fields)

    InvoiceEmailLog.objects.create(
        invoice=invoice, recipient=recipient, sent_by=sent_by, message=message,
        success=True,
    )
    logger.info('Invoice %s emailed to %s', invoice.pk, recipient)
