"""Management command: seed global invoice templates."""
from django.core.management.base import BaseCommand

from apps.db.models import InvoiceTemplate

TEMPLATES = [
    {
        'name': 'Classic',
        'slug': 'classic',
        'description': 'Clean professional layout with a blue header and line-item table. Good all-purpose choice.',
        'html_content': """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: Arial, sans-serif; font-size: 13px; color: #1e293b; margin: 0; }
  .page { padding: 40px; }
  .header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 32px; }
  .logo { max-height: 60px; }
  .company-name { font-size: 20px; font-weight: 700; }
  .label { font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: .05em; }
  .invoice-title { font-size: 28px; font-weight: 700; color: #417690; margin-bottom: 4px; }
  .section { display: flex; gap: 40px; margin-bottom: 28px; }
  .block { flex: 1; }
  .block strong { display: block; margin-bottom: 4px; }
  table { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
  thead th { background: #417690; color: #fff; padding: 8px 10px; text-align: left; font-size: 12px; }
  tbody td { padding: 8px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
  tbody tr:last-child td { border-bottom: none; }
  .totals { width: 260px; margin-left: auto; }
  .totals tr td { padding: 5px 10px; }
  .totals tr td:first-child { color: #64748b; }
  .totals tr td:last-child { text-align: right; font-weight: 500; }
  .totals .grand-total td { font-size: 15px; font-weight: 700; border-top: 2px solid #417690; padding-top: 8px; }
  .notes { background: #f8fafc; border-left: 3px solid #417690; padding: 10px 14px; margin-bottom: 24px; font-size: 12px; }
  .bank { font-size: 12px; color: #64748b; margin-top: 24px; border-top: 1px solid #e2e8f0; padding-top: 16px; }
</style>
</head>
<body>
<div class="page">

<div class="header">
  <div>
    {% if company.logo %}
      <img class="logo" src="{{ company.logo.url }}" alt="{{ company.name }}">
    {% else %}
      <div class="company-name">{{ company.name }}</div>
    {% endif %}
    <div style="margin-top:6px;font-size:12px;color:#64748b">{{ company.address }}</div>
    {% if company.tax_label %}
      <div style="font-size:12px;color:#64748b">{{ company.tax_label }}: {{ company.tax_number }}</div>
    {% endif %}
    {% if company.tax_label_2 %}
      <div style="font-size:12px;color:#64748b">{{ company.tax_label_2 }}: {{ company.tax_number_2 }}</div>
    {% endif %}
  </div>
  <div style="text-align:right">
    <div class="invoice-title">INVOICE</div>
    <div><span class="label">Invoice No.</span> {{ invoice.invoice_number }}</div>
    <div><span class="label">Date</span> {{ invoice.date }}</div>
    {% if invoice.due_date %}
      <div><span class="label">Due</span> {{ invoice.due_date }}</div>
    {% endif %}
  </div>
</div>

<div class="section">
  <div class="block">
    <div class="label">Bill To</div>
    {% if invoice.client %}
      <strong>{{ invoice.client.company_name|default:invoice.client.name }}</strong>
      {% if invoice.client.company_name %}{{ invoice.client.name }}<br>{% endif %}
      {{ invoice.client.address }}<br>{{ invoice.client.country }}
      {% if invoice.client.gst_number %}
        <br><span style="font-size:11px">GST: {{ invoice.client.gst_number }}</span>
      {% endif %}
    {% endif %}
  </div>
  {% if invoice.ship_to_name %}
  <div class="block">
    <div class="label">Ship To</div>
    <strong>{{ invoice.ship_to_name }}</strong>
    {{ invoice.ship_to_address }}<br>{{ invoice.ship_to_country }}
  </div>
  {% endif %}
  <div class="block" style="text-align:right">
    <div class="label">Currency</div>
    <strong>{{ invoice.currency }}</strong>
  </div>
</div>

<table>
  <thead>
    <tr>
      <th>Description</th>
      <th style="width:80px;text-align:center">Qty</th>
      <th style="width:60px;text-align:center">Unit</th>
      <th style="width:100px;text-align:right">Unit Price</th>
      <th style="width:100px;text-align:right">Amount</th>
    </tr>
  </thead>
  <tbody>
    {% for item in invoice.items.all %}
    <tr>
      <td>{{ item.description }}</td>
      <td style="text-align:center">{{ item.quantity }}</td>
      <td style="text-align:center">{{ item.unit }}</td>
      <td style="text-align:right">{{ invoice.currency }} {{ item.unit_price }}</td>
      <td style="text-align:right">{{ invoice.currency }} {{ item.amount }}</td>
    </tr>
    {% endfor %}
  </tbody>
</table>

<table class="totals">
  <tr><td>Subtotal</td><td>{{ invoice.currency }} {{ invoice.subtotal }}</td></tr>
  {% if invoice.discount_amount and invoice.discount_amount != "0.00" %}
  <tr><td>Discount</td><td>&minus; {{ invoice.currency }} {{ invoice.discount_amount }}</td></tr>
  {% endif %}
  {% if invoice.tax_rate and invoice.tax_rate != "0.00" %}
  <tr><td>Tax ({{ invoice.tax_rate }}%)</td><td>{{ invoice.currency }} {{ invoice.tax_amount }}</td></tr>
  {% endif %}
  <tr class="grand-total">
    <td>Total Due</td>
    <td>{{ invoice.currency }} {{ invoice.total_amount }}</td>
  </tr>
</table>

{% if invoice.notes %}
<div class="notes">{{ invoice.notes }}</div>
{% endif %}

{% if company.bank_account_number %}
<div class="bank">
  <strong>Payment Details</strong><br>
  Bank: {{ company.bank_name }} &nbsp;|&nbsp;
  Account: {{ company.bank_account_holder }} &nbsp;|&nbsp;
  {{ company.bank_account_number }}
  {% if company.bank_routing_label %}
    &nbsp;|&nbsp; {{ company.bank_routing_label }}: {{ company.bank_routing_code }}
  {% endif %}
</div>
{% endif %}

</div>
</body>
</html>""",
    },
    {
        'name': 'Minimal',
        'slug': 'minimal',
        'description': 'Understated black-and-white layout. Clean typography, no background colours.',
        'html_content': """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-size: 13px; color: #111; margin: 0; }
  .page { padding: 48px; }
  .top { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 40px; }
  .company-name { font-size: 18px; font-weight: 700; letter-spacing: -.02em; }
  .company-meta { font-size: 11px; color: #555; margin-top: 4px; line-height: 1.6; }
  .logo { max-height: 52px; }
  .inv-label { font-size: 28px; font-weight: 300; letter-spacing: -.03em; color: #111; }
  .inv-meta { font-size: 11px; color: #555; text-align: right; margin-top: 6px; line-height: 1.8; }
  .divider { border: none; border-top: 1px solid #111; margin: 0 0 24px; }
  .parties { display: flex; gap: 48px; margin-bottom: 32px; }
  .party-label { font-size: 9px; font-weight: 700; text-transform: uppercase; letter-spacing: .1em; color: #888; margin-bottom: 6px; }
  .party-name { font-weight: 600; font-size: 13px; }
  .party-detail { font-size: 11px; color: #555; line-height: 1.6; }
  table { width: 100%; border-collapse: collapse; margin-bottom: 24px; }
  thead th { border-bottom: 1px solid #111; padding: 6px 8px; font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; color: #555; text-align: left; }
  tbody td { padding: 9px 8px; border-bottom: 1px solid #e5e5e5; font-size: 12px; vertical-align: top; }
  tbody tr:last-child td { border-bottom: none; }
  .totals-wrap { display: flex; justify-content: flex-end; }
  .totals { width: 240px; font-size: 12px; }
  .totals tr td { padding: 4px 8px; }
  .totals tr td:last-child { text-align: right; }
  .totals .total-row td { font-size: 14px; font-weight: 700; border-top: 1px solid #111; padding-top: 8px; }
  .notes { font-size: 11px; color: #555; margin-top: 32px; border-top: 1px solid #e5e5e5; padding-top: 12px; }
  .bank { font-size: 11px; color: #555; margin-top: 16px; line-height: 1.7; }
</style>
</head>
<body>
<div class="page">

<div class="top">
  <div>
    {% if company.logo %}
      <img class="logo" src="{{ company.logo.url }}" alt="{{ company.name }}">
    {% else %}
      <div class="company-name">{{ company.name }}</div>
    {% endif %}
    <div class="company-meta">
      {{ company.address }}<br>
      {% if company.tax_label %}{{ company.tax_label }}: {{ company.tax_number }}<br>{% endif %}
      {% if company.tax_label_2 %}{{ company.tax_label_2 }}: {{ company.tax_number_2 }}<br>{% endif %}
      {% if company.email %}{{ company.email }}{% endif %}
    </div>
  </div>
  <div>
    <div class="inv-label">Invoice</div>
    <div class="inv-meta">
      <strong>{{ invoice.invoice_number }}</strong><br>
      Issued {{ invoice.date }}<br>
      {% if invoice.due_date %}Due {{ invoice.due_date }}<br>{% endif %}
      {{ invoice.currency }}
    </div>
  </div>
</div>

<hr class="divider">

<div class="parties">
  <div>
    <div class="party-label">Bill To</div>
    {% if invoice.client %}
      <div class="party-name">{{ invoice.client.company_name|default:invoice.client.name }}</div>
      <div class="party-detail">
        {% if invoice.client.company_name %}{{ invoice.client.name }}<br>{% endif %}
        {{ invoice.client.address }}<br>{{ invoice.client.country }}
        {% if invoice.client.gst_number %}<br>GST: {{ invoice.client.gst_number }}{% endif %}
      </div>
    {% endif %}
  </div>
  {% if invoice.ship_to_name %}
  <div>
    <div class="party-label">Ship To</div>
    <div class="party-name">{{ invoice.ship_to_name }}</div>
    <div class="party-detail">{{ invoice.ship_to_address }}<br>{{ invoice.ship_to_country }}</div>
  </div>
  {% endif %}
</div>

<table>
  <thead>
    <tr>
      <th>Description</th>
      <th style="width:60px;text-align:center">Qty</th>
      <th style="width:50px;text-align:center">Unit</th>
      <th style="width:90px;text-align:right">Unit Price</th>
      <th style="width:90px;text-align:right">Amount</th>
    </tr>
  </thead>
  <tbody>
    {% for item in invoice.items.all %}
    <tr>
      <td>{{ item.description }}</td>
      <td style="text-align:center">{{ item.quantity }}</td>
      <td style="text-align:center">{{ item.unit }}</td>
      <td style="text-align:right">{{ item.unit_price }}</td>
      <td style="text-align:right">{{ item.amount }}</td>
    </tr>
    {% endfor %}
  </tbody>
</table>

<div class="totals-wrap">
  <table class="totals">
    <tr><td>Subtotal</td><td>{{ invoice.currency }} {{ invoice.subtotal }}</td></tr>
    {% if invoice.discount_amount and invoice.discount_amount != "0.00" %}
    <tr><td>Discount</td><td>&minus; {{ invoice.currency }} {{ invoice.discount_amount }}</td></tr>
    {% endif %}
    {% if invoice.tax_rate and invoice.tax_rate != "0.00" %}
    <tr><td>Tax ({{ invoice.tax_rate }}%)</td><td>{{ invoice.currency }} {{ invoice.tax_amount }}</td></tr>
    {% endif %}
    <tr class="total-row"><td>Total Due</td><td>{{ invoice.currency }} {{ invoice.total_amount }}</td></tr>
  </table>
</div>

{% if invoice.notes %}
<div class="notes">{{ invoice.notes }}</div>
{% endif %}

{% if company.bank_account_number %}
<div class="bank">
  <strong>Payment Details</strong><br>
  {{ company.bank_name }} &nbsp;&bull;&nbsp; {{ company.bank_account_holder }} &nbsp;&bull;&nbsp; {{ company.bank_account_number }}
  {% if company.bank_routing_label %} &nbsp;&bull;&nbsp; {{ company.bank_routing_label }}: {{ company.bank_routing_code }}{% endif %}
</div>
{% endif %}

</div>
</body>
</html>""",
    },
    {
        'name': 'Bold',
        'slug': 'bold',
        'description': 'High-contrast dark header with white text. Stands out while remaining professional.',
        'html_content': """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: Arial, sans-serif; font-size: 13px; color: #1e293b; margin: 0; }
  .top-bar { background: #1e293b; color: #fff; padding: 32px 40px; display: flex; justify-content: space-between; align-items: flex-start; }
  .company-name { font-size: 22px; font-weight: 700; letter-spacing: -.02em; }
  .company-meta { font-size: 11px; color: #94a3b8; margin-top: 6px; line-height: 1.7; }
  .logo { max-height: 52px; filter: brightness(0) invert(1); }
  .inv-block { text-align: right; }
  .inv-title { font-size: 13px; font-weight: 600; text-transform: uppercase; letter-spacing: .12em; color: #94a3b8; margin-bottom: 4px; }
  .inv-number { font-size: 26px; font-weight: 700; }
  .inv-dates { font-size: 11px; color: #94a3b8; margin-top: 6px; line-height: 1.7; }
  .body { padding: 32px 40px; }
  .parties { display: flex; gap: 48px; margin-bottom: 28px; }
  .party { flex: 1; }
  .party-label { font-size: 9px; font-weight: 700; text-transform: uppercase; letter-spacing: .1em; color: #94a3b8; margin-bottom: 6px; }
  .party-name { font-weight: 700; font-size: 14px; margin-bottom: 3px; }
  .party-detail { font-size: 11px; color: #64748b; line-height: 1.6; }
  table { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
  thead th { background: #f1f5f9; padding: 9px 10px; font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; color: #64748b; text-align: left; border-bottom: 2px solid #1e293b; }
  tbody td { padding: 10px 10px; border-bottom: 1px solid #f1f5f9; font-size: 12px; vertical-align: top; }
  tbody tr:last-child td { border-bottom: none; }
  .totals { width: 280px; margin-left: auto; font-size: 12px; }
  .totals tr td { padding: 5px 10px; }
  .totals tr td:first-child { color: #64748b; }
  .totals tr td:last-child { text-align: right; font-weight: 500; }
  .totals .grand { background: #1e293b; color: #fff; }
  .totals .grand td { font-size: 14px; font-weight: 700; padding: 10px 10px; }
  .notes { background: #f8fafc; border-left: 4px solid #1e293b; padding: 10px 14px; margin-top: 8px; font-size: 12px; color: #475569; }
  .bank { font-size: 11px; color: #64748b; margin-top: 20px; padding-top: 14px; border-top: 1px solid #e2e8f0; line-height: 1.7; }
</style>
</head>
<body>

<div class="top-bar">
  <div>
    {% if company.logo %}
      <img class="logo" src="{{ company.logo.url }}" alt="{{ company.name }}">
    {% else %}
      <div class="company-name">{{ company.name }}</div>
    {% endif %}
    <div class="company-meta">
      {{ company.address }}<br>
      {% if company.tax_label %}{{ company.tax_label }}: {{ company.tax_number }}<br>{% endif %}
      {% if company.tax_label_2 %}{{ company.tax_label_2 }}: {{ company.tax_number_2 }}{% endif %}
    </div>
  </div>
  <div class="inv-block">
    <div class="inv-title">Invoice</div>
    <div class="inv-number">{{ invoice.invoice_number }}</div>
    <div class="inv-dates">
      Issued {{ invoice.date }}<br>
      {% if invoice.due_date %}Due {{ invoice.due_date }}<br>{% endif %}
      Currency: {{ invoice.currency }}
    </div>
  </div>
</div>

<div class="body">

  <div class="parties">
    <div class="party">
      <div class="party-label">Bill To</div>
      {% if invoice.client %}
        <div class="party-name">{{ invoice.client.company_name|default:invoice.client.name }}</div>
        <div class="party-detail">
          {% if invoice.client.company_name %}{{ invoice.client.name }}<br>{% endif %}
          {{ invoice.client.address }}<br>{{ invoice.client.country }}
          {% if invoice.client.gst_number %}<br>GST: {{ invoice.client.gst_number }}{% endif %}
        </div>
      {% endif %}
    </div>
    {% if invoice.ship_to_name %}
    <div class="party">
      <div class="party-label">Ship To</div>
      <div class="party-name">{{ invoice.ship_to_name }}</div>
      <div class="party-detail">{{ invoice.ship_to_address }}<br>{{ invoice.ship_to_country }}</div>
    </div>
    {% endif %}
  </div>

  <table>
    <thead>
      <tr>
        <th>Description</th>
        <th style="width:70px;text-align:center">Qty</th>
        <th style="width:55px;text-align:center">Unit</th>
        <th style="width:100px;text-align:right">Unit Price</th>
        <th style="width:100px;text-align:right">Amount</th>
      </tr>
    </thead>
    <tbody>
      {% for item in invoice.items.all %}
      <tr>
        <td>{{ item.description }}</td>
        <td style="text-align:center">{{ item.quantity }}</td>
        <td style="text-align:center">{{ item.unit }}</td>
        <td style="text-align:right">{{ invoice.currency }} {{ item.unit_price }}</td>
        <td style="text-align:right">{{ invoice.currency }} {{ item.amount }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <table class="totals">
    <tr><td>Subtotal</td><td>{{ invoice.currency }} {{ invoice.subtotal }}</td></tr>
    {% if invoice.discount_amount and invoice.discount_amount != "0.00" %}
    <tr><td>Discount</td><td>&minus; {{ invoice.currency }} {{ invoice.discount_amount }}</td></tr>
    {% endif %}
    {% if invoice.tax_rate and invoice.tax_rate != "0.00" %}
    <tr><td>Tax ({{ invoice.tax_rate }}%)</td><td>{{ invoice.currency }} {{ invoice.tax_amount }}</td></tr>
    {% endif %}
    <tr class="grand">
      <td>Total Due</td>
      <td>{{ invoice.currency }} {{ invoice.total_amount }}</td>
    </tr>
  </table>

  {% if invoice.notes %}
  <div class="notes">{{ invoice.notes }}</div>
  {% endif %}

  {% if company.bank_account_number %}
  <div class="bank">
    <strong>Payment Details</strong><br>
    Bank: {{ company.bank_name }} &nbsp;|&nbsp;
    Account: {{ company.bank_account_holder }} &nbsp;|&nbsp;
    {{ company.bank_account_number }}
    {% if company.bank_routing_label %}
      &nbsp;|&nbsp; {{ company.bank_routing_label }}: {{ company.bank_routing_code }}
    {% endif %}
  </div>
  {% endif %}

</div>
</body>
</html>""",
    },
]


class Command(BaseCommand):
    help = 'Seed global invoice templates (always updates html_content to match this file).'

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        for tpl in TEMPLATES:
            _, created = InvoiceTemplate.objects.update_or_create(
                slug=tpl['slug'],
                defaults={
                    'name': tpl['name'],
                    'description': tpl['description'],
                    'html_content': tpl['html_content'],
                    'created_by': None,
                },
            )
            if created:
                status = 'created'
                created_count += 1
            else:
                status = 'updated'
                updated_count += 1
            self.stdout.write(f"  {tpl['slug']}: {status}")

        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {created_count} created, {updated_count} updated.'
        ))
