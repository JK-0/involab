"""REST API views for clients, companies, and invoices."""
import json
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.api_v1.auth import rate_limit, require_api_key
from apps.db.models import Client, Company, Invoice, InvoiceItem

_MAX_DECIMAL = Decimal('99999999.99')
_MAX_TAX_RATE = Decimal('100.00')
_PAGE_LIMIT_DEFAULT = 100
_PAGE_LIMIT_MAX = 500


def _paginate(qs, request, serialiser):
    """Return a paginated JSON envelope for a queryset."""
    try:
        limit = min(int(request.GET.get('limit', _PAGE_LIMIT_DEFAULT)), _PAGE_LIMIT_MAX)
        page_num = max(int(request.GET.get('page', 1)), 1)
    except (ValueError, TypeError):
        limit, page_num = _PAGE_LIMIT_DEFAULT, 1
    paginator = Paginator(qs, limit)
    page = paginator.get_page(page_num)
    return JsonResponse({
        'results': [serialiser(obj) for obj in page],
        'count': paginator.count,
        'page': page.number,
        'total_pages': paginator.num_pages,
    })


def _parse_json(request):
    """Parse the request body as JSON, returning (data, error_response)."""
    try:
        return json.loads(request.body), None
    except (json.JSONDecodeError, ValueError):
        return None, JsonResponse({'error': 'Invalid JSON.'}, status=400)


def _client_to_dict(c):
    """Serialise a Client instance to a plain dict."""
    return {
        'id': c.pk,
        'name': c.name,
        'company_name': c.company_name,
        'email': c.email,
        'phone': c.phone,
        'address': c.address,
        'country': c.country,
        'gst_number': c.gst_number,
        'created_at': c.created_at.isoformat(),
    }


def _company_to_dict(c):
    """Serialise a Company instance to a plain dict."""
    return {
        'id': c.pk,
        'name': c.name,
        'address': c.address,
        'email': c.email,
        'country': c.country,
        'created_at': c.created_at.isoformat(),
    }


def _invoice_to_dict(inv):
    """Serialise an Invoice instance to a plain dict."""
    return {
        'id': inv.pk,
        'invoice_number': inv.invoice_number,
        'company': inv.company_id,
        'client': inv.client_id,
        'date': str(inv.date),
        'due_date': str(inv.due_date) if inv.due_date else None,
        'currency': inv.currency,
        'status': inv.status,
        'subtotal': str(inv.subtotal),
        'tax_rate': str(inv.tax_rate),
        'tax_amount': str(inv.tax_amount),
        'discount_amount': str(inv.discount_amount),
        'total_amount': str(inv.total_amount),
        'notes': inv.notes,
        'created_at': inv.created_at.isoformat(),
        'items': [
            {
                'id': item.pk,
                'description': item.description,
                'unit': item.unit,
                'quantity': str(item.quantity),
                'unit_price': str(item.unit_price),
                'amount': str(item.amount),
            }
            for item in inv.items.all()
        ],
    }


@csrf_exempt
@require_api_key
@rate_limit()
@require_http_methods(['GET', 'POST'])
def clients(request):
    """List or create clients belonging to the authenticated user."""
    if request.method == 'GET':
        qs = Client.objects.filter(created_by=request.api_user).order_by('-created_at')
        return _paginate(qs, request, _client_to_dict)

    data, err = _parse_json(request)
    if err:
        return err
    if not data.get('name'):
        return JsonResponse({'error': 'Field "name" is required.'}, status=400)

    client = Client.objects.create(
        name=data['name'],
        company_name=data.get('company_name', ''),
        email=data.get('email', ''),
        phone=data.get('phone', ''),
        address=data.get('address', ''),
        country=data.get('country', ''),
        gst_number=data.get('gst_number', ''),
        created_by=request.api_user,
    )
    return JsonResponse(_client_to_dict(client), status=201)


@csrf_exempt
@require_api_key
@rate_limit()
@require_http_methods(['GET', 'POST'])
def companies(request):
    """List or create companies belonging to the authenticated user."""
    if request.method == 'GET':
        qs = Company.objects.filter(created_by=request.api_user).order_by('-created_at')
        return _paginate(qs, request, _company_to_dict)

    data, err = _parse_json(request)
    if err:
        return err
    if not data.get('name'):
        return JsonResponse({'error': 'Field "name" is required.'}, status=400)

    company = Company.objects.create(
        name=data['name'],
        address=data.get('address', ''),
        email=data.get('email', ''),
        country=data.get('country', ''),
        created_by=request.api_user,
    )
    return JsonResponse(_company_to_dict(company), status=201)


