"""Management command: seed dummy companies, clients and invoices for a user."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.db.models import (
    Client,
    Company,
    Invoice,
    InvoiceItem,
    InvoiceTemplate,
    UserBalance,
)

COMPANIES = [
    {
        'name': 'Acme Studios Pvt. Ltd.',
        'address': '14 Marine Drive\nMumbai 400020\nMaharashtra, India',
        'website': 'https://acmestudios.example',
        'mobile': '+91 98200 11122',
        'email': 'billing@acmestudios.example',
        'country': 'India',
        'tax_label': 'GST',
        'tax_number': '27AAACA1234F1Z5',
        'tax_label_2': 'PAN',
        'tax_number_2': 'AAACA1234F',
        'bank_account_holder': 'Acme Studios Pvt. Ltd.',
        'bank_account_number': '0040123456789',
        'bank_account_type': 'Current',
        'bank_name': 'HDFC Bank',
        'bank_routing_label': 'IFSC',
        'bank_routing_code': 'HDFC0000040',
    },
    {
        'name': 'Northwind Consulting LLC',
        'address': '500 Market Street, Suite 200\nSan Francisco, CA 94105\nUnited States',
        'website': 'https://northwind.example',
        'mobile': '+1 415 555 0188',
        'email': 'invoices@northwind.example',
        'country': 'United States',
        'tax_label': 'EIN',
        'tax_number': '88-1234567',
        'bank_account_holder': 'Northwind Consulting LLC',
        'bank_account_number': '000123456789',
        'bank_account_type': 'Checking',
        'bank_name': 'Silicon Valley Bank',
        'bank_routing_label': 'Routing No.',
        'bank_routing_code': '121140399',
    },
]

CLIENTS = [
    {
        'name': 'Priya Sharma',
        'company_name': 'Lotus Retail Pvt. Ltd.',
        'email': 'priya@lotusretail.example',
        'phone': '+91 98765 43210',
        'address': '22 Brigade Road\nBengaluru 560001',
        'country': 'India',
        'gst_number': '29AABCL5678Q1Z2',
    },
    {
        'name': 'Rahul Mehta',
        'company_name': 'Mehta & Sons',
        'email': 'rahul@mehtaandsons.example',
        'phone': '+91 99887 66554',
        'address': '7 Park Street\nKolkata 700016',
        'country': 'India',
        'gst_number': '19AABCM9876R1Z8',
    },
    {
        'name': 'Sarah Johnson',
        'company_name': 'Bluewave Media Inc.',
        'email': 'sarah@bluewavemedia.example',
        'phone': '+1 212 555 0144',
        'address': '88 Hudson Yards\nNew York, NY 10001',
        'country': 'United States',
        'gst_number': '',
    },
    {
        'name': 'David Müller',
        'company_name': 'Müller Logistik GmbH',
        'email': 'david@mueller-logistik.example',
        'phone': '+49 30 5555 7788',
        'address': 'Friedrichstraße 100\n10117 Berlin',
        'country': 'Germany',
        'gst_number': '',
    },
    {
        'name': 'Aiko Tanaka',
        'company_name': '',
        'email': 'aiko.tanaka@example.com',
        'phone': '+81 3 5555 0100',
        'address': '1-2-3 Shibuya\nTokyo 150-0002',
        'country': 'Japan',
        'gst_number': '',
    },
]


def _today():
    return date.today()


def _build_invoices():
    """Return seed invoices keyed by invoice_number, each with items inline."""
    today = _today()
    return [
        {
            'invoice_number': 'INV-2026-0001',
            'company': 'Acme Studios Pvt. Ltd.',
            'client': 'Priya Sharma',
            'template_slug': 'classic',
            'date': today - timedelta(days=45),
            'due_date': today - timedelta(days=15),
            'currency': 'INR',
            'status': 'paid',
            'notes': 'Thank you for your business. Payment received via NEFT.',
            'tax_rate': Decimal('18'),
            'discount_amount': Decimal('0'),
            'items': [
                {'description': 'Website redesign — homepage', 'unit': 'project', 'quantity': 1, 'unit_price': Decimal('45000.00')},
                {'description': 'Design revisions', 'unit': 'hours', 'quantity': 6, 'unit_price': Decimal('1500.00')},
            ],
        },
        {
            'invoice_number': 'INV-2026-0002',
            'company': 'Acme Studios Pvt. Ltd.',
            'client': 'Rahul Mehta',
            'template_slug': 'minimal',
            'date': today - timedelta(days=20),
            'due_date': today + timedelta(days=10),
            'currency': 'INR',
            'status': 'sent',
            'notes': 'Net-30 payment terms. Please reference invoice number on transfer.',
            'tax_rate': Decimal('18'),
            'discount_amount': Decimal('2500'),
            'items': [
                {'description': 'Branding consultation', 'unit': 'hours', 'quantity': 12, 'unit_price': Decimal('2200.00')},
                {'description': 'Logo design — final files', 'unit': 'package', 'quantity': 1, 'unit_price': Decimal('18000.00')},
            ],
        },
        {
            'invoice_number': 'INV-2026-0003',
            'company': 'Acme Studios Pvt. Ltd.',
            'client': 'Priya Sharma',
            'template_slug': 'bold',
            'date': today - timedelta(days=70),
            'due_date': today - timedelta(days=40),
            'currency': 'INR',
            'status': 'overdue',
            'notes': 'This invoice is past due. Please remit payment at your earliest convenience.',
            'tax_rate': Decimal('18'),
            'discount_amount': Decimal('0'),
            'items': [
                {'description': 'E-commerce integration', 'unit': 'project', 'quantity': 1, 'unit_price': Decimal('80000.00')},
                {'description': 'Payment gateway setup', 'unit': 'hours', 'quantity': 8, 'unit_price': Decimal('1800.00')},
                {'description': 'Staff training session', 'unit': 'session', 'quantity': 2, 'unit_price': Decimal('5000.00')},
            ],
        },
        {
            'invoice_number': 'NW-2026-101',
            'company': 'Northwind Consulting LLC',
            'client': 'Sarah Johnson',
            'template_slug': 'classic',
            'date': today - timedelta(days=10),
            'due_date': today + timedelta(days=20),
            'currency': 'USD',
            'status': 'sent',
            'notes': 'Wire transfers preferred. Late fee of 1.5% per month after due date.',
            'tax_rate': Decimal('0'),
            'discount_amount': Decimal('0'),
            'items': [
                {'description': 'Cloud architecture review', 'unit': 'days', 'quantity': 5, 'unit_price': Decimal('1800.00')},
                {'description': 'Cost optimisation report', 'unit': 'report', 'quantity': 1, 'unit_price': Decimal('2500.00')},
            ],
        },
        {
            'invoice_number': 'NW-2026-102',
            'company': 'Northwind Consulting LLC',
            'client': 'David Müller',
            'template_slug': 'minimal',
            'date': today - timedelta(days=90),
            'due_date': today - timedelta(days=60),
            'currency': 'EUR',
            'status': 'paid',
            'notes': 'Payment received. Thank you.',
            'tax_rate': Decimal('19'),
            'discount_amount': Decimal('150'),
            'items': [
                {'description': 'Logistics platform audit', 'unit': 'project', 'quantity': 1, 'unit_price': Decimal('6500.00')},
                {'description': 'Onsite workshop', 'unit': 'days', 'quantity': 2, 'unit_price': Decimal('1200.00')},
            ],
        },
        {
            'invoice_number': 'NW-2026-103',
            'company': 'Northwind Consulting LLC',
            'client': 'Aiko Tanaka',
            'template_slug': 'bold',
            'date': today - timedelta(days=2),
            'due_date': None,
            'currency': 'USD',
            'status': 'draft',
            'notes': '',
            'tax_rate': Decimal('0'),
            'discount_amount': Decimal('0'),
            'items': [
                {'description': 'Discovery call & scoping doc', 'unit': 'hours', 'quantity': 4, 'unit_price': Decimal('250.00')},
            ],
        },
        {
            'invoice_number': 'NW-2026-099',
            'company': 'Northwind Consulting LLC',
            'client': 'Sarah Johnson',
            'template_slug': 'classic',
            'date': today - timedelta(days=120),
            'due_date': today - timedelta(days=90),
            'currency': 'USD',
            'status': 'cancelled',
            'notes': 'Cancelled at client request — replaced by NW-2026-101.',
            'tax_rate': Decimal('0'),
            'discount_amount': Decimal('0'),
            'items': [
                {'description': 'Initial scoping (cancelled)', 'unit': 'hours', 'quantity': 3, 'unit_price': Decimal('200.00')},
            ],
        },
    ]


class Command(BaseCommand):
    help = 'Seed dummy companies, clients and invoices for a user (default: admin@admin.com).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--email',
            default='admin@admin.com',
            help='Email of the user to seed data for. Defaults to admin@admin.com.',
        )
        parser.add_argument(
            '--credits',
            type=int,
            default=100,
            help='Top up the user balance to this many credits. Defaults to 100.',
        )

    def handle(self, *args, **options):
        email = options['email']
        credits = options['credits']

        User = get_user_model()
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist as exc:
            raise CommandError(f'No user with email {email!r}. Create the user first.') from exc

        self.stdout.write(self.style.MIGRATE_HEADING(f'Seeding dummy data for {user.email}'))

        # Companies
        companies = {}
        for cdata in COMPANIES:
            obj, created = Company.objects.update_or_create(
                created_by=user,
                name=cdata['name'],
                defaults={k: v for k, v in cdata.items() if k != 'name'},
            )
            companies[obj.name] = obj
            self.stdout.write(f"  company  {obj.name}: {'created' if created else 'updated'}")

        # Clients
        clients = {}
        for cdata in CLIENTS:
            obj, created = Client.objects.update_or_create(
                created_by=user,
                name=cdata['name'],
                defaults={k: v for k, v in cdata.items() if k != 'name'},
            )
            clients[obj.name] = obj
            self.stdout.write(f"  client   {obj.name}: {'created' if created else 'updated'}")

        # Templates (look up by slug — must already be seeded by seed_templates)
        templates = {t.slug: t for t in InvoiceTemplate.objects.filter(slug__in=['classic', 'minimal', 'bold'])}
        if not templates:
            self.stdout.write(self.style.WARNING(
                '  no templates found — run `python manage.py seed_templates` first to attach templates.'
            ))

        # Invoices + items
        for inv in _build_invoices():
            invoice, created = Invoice.objects.update_or_create(
                created_by=user,
                invoice_number=inv['invoice_number'],
                defaults={
                    'company': companies[inv['company']],
                    'client': clients[inv['client']],
                    'template': templates.get(inv['template_slug']),
                    'date': inv['date'],
                    'due_date': inv['due_date'],
                    'currency': inv['currency'],
                    'status': inv['status'],
                    'notes': inv['notes'],
                    'tax_rate': inv['tax_rate'],
                    'discount_amount': inv['discount_amount'],
                },
            )
            # Replace line items so re-runs stay in sync.
            invoice.items.all().delete()
            for item in inv['items']:
                InvoiceItem.objects.create(invoice=invoice, **item)
            self.stdout.write(
                f"  invoice  {invoice.invoice_number} ({invoice.status}, {invoice.currency} "
                f"{invoice.total_amount}): {'created' if created else 'updated'}"
            )

        # Balance
        balance, _ = UserBalance.objects.get_or_create(user=user)
        balance.credits = credits
        balance.save()
        self.stdout.write(f"  balance  {balance.credits} credits")

        self.stdout.write(self.style.SUCCESS('Done.'))
