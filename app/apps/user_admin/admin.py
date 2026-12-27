"""
User-facing admin dashboard — invoice and company management via a custom AdminSite.

Exports:
  UserAdminSite          — AdminSite open to any authenticated user
  UserModelAdmin         — base ModelAdmin with is_authenticated permission checks
  InvoiceTemplateAdmin   — user's own templates + read-only global ones
  ClientAdmin            — user-scoped billing contacts
  CompanyAdmin           — user-scoped company profiles
  InvoiceAdmin           — credit-gated invoice creation with user-scoped FK dropdowns
  user_admin_site        — the instantiated site, registered with all models
"""
from django.conf import settings
from django.contrib import admin
from django.contrib.admin import AdminSite
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import slugify

from apps.db.models import (
    Client, Company, Invoice, InvoiceEmailLog, InvoiceItem, InvoiceTemplate, UserBalance,
)
from common.admin_mixins import InvoiceAdminMixin, InvoiceItemInlineMixin, TemplatePreviewMixin


# ── Custom AdminSite ─────────────────────────────────────────────────────────


class UserAdminSite(AdminSite):
    """Custom AdminSite that grants access to any active authenticated user, not just staff."""

    site_header = 'InvoLab'
    site_title = 'InvoLab'
    index_title = 'Dashboard'
    index_template = 'user_admin/index.html'

    def has_permission(self, request):
        """Allow access to any active, authenticated user."""
        return request.user.is_active and request.user.is_authenticated

    def each_context(self, request):
        ctx = super().each_context(request)
        # Flags the floating AI-assistant widget keys off: it renders on
        # user_admin pages only (never other admin sites) and only when enabled.
        ctx['is_user_admin'] = True
        ctx['assistant_enabled'] = getattr(settings, 'ASSISTANT_ENABLED', False)
        if request.user.is_authenticated:
            balance, _ = UserBalance.objects.get_or_create(user=request.user)
            ctx['user_credits'] = balance.credits
        return ctx

    def index(self, request, extra_context=None):
        user = request.user
        extra_context = extra_context or {}

        has_company = Company.objects.filter(created_by=user).exists()
        has_client = Client.objects.filter(created_by=user).exists()
        has_invoice = Invoice.objects.filter(created_by=user).exists()
        extra_context['setup'] = {
            'has_company': has_company,
            'has_client': has_client,
            'has_invoice': has_invoice,
            'complete': has_company and has_client and has_invoice,
        }

        qs = Invoice.objects.filter(created_by=user)
        extra_context['invoice_stats'] = {
            'total': qs.count(),
            'paid': qs.filter(status='paid').count(),
            'outstanding': qs.filter(status__in=['sent', 'overdue']).count(),
            'overdue': qs.filter(status='overdue').count(),
        }

        return super().index(request, extra_context=extra_context)

    def login(self, request, extra_context=None):
        """Redirect to OTP login instead of the default admin login form."""
        return redirect('otp_request')

    def logout(self, request, extra_context=None):
        """Log the user out and redirect to the site root."""
        from django.contrib.auth import logout
        logout(request)
        return redirect('/')


# ── Base ModelAdmin ──────────────────────────────────────────────────────────


class UserModelAdmin(admin.ModelAdmin):
    """
    Base ModelAdmin for the user dashboard.

    Replaces Django's staff/permission checks with simple is_authenticated,
    scopes querysets to the current user, and auto-assigns created_by on save.
    """

    def get_model_perms(self, request):
        """Grant all CRUD permissions to any authenticated user."""
        return {'add': True, 'change': True, 'delete': True, 'view': True}

    def has_module_permission(self, request):
        """Allow any authenticated user to see this model in the sidebar."""
        return request.user.is_authenticated

    def has_view_permission(self, request, obj=None):
        """Allow any authenticated user to view records."""
        return request.user.is_authenticated

    def has_add_permission(self, request):
        """Allow any authenticated user to create records."""
        return request.user.is_authenticated

    def has_change_permission(self, request, obj=None):
        """Allow any authenticated user to edit their own records."""
        return request.user.is_authenticated

    def has_delete_permission(self, request, obj=None):
        """Allow any authenticated user to delete their own records."""
        return request.user.is_authenticated

    def get_queryset(self, request):
        """Filter records to only those owned by the current user."""
        return super().get_queryset(request).filter(created_by=request.user)

    def save_model(self, request, obj, form, change):
        """Auto-assign created_by to the current user on first save."""
        if not obj.pk:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


