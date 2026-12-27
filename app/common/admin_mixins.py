"""
Admin mixins and utilities for Django admin sites (used by user_admin).

Exports:
  A4_SCREEN_CSS           — inline <style> for A4 screen preview
  mock_invoice_context()  — realistic SimpleNamespace fixture for template preview
  InvoiceItemInlineMixin  — shared TabularInline config for InvoiceItem rows
  TemplatePreviewMixin    — adds /preview/ URL + popup button to InvoiceTemplate admins
  InvoiceAdminMixin       — adds /preview/ and /pdf/ URLs + display helpers to Invoice admins
"""
import datetime
from decimal import Decimal
from functools import update_wrapper
from types import SimpleNamespace

from django.contrib.admin import display
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from django.template import Context, Template

A4_SCREEN_CSS = (
    '<style>'
    '@media screen{'
    'html{background:#6b7280!important;min-height:100vh;}'
    'body{max-width:210mm!important;margin:20px auto!important;'
    'box-shadow:0 4px 24px rgba(0,0,0,.35)!important;background:#fff!important;}'
    '}'
    '</style>'
)


def mock_invoice_context() -> dict:
    """Return a realistic SimpleNamespace context for rendering a template without a real DB record."""
    items = [
        SimpleNamespace(description='Service / Product Description', unit='hours', quantity=Decimal('10'), unit_price=Decimal('150.00'), amount=Decimal('1500.00')),
        SimpleNamespace(description='Additional Line Item',           unit='pcs',   quantity=Decimal('5'),  unit_price=Decimal('200.00'), amount=Decimal('1000.00')),
        SimpleNamespace(description='Consulting & Support',           unit='days',  quantity=Decimal('2'),  unit_price=Decimal('500.00'), amount=Decimal('1000.00')),
    ]
    client = SimpleNamespace(
        name='Client Name',
        company_name='Client Company Ltd',
        address='123 Client Street\nCity, State 000001',
        country='Country',
        email='client@example.com',
        phone='+1 234 567 8900',
        gst_number='GSTIN0123456789',
    )
    invoice = SimpleNamespace(
        invoice_number='INV-2026-001',
        date=datetime.date(2026, 4, 22),
        due_date=datetime.date(2026, 5, 22),
        currency='USD',
        status='sent',
        get_status_display=lambda: 'Sent',
        client=client,
        ship_to_name='Warehouse / Ship-To Name',
        ship_to_address='456 Warehouse Road\nCity, State 000002',
        ship_to_country='Country',
        subtotal=Decimal('3500.00'),
        tax_rate=Decimal('18.00'),
        tax_amount=Decimal('630.00'),
        discount_amount=Decimal('100.00'),
        total_amount=Decimal('4030.00'),
        notes='Payment due within 30 days. Thank you for your business.',
        items=SimpleNamespace(all=lambda: items),
    )
    company = SimpleNamespace(
        logo=None,
        name='Your Company Name',
        address='Your Company Address\nCity, State, ZIP',
        country='Country',
        mobile='+1 234 567 8900',
        email='billing@yourcompany.com',
        website='www.yourcompany.com',
        tax_label='VAT',
        tax_number='VAT123456789',
        tax_label_2='REG',
        tax_number_2='REG987654321',
        bank_account_holder='YOUR COMPANY NAME',
        bank_account_number='1234 5678 9012',
        bank_account_type='Business Current',
        bank_name='Your Bank Name',
        bank_routing_label='SWIFT/BIC',
        bank_routing_code='YOURBIC1XXX',
    )
    return {'invoice': invoice, 'company': company, 'brand': company}


class InvoiceItemInlineMixin:
    """Shared TabularInline configuration for InvoiceItem rows."""
    extra = 1
    fields = ('description', 'unit', 'quantity', 'unit_price', 'amount')
    readonly_fields = ('amount',)


class TemplatePreviewMixin:
    """
    Adds a /preview/ URL and a popup Preview button to any InvoiceTemplate ModelAdmin.
    Uses mock_invoice_context() so no real invoice is needed.
    """

    def get_urls(self):
        """Prepend the /<pk>/preview/ URL to the standard ModelAdmin URL list."""
        def wrap(view):
            def wrapper(*args, **kwargs):
                return self.admin_site.admin_view(view)(*args, **kwargs)
            wrapper.model_admin = self
            return update_wrapper(wrapper, view)

        info = self.model._meta.app_label, self.model._meta.model_name
        return [
            path(
                '<int:pk>/preview/',
                wrap(self.template_preview_view),
                name='%s_%s_preview' % info,
            ),
        ] + super().get_urls()

    def template_preview_view(self, request, pk):
        """Render the template HTML with mock data and return it as an HTTP response."""
        from apps.db.models import InvoiceTemplate
        tmpl = get_object_or_404(InvoiceTemplate, pk=pk)
        rendered = Template(tmpl.html_content).render(Context(mock_invoice_context()))
        rendered = rendered.replace('</head>', A4_SCREEN_CSS + '</head>', 1)
        return HttpResponse(rendered)

    @display(description='Actions')
    def action_buttons(self, obj):
        """Return an HTML Preview button that opens the template in a popup window."""
        info = self.model._meta.app_label, self.model._meta.model_name
        url = reverse(f'{self.admin_site.name}:%s_%s_preview' % info, args=[obj.pk])
        return format_html(
            '<a href="{}" onclick="window.open(this.href,\'tmpl_preview\','
            '\'width=900,height=1100,scrollbars=yes\');return false;" class="button">Preview</a>',
            url,
        )