@csrf_exempt
@require_api_key
@rate_limit()
@require_http_methods(['GET', 'POST'])
def invoices(request):
    """List (with optional ?status= filter) or create invoices with items."""
    if request.method == 'GET':
        qs = Invoice.objects.filter(created_by=request.api_user).order_by('-created_at')
        status = request.GET.get('status')
        if status:
            qs = qs.filter(status=status)
        return _paginate(qs.prefetch_related('items'), request, _invoice_to_dict)

    data, err = _parse_json(request)
    if err:
        return err

    required = ('invoice_number', 'company', 'date')
    missing = [f for f in required if not data.get(f)]
    if missing:
        return JsonResponse(
            {'error': f'Missing required fields: {", ".join(missing)}.'},
            status=400,
        )

    try:
        company = Company.objects.get(pk=data['company'], created_by=request.api_user)
    except Company.DoesNotExist:
        return JsonResponse({'error': 'Company not found.'}, status=404)

    client = None
    if data.get('client'):
        try:
            client = Client.objects.get(pk=data['client'], created_by=request.api_user)
        except Client.DoesNotExist:
            return JsonResponse({'error': 'Client not found.'}, status=404)

    try:
        tax_rate = Decimal(str(data.get('tax_rate', 0)))
        discount_amount = Decimal(str(data.get('discount_amount', 0)))
    except InvalidOperation:
        return JsonResponse({'error': 'tax_rate and discount_amount must be valid numbers.'}, status=400)

    if not (0 <= tax_rate <= _MAX_TAX_RATE):
        return JsonResponse({'error': 'tax_rate must be between 0 and 100.'}, status=400)
    if not (0 <= discount_amount <= _MAX_DECIMAL):
        return JsonResponse({'error': 'discount_amount exceeds the maximum allowed value.'}, status=400)

    inv = Invoice.objects.create(
        invoice_number=data['invoice_number'],
        company=company,
        client=client,
        date=data['date'],
        due_date=data.get('due_date'),
        currency=data.get('currency', 'USD'),
        notes=data.get('notes', ''),
        tax_rate=tax_rate,
        discount_amount=discount_amount,
        created_by=request.api_user,
    )

    for item_data in data.get('items', []):
        try:
            quantity = Decimal(str(item_data.get('quantity', 1)))
            unit_price = Decimal(str(item_data.get('unit_price', 0)))
        except InvalidOperation:
            inv.delete()
            return JsonResponse({'error': 'Item quantity and unit_price must be valid numbers.'}, status=400)
        if quantity <= 0 or unit_price < 0 or (quantity * unit_price) > _MAX_DECIMAL:
            inv.delete()
            return JsonResponse({'error': 'Item quantity must be > 0 and line total must not exceed 99,999,999.99.'}, status=400)
        InvoiceItem.objects.create(
            invoice=inv,
            description=item_data.get('description', ''),
            unit=item_data.get('unit', ''),
            quantity=quantity,
            unit_price=unit_price,
        )

    inv.refresh_from_db()
    return JsonResponse(_invoice_to_dict(inv), status=201)


@csrf_exempt
@require_api_key
@rate_limit()
@require_http_methods(['GET'])
def invoice_detail(request, invoice_id):
    """Return a single invoice with its items."""
    try:
        inv = Invoice.objects.prefetch_related('items').get(
            pk=invoice_id, created_by=request.api_user,
        )
    except Invoice.DoesNotExist:
        return JsonResponse({'error': 'Invoice not found.'}, status=404)
    return JsonResponse(_invoice_to_dict(inv))


@csrf_exempt
@require_api_key
@rate_limit()
@require_http_methods(['PATCH'])
def invoice_status(request, invoice_id):
    """Update the status of an invoice."""
    try:
        inv = Invoice.objects.get(pk=invoice_id, created_by=request.api_user)
    except Invoice.DoesNotExist:
        return JsonResponse({'error': 'Invoice not found.'}, status=404)

    data, err = _parse_json(request)
    if err:
        return err

    new_status = data.get('status')
    valid_statuses = [c[0] for c in Invoice._meta.get_field('status').choices]
    if new_status not in valid_statuses:
        return JsonResponse(
            {'error': f'Invalid status. Choose from: {", ".join(valid_statuses)}.'},
            status=400,
        )

    inv.status = new_status
    inv.save(update_fields=['status'])
    return JsonResponse(_invoice_to_dict(inv))


@csrf_exempt
@require_api_key
@rate_limit(rate='10/m')
@require_http_methods(['GET'])
def invoice_pdf(request, invoice_id):
    """Download the invoice as a PDF file."""
    try:
        inv = Invoice.objects.select_related('company', 'client', 'template').get(
            pk=invoice_id, created_by=request.api_user,
        )
    except Invoice.DoesNotExist:
        return JsonResponse({'error': 'Invoice not found.'}, status=404)

    from common.invoice_render import render_invoice_pdf
    try:
        pdf_bytes = render_invoice_pdf(inv, base_url=request.build_absolute_uri('/'))
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{inv.invoice_number}.pdf"'
    return response
