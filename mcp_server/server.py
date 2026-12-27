# deploy: 2026-05-10 v2 (involab-io migration: AR fix)
import os
import time

import httpx
from fastmcp import FastMCP, Context
from starlette.middleware import Middleware
from starlette.responses import JSONResponse

API_BASE = os.environ.get('INVOICE_API_BASE', 'https://involab.io/api/v1')

# Error reporting — Sentry. Off unless SENTRY_DSN is set, so local runs make no
# outbound calls. Errors only (no perf tracing); PII and local variables are not
# shipped so API keys / customer data never leave. FastMCP runs on Starlette,
# which sentry-sdk auto-instruments to capture unhandled request errors.
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')
if SENTRY_DSN:
    import sentry_sdk
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=os.environ.get('SENTRY_ENVIRONMENT', 'production'),
        release=os.environ.get('SENTRY_RELEASE') or None,
        traces_sample_rate=0.0,         # errors only — no perf overhead/quota
        send_default_pii=False,         # don't ship user/IP data
        include_local_variables=False,  # don't ship API keys / business data in stack frames
    )

mcp = FastMCP(
    name='Invoice Manager',
    instructions=(
        'Manage invoices, clients, and companies for a business. '
        'You can create clients, companies, and invoices, update invoice status, '
        'and retrieve invoice details.'
    ),
)


def _extract_api_key(ctx: Context) -> str:
    """Extract API key from X-API-Key header sent by the connecting client."""
    try:
        return ctx.request_context.request.headers.get('x-api-key', '')
    except Exception:
        return ''


def _http(api_key: str) -> httpx.Client:
    return httpx.Client(
        base_url=API_BASE,
        headers={'X-API-Key': api_key},
        timeout=30,
    )


def _check(resp: httpx.Response) -> dict:
    resp.raise_for_status()
    return resp.json()


# ── SSE auth gate ─────────────────────────────────────────────────────────────
# Cloud Run bills for every second an SSE stream stays open, so anonymous
# clients that handshake and then idle on /sse keep an instance billed 24/7.
# Reject the stream up front unless X-API-Key is a valid key. Validity is
# checked against the Django API and cached so reconnects don't hit Django.

SSE_PATH = '/sse'
_KEY_CACHE_TTL = 300  # seconds
_KEY_CACHE_MAX = 1000
_key_cache: dict[str, tuple[bool, float]] = {}


async def _is_valid_key(api_key: str) -> bool | None:
    """True/False for a valid/invalid key; None if the API couldn't be reached."""
    now = time.monotonic()
    cached = _key_cache.get(api_key)
    if cached and cached[1] > now:
        return cached[0]
    try:
        async with httpx.AsyncClient(base_url=API_BASE, timeout=10) as c:
            resp = await c.get('/companies/', headers={'X-API-Key': api_key})
    except httpx.HTTPError:
        return None
    if resp.status_code == 200:
        valid = True
    elif resp.status_code in (401, 403):
        valid = False
    else:
        return None  # 429/5xx: don't cache a transient failure
    if len(_key_cache) >= _KEY_CACHE_MAX:
        _key_cache.clear()
    _key_cache[api_key] = (valid, now + _KEY_CACHE_TTL)
    return valid