class InvoiceAdminMixin:
    """
    Adds /preview/ and /pdf/ URLs, display helpers, and action buttons
    to any Invoice ModelAdmin.
    """

    @display(description='Tax')
    def tax_display(self, obj):
        """Return formatted tax rate string, or an em-dash if the invoice is tax-exempt."""
        if not obj.tax_rate:
            return '—'
        return f'{obj.tax_rate:g}%'

    @display(description='Items')
    def items_count(self, obj):
        """Return the number of line items on the invoice."""
        return obj.items.count()

    @display(description='Ship to')
    def ship_to(self, obj):
        """Return the shipping recipient and country on one line, or an em-dash if no shipping info."""
        parts = [p for p in (obj.ship_to_name, obj.ship_to_country) if p]
        if not parts:
            return '—'
        return format_html('<span style="white-space:nowrap">{}</span>', ', '.join(parts))

    @display(description='First item')
    def first_item(self, obj):
        """Return the first line item's description and amount on one line, or an em-dash if none."""
        items = list(obj.items.all())
        if not items:
            return '—'
        item = items[0]
        description = item.description if len(item.description) <= 40 else item.description[:40] + '…'
        text = f'{description} ({item.quantity:g} × {item.unit_price:g} = {item.amount:g})'
        return format_html('<span style="white-space:nowrap">{}</span>', text)

    def _get_invoice(self, request, pk):
        """
        Fetch the Invoice with related objects pre-loaded.

        Override in subclasses to add extra filters, e.g. ``created_by=request.user``
        for the user_admin module where each user can only see their own invoices.
        """
        from apps.db.models import Invoice
        return get_object_or_404(
            Invoice.objects.select_related('template', 'company', 'client'),
            pk=pk,
        )

    def get_urls(self):
        """Prepend /<pk>/preview/ and /<pk>/pdf/ URLs to the standard ModelAdmin URL list."""
        def wrap(view):
            def wrapper(*args, **kwargs):
                return self.admin_site.admin_view(view)(*args, **kwargs)
            wrapper.model_admin = self
            return update_wrapper(wrapper, view)

        info = self.model._meta.app_label, self.model._meta.model_name
        return [
            path('<int:pk>/preview/',   wrap(self.preview_view),   name='%s_%s_preview'   % info),
            path('<int:pk>/pdf/',       wrap(self.pdf_view),       name='%s_%s_pdf'       % info),
            path('<int:pk>/send/',      wrap(self.send_view),      name='%s_%s_send'      % info),
            path('<int:pk>/duplicate/', wrap(self.duplicate_view), name='%s_%s_duplicate' % info),
        ] + super().get_urls()

    def preview_view(self, request, pk):
        """Render the invoice HTML and return it as an HTTP response for browser preview."""
        from common.invoice_render import render_invoice_html
        invoice = self._get_invoice(request, pk)
        if invoice.template is None:
            return HttpResponse(
                '<p style="font-family:sans-serif;padding:2rem;">'
                'No template assigned. Edit the invoice and select a template.</p>'
            )
        rendered = render_invoice_html(invoice)
        rendered = rendered.replace('</head>', A4_SCREEN_CSS + '</head>', 1)
        return HttpResponse(rendered)

    def pdf_view(self, request, pk):
        """Generate a PDF from the invoice HTML and return it as an attachment download."""
        from common.invoice_render import render_invoice_pdf
        invoice = self._get_invoice(request, pk)
        if invoice.template is None:
            return HttpResponse('No template assigned. Cannot generate PDF.', status=400)
        pdf_bytes = render_invoice_pdf(invoice, request.build_absolute_uri('/'))
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="invoice_{invoice.invoice_number}.pdf"'
        return response

    _SEND_RATE_LIMIT = 30  # invoice emails per user per hour

    def send_view(self, request, pk):
        """GET: show the send form. POST: email the invoice PDF to the recipient."""
        from django.contrib import messages
        from django.core.cache import cache
        from django.core.exceptions import ValidationError
        from django.core.validators import validate_email
        from django.shortcuts import redirect
        from common.invoice_email import send_invoice_email

        invoice = self._get_invoice(request, pk)
        info = self.model._meta.app_label, self.model._meta.model_name
        changelist = reverse(f'{self.admin_site.name}:%s_%s_changelist' % info)

        if invoice.template is None:
            messages.error(request, 'Assign a template to this invoice before sending.')
            return redirect(changelist)

        if request.method != 'POST':
            default_recipient = invoice.client.email if invoice.client else ''
            return self._render_send_form(request, invoice, default_recipient, '')

        recipient = request.POST.get('recipient', '').strip()
        message = request.POST.get('message', '').strip()
        try:
            validate_email(recipient)
        except ValidationError:
            messages.error(request, 'Enter a valid email address.')
            return self._render_send_form(request, invoice, recipient, message)

        rate_key = f'inv_send_rate_{request.user.pk}'
        if cache.get(rate_key, 0) >= self._SEND_RATE_LIMIT:
            messages.error(request, 'Hourly invoice-send limit reached. Please try again later.')
            return redirect(changelist)

        try:
            send_invoice_email(
                invoice, recipient, message, request.user,
                request.build_absolute_uri('/'),
            )
        except Exception:
            messages.error(request, 'Could not send the invoice. Please try again in a moment.')
            return redirect(changelist)

        cache.set(rate_key, cache.get(rate_key, 0) + 1, 3600)
        messages.success(request, f'Invoice {invoice.invoice_number} emailed to {recipient}.')
        return redirect(changelist)

    def _render_send_form(self, request, invoice, recipient, message):
        """Render the invoice send form with admin chrome."""
        from django.shortcuts import render
        context = {
            **self.admin_site.each_context(request),
            'title': f'Send Invoice {invoice.invoice_number}',
            'invoice': invoice,
            'recipient': recipient,
            'message': message,
            'opts': self.model._meta,
        }
        return render(request, 'user_admin/invoice_send.html', context)

    def _before_duplicate(self, request):
        """
        Hook called before an invoice is duplicated.

        Return a human-readable error string to abort the duplication (shown to
        the user), or ``None`` to proceed. The base implementation allows the
        duplication for free; user_admin overrides this to charge a credit.
        """
        return None

    def _next_invoice_number(self, owner, base):
        """
        Return a copy invoice number unique for ``owner``.

        Appends ``-COPY`` to ``base``, then ``-COPY-2``, ``-COPY-3`` … until the
        candidate is free, mirroring the slug-collision loop used for templates.
        """
        from apps.db.models import Invoice
        candidate = f'{base}-COPY'
        i = 2
        while Invoice.objects.filter(created_by=owner, invoice_number=candidate).exists():
            candidate = f'{base}-COPY-{i}'
            i += 1
        return candidate

    def duplicate_view(self, request, pk):
        """GET: confirm duplication. POST: clone an invoice and its line items into a fresh draft."""
        import datetime as _datetime

        from django.contrib import messages
        from django.db import transaction
        from django.shortcuts import redirect, render

        info = self.model._meta.app_label, self.model._meta.model_name
        changelist = reverse(f'{self.admin_site.name}:%s_%s_changelist' % info)

        source = self._get_invoice(request, pk)

        if request.method != 'POST':
            context = {
                **self.admin_site.each_context(request),
                'title': f'Duplicate Invoice {source.invoice_number}',
                'invoice': source,
                'opts': self.model._meta,
            }
            return render(request, 'admin/invoice_duplicate.html', context)

        with transaction.atomic():
            error = self._before_duplicate(request)
            if error:
                messages.error(request, error)
                return redirect(changelist)

            items = list(source.items.all())

            copy = source
            copy.pk = None
            copy._state.adding = True
            copy.status = 'draft'
            copy.sent_at = None
            copy.date = _datetime.date.today()
            copy.invoice_number = self._next_invoice_number(
                source.created_by, source.invoice_number,
            )
            copy.save()

            for item in items:
                item.pk = None
                item._state.adding = True
                item.invoice = copy
                item.save()

        messages.success(
            request,
            f'Invoice {copy.invoice_number} created as a copy.',
        )
        return redirect(changelist)

    @display(description='Actions')
    def action_buttons(self, obj):
        """Return HTML Preview, PDF, Send, and Duplicate buttons for the invoice changelist row."""
        info = self.model._meta.app_label, self.model._meta.model_name
        preview_url = reverse(f'{self.admin_site.name}:%s_%s_preview' % info, args=[obj.pk])
        pdf_url = reverse(f'{self.admin_site.name}:%s_%s_pdf' % info, args=[obj.pk])
        send_url = reverse(f'{self.admin_site.name}:%s_%s_send' % info, args=[obj.pk])
        duplicate_url = reverse(f'{self.admin_site.name}:%s_%s_duplicate' % info, args=[obj.pk])
        return format_html(
            '<span style="white-space:nowrap">'
            '<a href="{}" onclick="window.open(this.href,\'inv_preview\','
            '\'width=900,height=1100,scrollbars=yes\');return false;" '
            'style="margin-right:4px;" class="button">Preview</a>'
            '<a href="{}" style="margin-right:4px;" class="button">PDF</a>'
            '<a href="{}" style="margin-right:4px;" class="button">Send</a>'
            '<a href="{}" class="button">Duplicate</a>'
            '</span>',
            preview_url,
            pdf_url,
            send_url,
            duplicate_url,
        )
