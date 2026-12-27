"""
Database models for the invoice-m platform.

All shared business models live here so every other module (
user_admin, api_v1, billing) imports from a single source of truth.
"""
import secrets
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class InvoiceTemplate(models.Model):
    """HTML invoice template that can be shared globally or owned by a single user."""

    name = models.CharField(
        max_length=100,
        help_text='Display name shown in the template dropdown when creating an invoice.',
    )
    slug = models.SlugField(
        unique=True,
        help_text='URL-safe identifier, auto-generated from the name.',
    )
    description = models.TextField(
        blank=True,
        help_text="Short description of this template's style or use case.",
    )
    html_content = models.TextField(
        help_text=(
            'Full HTML of the invoice. Use {{ invoice.* }}, {{ company.* }}, '
            'and {{ invoice.client.* }} as template variables.'
        ),
    )
    created_by = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True,
        related_name='invoice_templates',
        help_text='Leave blank to create a global template visible to all users.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Return the template name."""
        return self.name


class Client(models.Model):
    """A billing contact belonging to a user's account."""

    name = models.CharField(
        max_length=255,
        help_text='Full name of the contact person or individual client.',
    )
    company_name = models.CharField(
        max_length=255, blank=True,
        help_text='Company or organisation the client belongs to. Leave blank for individual clients.',
    )
    email = models.EmailField(
        blank=True,
        help_text="Client's primary email address.",
    )
    phone = models.CharField(
        max_length=20, blank=True,
        help_text="Client's phone number including country code.",
    )
    address = models.TextField(
        blank=True,
        help_text='Full billing address.',
    )
    country = models.CharField(
        max_length=100, blank=True,
        help_text='Country of the client. Used for tax and compliance context.',
    )
    gst_number = models.CharField(
        max_length=50, blank=True,
        help_text='GST registration number (India). Printed on invoices for the buyer\'s input tax credit.',
    )
    created_by = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True,
        related_name='clients', db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=['created_by', '-created_at'], name='client_user_date_idx')]

    def __str__(self):
        """Return the client name."""
        return self.name


class Company(models.Model):
    """A seller / issuing company profile. One user may have multiple companies."""

    name = models.CharField(
        max_length=255,
        help_text='Legal or trading name of your company as it should appear on invoices.',
    )
    address = models.TextField(
        help_text='Registered or operational address printed on all invoices.',
    )
    website = models.URLField(
        blank=True,
        help_text='Company website URL shown in templates that support it.',
    )
    logo = models.ImageField(
        upload_to='company_logos/', blank=True, null=True,
        help_text='Company logo image. Displayed in templates that support it.',
    )
    mobile = models.CharField(
        max_length=20, blank=True,
        help_text='Contact mobile/phone number including country code.',
    )
    email = models.EmailField(
        blank=True,
        help_text='Company contact or billing email address.',
    )
    country = models.CharField(
        max_length=100, blank=True,
        help_text='Country your company is based in.',
    )
    tax_label = models.CharField(
        max_length=50, blank=True,
        help_text='Label for your primary tax ID, e.g. "GST", "VAT", "EIN", "ABN".',
    )
    tax_number = models.CharField(
        max_length=100, blank=True,
        help_text='Your primary tax registration number, e.g. GST or VAT number.',
    )
    tax_label_2 = models.CharField(
        max_length=50, blank=True,
        help_text='Label for a second tax ID if required, e.g. "PAN", "CIN".',
    )
    tax_number_2 = models.CharField(
        max_length=100, blank=True,
        help_text='Second tax registration number, e.g. PAN or company registration number.',
    )
    bank_account_holder = models.CharField(
        max_length=255, blank=True,
        help_text='Name of the bank account holder as it appears on the account.',
    )
    bank_account_number = models.CharField(
        max_length=50, blank=True,
        help_text='Bank account number for payment.',
    )
    bank_account_type = models.CharField(
        max_length=50, blank=True,
        help_text='Type of bank account, e.g. "Savings", "Current", "Checking".',
    )
    bank_name = models.CharField(
        max_length=100, blank=True,
        help_text='Name of the bank.',
    )
    bank_routing_label = models.CharField(
        max_length=50, blank=True,
        help_text='Label for your bank routing code, e.g. "IFSC", "SWIFT/BIC", "Routing No.".',
    )
    bank_routing_code = models.CharField(
        max_length=100, blank=True,
        help_text='The actual routing / IFSC / SWIFT code value.',
    )
    created_by = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True,
        related_name='companies', db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=['created_by', '-created_at'], name='company_user_date_idx')]

    def __str__(self):
        """Return the company name."""
        return self.name