# ── Per-model admins ─────────────────────────────────────────────────────────


class InvoiceTemplateAdmin(TemplatePreviewMixin, UserModelAdmin):
    """Admin for InvoiceTemplate — shows user's own templates plus read-only global ones."""

    list_display = ('name', 'slug', 'description', 'created_by', 'created_at', 'action_buttons')
    search_fields = ('name',)
    readonly_fields = ('slug', 'created_by', 'created_at')

    def get_queryset(self, request):
        """Show templates created by this user OR global templates (created_by=None)."""
        return admin.ModelAdmin.get_queryset(self, request).filter(
            Q(created_by=request.user) | Q(created_by__isnull=True)
        )

    def has_change_permission(self, request, obj=None):
        """Deny change permission on global templates (created_by=None)."""
        if obj is not None and obj.created_by is None:
            return False
        return request.user.is_authenticated

    def has_delete_permission(self, request, obj=None):
        """Deny delete permission on global templates (created_by=None)."""
        if obj is not None and obj.created_by is None:
            return False
        return request.user.is_authenticated

    def save_model(self, request, obj, form, change):
        """Auto-generate slug from name on first save, suffixing on collision."""
        if not obj.slug:
            base = slugify(obj.name) or 'template'
            slug = base
            i = 2
            while InvoiceTemplate.objects.filter(slug=slug).exclude(pk=obj.pk).exists():
                slug = f'{base}-{i}'
                i += 1
            obj.slug = slug
        super().save_model(request, obj, form, change)


class ClientAdmin(UserModelAdmin):
    """Admin for Client — scoped to the current user's billing contacts."""

    list_display = ('name', 'company_name', 'email', 'phone', 'country', 'gst_number', 'created_at')
    search_fields = ('name', 'company_name', 'email', 'gst_number')
    exclude = ('created_by',)


class CompanyAdmin(UserModelAdmin):
    """Admin for Company — scoped to the current user's company profiles."""

    list_display = ('name', 'country', 'tax_label', 'tax_number', 'email', 'created_at')
    search_fields = ('name', 'tax_number', 'email')
    exclude = ('created_by',)


class InvoiceItemInline(InvoiceItemInlineMixin, admin.TabularInline):
    """Inline editor for InvoiceItem rows inside the Invoice change form."""

    model = InvoiceItem

    def has_add_permission(self, request, obj=None):
        """Allow any authenticated user to add line items."""
        return True

    def has_change_permission(self, request, obj=None):
        """Allow any authenticated user to change line items."""
        return True

    def has_delete_permission(self, request, obj=None):
        """Allow any authenticated user to delete line items."""
        return True


