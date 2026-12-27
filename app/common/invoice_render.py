"""
Invoice rendering utilities shared by user_admin and api_v1.

render_invoice_html(invoice) -> str
    Renders invoice.template.html_content with a sandboxed context.
    When invoice is an ORM model instance, it is first serialized to plain
    SimpleNamespace objects so templates can only reach explicitly whitelisted
    fields — preventing ORM traversal to sensitive data such as
    company.created_by.password.

render_invoice_pdf(invoice, base_url) -> bytes
    Calls render_invoice_html() then converts to PDF via weasyprint.
    Returns raw PDF bytes.
"""
from types import SimpleNamespace

from django.template import Context, Template


# ── Safe serialisers ──────────────────────────────────────────────────────────

class _Items(list):
    """List subclass so Django templates can use {{ invoice.items.all }}."""
    @property
    def all(self):
        return self


def _safe_item(item):
    return SimpleNamespace(
        description=str(item.description),
        unit=str(item.unit),
        quantity=item.quantity,
        unit_price=item.unit_price,
        amount=item.amount,
    )


def _safe_client(client):
    if client is None:
        return None
    return SimpleNamespace(
        name=str(client.name),
        company_name=str(client.company_name),
        email=str(client.email),
        phone=str(client.phone),
        address=str(client.address),
        country=str(client.country),
        gst_number=str(client.gst_number),
    )


class _Logo(str):
    """URL string that also supports `.url` access.

    Templates in the wild use either {{ company.logo }} or {{ company.logo.url }};
    both must yield the URL. Empty instance is falsy so {% if company.logo %}
    skips correctly when the company has no logo.
    """
    @property
    def url(self):
        return str(self)


def _safe_company(company):
    try:
        logo_url = company.logo.url if company.logo else ''
    except (ValueError, AttributeError):
        logo_url = ''
    return SimpleNamespace(
        name=str(company.name),
        address=str(company.address),
        email=str(company.email),
        mobile=str(getattr(company, 'mobile', '')),
        website=str(getattr(company, 'website', '')),
        country=str(getattr(company, 'country', '')),
        logo=_Logo(logo_url),
        tax_label=str(getattr(company, 'tax_label', '')),
        tax_number=str(getattr(company, 'tax_number', '')),
        tax_label_2=str(getattr(company, 'tax_label_2', '')),
        tax_number_2=str(getattr(company, 'tax_number_2', '')),
        bank_account_holder=str(getattr(company, 'bank_account_holder', '')),
        bank_account_number=str(getattr(company, 'bank_account_number', '')),
        bank_account_type=str(getattr(company, 'bank_account_type', '')),
        bank_name=str(getattr(company, 'bank_name', '')),
        bank_routing_label=str(getattr(company, 'bank_routing_label', '')),
        bank_routing_code=str(getattr(company, 'bank_routing_code', '')),
    )


def _safe_invoice(invoice):
    """Serialize an ORM Invoice to a plain SimpleNamespace for template rendering."""
    safe_company = _safe_company(invoice.company)
    return SimpleNamespace(
        invoice_number=str(invoice.invoice_number),
        date=invoice.date,
        due_date=invoice.due_date,
        currency=str(invoice.currency),
        status=str(invoice.status),
        notes=str(invoice.notes),
        tax_rate=invoice.tax_rate,
        discount_amount=invoice.discount_amount,
        subtotal=invoice.subtotal,
        tax_amount=invoice.tax_amount,
        total_amount=invoice.total_amount,
        ship_to_name=str(getattr(invoice, 'ship_to_name', '')),
        ship_to_address=str(getattr(invoice, 'ship_to_address', '')),
        ship_to_country=str(getattr(invoice, 'ship_to_country', '')),
        client=_safe_client(invoice.client),
        items=_Items(_safe_item(i) for i in invoice.items.all()),
        company=safe_company,
    )


# ── Public API ────────────────────────────────────────────────────────────────

def render_invoice_html(invoice) -> str:
    if invoice.template is None:
        raise ValueError(f'Invoice {invoice.invoice_number} has no template assigned.')

    # Serialize ORM model to plain objects to prevent template traversal to
    # sensitive fields (e.g. invoice.company.created_by.password).
    from django.db.models import Model
    if isinstance(invoice, Model):
        safe_inv = _safe_invoice(invoice)
        safe_company = safe_inv.company
    else:
        safe_inv = invoice
        safe_company = getattr(invoice, 'company', None)

    context = Context({
        'invoice': safe_inv,
        'company': safe_company,
        'brand': safe_company,
    })
    return Template(invoice.template.html_content).render(context)


def render_invoice_pdf(invoice, base_url: str) -> bytes:
    html = render_invoice_html(invoice)  # raises ValueError if no template — before weasyprint import
    from weasyprint import HTML
    html = html.replace('</head>', '<style>@page{size:A4;margin:0;}</style></head>', 1)
    return HTML(string=html, base_url=base_url).write_pdf()