class Invoice(models.Model):
    """An invoice issued by a Company to a Client, with line items and auto-calculated totals."""

    STATUS_CHOICES = [
        ('draft',     'Draft'),
        ('sent',      'Sent'),
        ('paid',      'Paid'),
        ('overdue',   'Overdue'),
        ('cancelled', 'Cancelled'),
    ]

    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name='invoices',
        help_text='Your company issuing this invoice.',
    )
    client = models.ForeignKey(
        Client, on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices',
        help_text='The client being billed. Leave blank for invoices without a specific client.',
    )
    template = models.ForeignKey(
        InvoiceTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices',
        help_text='HTML template used to render the invoice preview and PDF.',
    )
    invoice_number = models.CharField(
        max_length=100,
        help_text='Unique invoice identifier, e.g. "INV-2024-001".',
    )
    date = models.DateField(
        help_text='Date the invoice was issued.',
    )
    due_date = models.DateField(
        null=True, blank=True,
        help_text='Payment due date. Leave blank if no fixed deadline.',
    )
    currency = models.CharField(
        max_length=10, default='USD', blank=True,
        help_text='Currency code shown on the invoice, e.g. "USD", "INR", "EUR".',
    )
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default='draft', db_index=True,
        help_text='Current payment status of the invoice.',
    )
    ship_to_name = models.CharField(
        max_length=255, blank=True,
        help_text='Name of the shipping recipient if different from the billing client.',
    )
    ship_to_address = models.TextField(
        blank=True,
        help_text='Shipping address if goods are delivered to a different location.',
    )
    ship_to_country = models.CharField(
        max_length=100, blank=True,
        help_text='Country of the shipping destination. Important for place-of-supply rules.',
    )
    notes = models.TextField(
        blank=True,
        help_text='Payment terms, thank-you message, or any other notes printed on the invoice.',
    )
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=0,
        help_text='Tax percentage applied to the subtotal, e.g. 18 for 18% GST. Use 0 for tax-exempt.',
    )
    discount_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text='Fixed discount amount deducted from the total.',
    )
    subtotal = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text='Sum of all line-item amounts. Auto-calculated — do not edit manually.',
    )
    tax_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text='Tax amount calculated from subtotal × tax_rate. Auto-calculated.',
    )
    total_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text='Final amount due: subtotal + tax_amount − discount_amount. Auto-calculated.',
    )
    created_by = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True,
        related_name='invoices', db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    sent_at = models.DateTimeField(
        null=True, blank=True,
        help_text='When this invoice was last emailed to a recipient.',
    )

    class Meta:
        unique_together = [('created_by', 'invoice_number')]
        indexes = [models.Index(fields=['created_by', '-created_at'], name='invoice_user_date_idx')]

    def __str__(self):
        """Return invoice number and company name."""
        return f'{self.invoice_number} — {self.company.name}'

    def save(self, *args, **kwargs):
        """Fall back to a global default template when none was chosen.

        Global templates are seeded by the ``seed_templates`` management
        command; ``classic`` is the all-purpose default.
        """
        if self.template_id is None:
            global_templates = InvoiceTemplate.objects.filter(created_by__isnull=True)
            self.template = (
                global_templates.filter(slug='classic').first()
                or global_templates.order_by('id').first()
            )
        super().save(*args, **kwargs)

    def recalculate(self):
        """
        Recompute subtotal, tax_amount, and total_amount from current line items.

        Uses a direct UPDATE query instead of self.save() to avoid triggering
        post_save signals and to stay atomic with the calling InvoiceItem save.
        """
        result = self.items.aggregate(subtotal=Sum('amount'))
        self.subtotal = result['subtotal'] or Decimal('0')
        self.tax_amount = (self.subtotal * self.tax_rate / 100).quantize(Decimal('0.01'))
        self.total_amount = self.subtotal + self.tax_amount - self.discount_amount
        Invoice.objects.filter(pk=self.pk).update(
            subtotal=self.subtotal,
            tax_amount=self.tax_amount,
            total_amount=self.total_amount,
        )