class InvoiceAdmin(InvoiceAdminMixin, UserModelAdmin):
    """
    Admin for Invoice — credit-gated creation, user-scoped querysets,
    and FK dropdowns filtered to the current user's records.
    """

    inlines = [InvoiceItemInline]
    list_display = (
        'invoice_number', 'action_buttons', 'pay_button', 'company', 'client',
        'ship_to', 'date', 'due_date', 'currency', 'subtotal', 'tax_display',
        'total_amount', 'items_count', 'first_item', 'template', 'status',
        'sent_at', 'created_at',
    )
    # RelatedOnlyFieldListFilter scopes the company/client dropdowns to the
    # current user's own invoices — a plain FK filter would list every other
    # user's companies and clients in the sidebar.
    list_filter = (
        'status', 'currency',
        ('company', admin.RelatedOnlyFieldListFilter),
        ('client', admin.RelatedOnlyFieldListFilter),
    )
    search_fields = ('invoice_number',)
    readonly_fields = ('subtotal', 'tax_amount', 'total_amount')
    exclude = ('created_by',)

    def get_queryset(self, request):
        """Prefetch line items so the ship_to, items_count, and first_item columns avoid N+1 queries."""
        return super().get_queryset(request).prefetch_related('items')

    def get_readonly_fields(self, request, obj=None):
        """Add action_buttons to readonly_fields when editing an existing invoice."""
        fields = list(self.readonly_fields)
        if obj:
            fields.append('action_buttons')
        return fields

    @admin.display(description='Payment')
    def pay_button(self, obj):
        """Link to the online-payment hub for this invoice (Stripe-gated)."""
        if not getattr(settings, 'STRIPE_ENABLED', False):
            return '—'
        url = reverse('ip_invoice_payments', args=[obj.pk])
        return format_html('<a class="button" href="{}">Collect</a>', url)

    def _get_invoice(self, request, pk):
        """Fetch the invoice, ensuring it belongs to the current user."""
        return get_object_or_404(
            Invoice.objects.select_related('template', 'company', 'client'),
            pk=pk,
            created_by=request.user,
        )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """Scope FK dropdowns to the current user's records."""
        if db_field.name == 'company':
            kwargs['queryset'] = Company.objects.filter(created_by=request.user)
        elif db_field.name == 'client':
            kwargs['queryset'] = Client.objects.filter(created_by=request.user)
        elif db_field.name == 'template':
            kwargs['queryset'] = InvoiceTemplate.objects.filter(
                Q(created_by=request.user) | Q(created_by__isnull=True)
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        """Auto-assign created_by and atomically deduct one credit on new invoice creation."""
        if not obj.pk:
            obj.created_by = request.user
            with transaction.atomic():
                rows = UserBalance.objects.filter(
                    user=request.user, credits__gt=0,
                ).update(credits=F('credits') - 1)
                if rows == 0:
                    raise PermissionDenied('No credits remaining.')
                super().save_model(request, obj, form, change)
        else:
            super().save_model(request, obj, form, change)

    def _before_duplicate(self, request):
        """Deduct one credit before duplicating; abort with a message if none remain."""
        rows = UserBalance.objects.filter(
            user=request.user, credits__gt=0,
        ).update(credits=F('credits') - 1)
        if rows == 0:
            return 'No credits remaining.'
        return None


class InvoiceEmailLogAdmin(admin.ModelAdmin):
    """
    Read-only audit log of invoice emails.

    Scoped to the current user's own invoices; no add/change/delete — every
    row is written by the invoice "Send" action, never edited by hand.
    """

    list_display = ('invoice', 'recipient', 'result', 'message_preview', 'sent_by', 'sent_at')
    list_filter = ('success',)
    search_fields = ('invoice__invoice_number', 'recipient', 'message')
    date_hierarchy = 'sent_at'

    def get_model_perms(self, request):
        """Show in the sidebar as view-only (no Add button)."""
        return {'view': True}

    def has_module_permission(self, request):
        return request.user.is_authenticated

    def has_view_permission(self, request, obj=None):
        return request.user.is_authenticated

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        """Restrict to email logs for invoices owned by the current user."""
        return (
            super().get_queryset(request)
            .filter(invoice__created_by=request.user)
            .select_related('invoice', 'sent_by')
        )

    @admin.display(description='Result', ordering='success')
    def result(self, obj):
        """Human-readable send outcome."""
        return 'Sent' if obj.success else (f'Failed: {obj.error}' if obj.error else 'Failed')

    @admin.display(description='Message')
    def message_preview(self, obj):
        """Truncated preview of the sender's note; full text on the detail page."""
        if not obj.message:
            return '—'
        return obj.message if len(obj.message) <= 60 else obj.message[:60] + '…'


# ── Site instance and registration ───────────────────────────────────────────

user_admin_site = UserAdminSite(name='user_admin')

user_admin_site.register(InvoiceTemplate, InvoiceTemplateAdmin)
user_admin_site.register(Client, ClientAdmin)
user_admin_site.register(Company, CompanyAdmin)
user_admin_site.register(Invoice, InvoiceAdmin)
user_admin_site.register(InvoiceEmailLog, InvoiceEmailLogAdmin)