class RequireAPIKeyForSSE:
    """Pure ASGI middleware (BaseHTTPMiddleware would buffer the SSE stream)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http' and scope['path'].rstrip('/') == SSE_PATH:
            headers = dict(scope['headers'])
            api_key = headers.get(b'x-api-key', b'').decode('latin-1').strip()
            if not api_key:
                resp = JSONResponse({'error': 'Missing X-API-Key header.'}, status_code=401)
                return await resp(scope, receive, send)
            valid = await _is_valid_key(api_key)
            if valid is None:
                resp = JSONResponse({'error': 'Unable to verify API key. Try again later.'}, status_code=503)
                return await resp(scope, receive, send)
            if not valid:
                resp = JSONResponse({'error': 'Invalid or inactive API key.'}, status_code=401)
                return await resp(scope, receive, send)
        await self.app(scope, receive, send)


# ── Clients ───────────────────────────────────────────────────────────────────

@mcp.tool()
def list_clients(ctx: Context) -> dict:
    """List all clients in your account."""
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.get('/clients/'))


@mcp.tool()
def create_client(
    ctx: Context,
    name: str,
    email: str = '',
    phone: str = '',
    company_name: str = '',
    address: str = '',
    country: str = '',
    gst_number: str = '',
) -> dict:
    """Create a new client.

    Args:
        name: Full name of the client or contact person (required).
        email: Client email address.
        phone: Phone number including country code.
        company_name: Company or organisation name (for B2B clients).
        address: Full billing address.
        country: Country of the client.
        gst_number: GST registration number (India only).
    """
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.post('/clients/', json={
            'name': name,
            'email': email,
            'phone': phone,
            'company_name': company_name,
            'address': address,
            'country': country,
            'gst_number': gst_number,
        }))


# ── Companies ─────────────────────────────────────────────────────────────────

@mcp.tool()
def list_companies(ctx: Context) -> dict:
    """List all your company profiles."""
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.get('/companies/'))


@mcp.tool()
def create_company(
    ctx: Context,
    name: str,
    address: str = '',
    email: str = '',
    mobile: str = '',
    website: str = '',
    country: str = '',
    tax_label: str = '',
    tax_number: str = '',
) -> dict:
    """Create a new company profile (the sender on invoices).

    Args:
        name: Legal or trading name of your company (required).
        address: Registered or operational address.
        email: Company contact or billing email.
        mobile: Contact phone number including country code.
        website: Company website URL.
        country: Country your company is based in.
        tax_label: Label for your tax ID e.g. GST, VAT, EIN.
        tax_number: Your tax registration number.
    """
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.post('/companies/', json={
            'name': name,
            'address': address,
            'email': email,
            'mobile': mobile,
            'website': website,
            'country': country,
            'tax_label': tax_label,
            'tax_number': tax_number,
        }))


# ── Invoices ──────────────────────────────────────────────────────────────────

@mcp.tool()
def list_invoices(ctx: Context, status: str = '') -> dict:
    """List all invoices, optionally filtered by status.

    Args:
        status: Filter by status — draft, sent, paid, overdue, or cancelled.
                Leave empty to list all.
    """
    with _http(_extract_api_key(ctx)) as c:
        params = {'status': status} if status else {}
        return _check(c.get('/invoices/', params=params))


@mcp.tool()
def create_invoice(
    ctx: Context,
    company_id: int,
    invoice_number: str,
    date: str,
    client_id: int = None,
    template_id: int = None,
    due_date: str = '',
    currency: str = 'USD',
    tax_rate: float = 0,
    discount_amount: float = 0,
    notes: str = '',
    items: list[dict] = None,
) -> dict:
    """Create a new invoice with line items.

    Args:
        company_id: ID of your company profile (from list_companies).
        invoice_number: Unique invoice identifier e.g. INV-2026-001.
        date: Invoice issue date in YYYY-MM-DD format.
        client_id: ID of the client being billed (from list_clients).
        template_id: ID of the invoice template to use.
        due_date: Payment due date in YYYY-MM-DD format.
        currency: Currency code e.g. USD, INR, EUR.
        tax_rate: Tax percentage e.g. 18 for 18% GST.
        discount_amount: Fixed discount amount deducted from total.
        notes: Payment terms or thank-you message printed on invoice.
        items: List of line items. Each item needs description and unit_price.
               Optional: quantity (default 1), unit (e.g. hours, pcs).
    """
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.post('/invoices/', json={
            'company_id': company_id,
            'client_id': client_id,
            'template_id': template_id,
            'invoice_number': invoice_number,
            'date': date,
            'due_date': due_date,
            'currency': currency,
            'tax_rate': tax_rate,
            'discount_amount': discount_amount,
            'notes': notes,
            'items': items or [],
        }))


@mcp.tool()
def get_invoice(ctx: Context, invoice_id: int) -> dict:
    """Get full details of an invoice including all line items.

    Args:
        invoice_id: The numeric ID of the invoice.
    """
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.get(f'/invoices/{invoice_id}/'))


@mcp.tool()
def update_invoice_status(ctx: Context, invoice_id: int, status: str) -> dict:
    """Update the status of an invoice.

    Args:
        invoice_id: The numeric ID of the invoice.
        status: New status — draft, sent, paid, overdue, or cancelled.
    """
    with _http(_extract_api_key(ctx)) as c:
        return _check(c.patch(f'/invoices/{invoice_id}/status/', json={'status': status}))


@mcp.tool()
def get_invoice_pdf_url(ctx: Context, invoice_id: int) -> dict:
    """Get the direct download URL for an invoice PDF.

    Args:
        invoice_id: The numeric ID of the invoice.
    """
    api_key = _extract_api_key(ctx)
    # Verify the caller owns this invoice before returning its URL.
    with _http(api_key) as c:
        _check(c.get(f'/invoices/{invoice_id}/'))
    return {'pdf_url': f'{API_BASE}/invoices/{invoice_id}/pdf/'}


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    mcp.run(
        transport='sse', host='0.0.0.0', port=port,
        middleware=[Middleware(RequireAPIKeyForSSE)],
    )