class InvoiceItem(models.Model):
    """A single line item on an invoice. Saving or deleting triggers Invoice.recalculate()."""

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name='items',
    )
    description = models.CharField(
        max_length=500,
        help_text='Description of the product or service provided.',
    )
    unit = models.CharField(
        max_length=50, blank=True,
        help_text='Unit of measurement, e.g. "hours", "days", "items", "kg".',
    )
    quantity = models.DecimalField(
        max_digits=10, decimal_places=2, default=1,
        help_text='Number of units delivered.',
    )
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text='Price per unit in the invoice currency.',
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text='Line total (quantity × unit_price). Auto-calculated.',
    )

    def save(self, *args, **kwargs):
        """Compute amount before saving, then trigger invoice recalculation."""
        self.amount = self.quantity * self.unit_price
        super().save(*args, **kwargs)
        self.invoice.recalculate()

    def delete(self, *args, **kwargs):
        """Delete the item then trigger invoice recalculation."""
        invoice = self.invoice
        super().delete(*args, **kwargs)
        invoice.recalculate()

    def __str__(self):
        """Return description and computed amount."""
        return f'{self.description} — {self.amount}'


class UserBalance(models.Model):
    """Credit balance for a user. Auto-created with 10 credits via post_save signal on User."""

    user = models.OneToOneField(
        get_user_model(), on_delete=models.CASCADE, related_name='balance',
    )
    credits = models.PositiveIntegerField(
        default=10,
        help_text='Number of invoice-creation credits remaining.',
    )

    def __str__(self):
        """Return user email and credit count."""
        return f'{self.user.email}: {self.credits} credits'


class OTPToken(models.Model):
    """A single-use 6-digit OTP for passwordless email login. Expires after 10 minutes."""

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE,
    )
    token = models.CharField(
        max_length=6,
        help_text='6-digit one-time code. Auto-generated on creation.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(
        help_text='Token becomes invalid after this time. Set to now + 10 minutes on creation.',
    )
    is_used = models.BooleanField(
        default=False,
        help_text='True once the token has been successfully verified.',
    )

    def save(self, *args, **kwargs):
        """Generate a random token and set expiry on first save only."""
        if not self.pk:
            self.token = str(secrets.randbelow(10 ** 6)).zfill(6)
            self.expires_at = timezone.now() + timezone.timedelta(minutes=10)
        super().save(*args, **kwargs)

    def is_valid(self) -> bool:
        """Return True if the token has not been used and has not expired."""
        return not self.is_used and timezone.now() < self.expires_at

    def __str__(self):
        """Return a human-readable label for admin display."""
        return f'OTP for {self.user.email}'


class InvoiceEmailLog(models.Model):
    """Audit record of an invoice emailed to a recipient."""

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name='email_logs',
        help_text='The invoice that was emailed.',
    )
    recipient = models.EmailField(
        help_text='Email address the invoice was sent to.',
    )
    sent_by = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True,
        related_name='sent_invoice_emails',
        help_text='User who triggered the send.',
    )
    success = models.BooleanField(
        default=False,
        help_text='True if the email was handed off to the mail server without error.',
    )
    error = models.CharField(
        max_length=255, blank=True,
        help_text='Failure reason when success is False.',
    )
    message = models.TextField(
        blank=True,
        help_text='Optional note the sender typed, shown above the invoice in the email.',
    )
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-sent_at']
        indexes = [models.Index(fields=['invoice', '-sent_at'])]

    def __str__(self):
        return f'{self.invoice.invoice_number} → {self.recipient}'
