# InvoLab

[![CI](https://github.com/JK-0/involab/actions/workflows/ci.yml/badge.svg)](https://github.com/JK-0/involab/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab?logo=python&logoColor=white)](https://www.python.org)
[![Django 5.2](https://img.shields.io/badge/django-5.2-0c4b33?logo=django&logoColor=white)](https://www.djangoproject.com)
[![Live: involab.io](https://img.shields.io/badge/live-involab.io-2a9d4b)](https://involab.io)
[![Sponsor](https://img.shields.io/badge/%E2%99%A5-Sponsor-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/JK-0)

**Open-source invoicing for freelancers and small businesses.** Create invoices from beautiful templates, download them as PDFs, email them to clients and collect payments online.

**Hosted version:** [involab.io](https://involab.io) · **[Product manual](docs/MANUAL.md)**: architecture, flows, configuration, API · **[☁️ $0/month cloud architecture](#cloud-cost)** · **[Contributing](CONTRIBUTING.md)** · **[Security](SECURITY.md)**

---

## Contents

1. [Features](#features)
2. [Tech stack](#tech-stack)
3. [**☁️ Cloud architecture and cost**](#cloud-cost)
4. [Quick start](#quick-start)
5. [Configuration](#configuration)
6. [Project structure](#project-structure)
7. [Running tests](#running-tests)
8. [Deployment](#deployment)
9. [Support the project](#support-the-project)
10. [Security](#security)
11. [Invoice template variables](#invoice-template-variables)

---

## Features

- **Invoices from templates:** built-in templates (Classic, Minimal, Bold), plus your own HTML templates
- **PDF generation** with WeasyPrint (A4), live preview, and one-click duplicate
- **Companies and clients:** logos, VAT/GST/EIN tax fields, bank details, bill-to and ship-to
- **Automatic totals:** subtotal, tax, discount and total are calculated for you
- **Email invoices** to clients, with a send log
- **Passwordless login:** one-time codes by email
- **Credits:** each invoice created in the dashboard uses one credit; new accounts start with 10
- **Online payments:** let clients pay invoices with Stripe or PayPal
- **Credits:** buy invoice credits with Cashfree, LemonSqueezy or crypto (NOWPayments)
- **REST API** (`/api/v1/`) with per-user API keys
- **AI assistant** (optional): a chat widget that manages invoices through the project's MCP server
- **MCP server** (`mcp_server/`): use InvoLab from Claude Desktop and other MCP clients

---

## Tech stack

| Layer | Technology |
|---|---|
| Framework | Django 5.2, Python 3.13 |
| PDFs | WeasyPrint |
| Database | SQLite (development), PostgreSQL (production) |
| File storage | Local disk, or any S3-compatible store (Backblaze B2, Cloudflare R2, AWS S3) |
| Static files | WhiteNoise |
| Server | Gunicorn in Docker |
| AI assistant | OpenAI function calling + the MCP server |
| MCP server | FastMCP |

---

<a id="cloud-cost"></a>

## ☁️ Cloud architecture and cost: $0 a month

> **The hosted service, [involab.io](https://involab.io), runs entirely inside free tiers.** Infrastructure costs **$0 a month**. The only usage-based costs are optional: AI assistant tokens, and the payment gateways' own per-purchase fees.

```mermaid
flowchart LR
    U["Users, clients,<br/>AI clients, scripts"] -- HTTPS --> RUN
    subgraph GCP["Google Cloud (free tier)"]
        RUN["Cloud Run: scale to zero<br/>Django app + MCP server<br/>max 3 instances each"]
    end
    RUN --> NEON[("Neon<br/>serverless Postgres")]
    RUN --> B2[("Backblaze B2<br/>file storage")]
    RUN --> RES["Resend<br/>email"]
    RUN --> PAY["Stripe / PayPal<br/>(users' own accounts)"]
```

| Component | Service | Monthly cost |
|---|---|---|
| App and MCP containers | Google Cloud Run (2M requests, 180k vCPU-s, 360k GiB-s free) | **$0** |
| PostgreSQL | Neon Free (scale to zero after 5 min) | **$0** |
| File storage | Backblaze B2 (first 10 GB free) | **$0** |
| Email | Resend Free (3,000 a month, 100 a day) | **$0** |
| Images, HTTPS, error reporting, CI | Artifact Registry, Cloud Run domain mappings, Sentry Developer, GitHub Actions | **$0** |
| **Total infrastructure** | | **$0 + yearly domain** |

**Why it's this cheap:**
- **Scales to zero:** Cloud Run containers and the Neon database stop when there's no traffic.
- **One container does everything:** pages, API, PDFs (WeasyPrint) and static files (WhiteNoise). No separate CDN, PDF service or worker fleet.
- **Users bring their own Stripe or PayPal,** so the platform pays no payment fees.
- **Capped scale:** at most 3 instances, so spikes can't run up a bill.
- **Lean storage:** passwordless email login (no auth provider), cheap B2 storage, and only the latest container image kept.

See the full cloud diagram, a comparison with VPS, PaaS and Kubernetes hosting, free-tier capacity, and what it costs to grow, in **[the manual: Cloud architecture and cost](docs/MANUAL.md#14-cloud-architecture-and-cost-involabio)**.

---

## Quick start

**With Docker:**

```bash
git clone https://github.com/JK-0/involab.git
cd involab/app
cp .env.example .env          # defaults work for local development
docker compose up -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_templates
docker compose exec web python manage.py createsuperuser
```

Open http://localhost:8000.

**Without Docker** (Python 3.13):

```bash
cd app
# WeasyPrint system libraries (Debian/Ubuntu):
sudo apt-get install -y libpango-1.0-0 libpangoft2-1.0-0 libpangocairo-1.0-0 \
    libglib2.0-0 libcairo2 libfontconfig1 libharfbuzz0b fonts-liberation
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_templates   # built-in invoice templates
python manage.py createsuperuser
python manage.py runserver
```

With `DEBUG=true` (the default in `.env.example`) the app uses SQLite and needs no other services.

---

## Configuration

All configuration comes from environment variables. **[`app/.env.example`](app/.env.example) documents every one.** Locally, copy it to `.env`, which is git-ignored.

| Area | Main variables |
|---|---|
| Core | `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL` (required when `DEBUG=false`) |
| Site | `SITE_URL`, `SITE_NAME` |
| Email | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` |
| File storage | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL` |
| Credits | `CASHFREE_*`, `LEMONSQUEEZY_*`, `NOWPAYMENTS_*` |
| Invoice payments | `STRIPE_ENABLED`, `PAYPAL_ENABLED`, `INVOICE_PAYMENTS_FERNET_KEY`, `STRIPE_*` |
| AI assistant | `ASSISTANT_ENABLED`, `OPENAI_API_KEY`, `ASSISTANT_MODEL`, `ASSISTANT_MCP_URL` |
| Monitoring | `SENTRY_DSN`, `GA_MEASUREMENT_ID` |
| Extensions | `EXTRA_MODULES` (add-on modules, see below), `SUPERUSER_HOME_URL` (where superusers land after login) |

**Never commit real credentials.** `.env`, database files and key files are all in `.gitignore`.

---

## Project structure

```
app/                       Django app
├── core/                  Settings, URLs, module loader
├── apps/
│   ├── db/                Shared models: Company, Client, Invoice, InvoiceTemplate, …
│   ├── user_admin/        The user dashboard (/user_admin/) and email OTP login
│   ├── marketing/         Landing pages, docs, sitemap
│   ├── api_v1/            REST API and API keys
│   ├── billing/           Credit purchases (Cashfree, LemonSqueezy, crypto)
│   ├── invoice_payments/  Client invoice payments (Stripe, PayPal)
│   └── assistant/         AI assistant chat widget
├── common/                Shared invoice rendering, email and admin helpers
├── templates/             HTML templates
└── tests/                 Test suite
mcp_server/                MCP server for AI clients (FastMCP, SSE)
mcp_client/                Example MCP client
```

### Modules

Features are Django apps listed in `ENABLED_MODULES` (`core/settings.py`). Each one can provide a `conf.py` (apps, middleware, settings) and a `urls.py`, which the loader in `core/loader.py` merges automatically.

`EXTRA_MODULES` adds more modules without editing settings, as comma-separated dotted paths. Use it for add-ons and custom builds.

---

## Running tests

```bash
cd app
SECRET_KEY=test python manage.py test
```

GitHub Actions runs the suite on every push and pull request ([`ci.yml`](.github/workflows/ci.yml)). See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.

---

## Deployment

The app is a standard Django project packaged as a Docker image (`app/Dockerfile`), so it runs anywhere that runs containers: Google Cloud Run, Fly.io, Render, a VPS with Docker, and so on.

1. Build the image from `app/`.
2. Set the environment variables above. At minimum: `DEBUG=false`, `SECRET_KEY`, `ALLOWED_HOSTS` and `DATABASE_URL`.
3. Run `python manage.py migrate` and `python manage.py seed_templates` once against your database.
4. Start the container. It listens on `$PORT` (default 8080).

The MCP server (`mcp_server/`) has its own Dockerfile and runs as a separate service.

---

## Support the project

InvoLab is free and open source. If it's useful to you, you can support its development through **[GitHub Sponsors](https://github.com/sponsors/JK-0)**. Sponsorship is optional, and the code stays free for everyone.

---

## Security

Please report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md), rather than in a public issue.

---

## Invoice template variables

Templates are stored as HTML with Django template syntax. Available context variables:

### Company (`company.*`)

| Variable | Description |
|---|---|
| `company.name` | Company name |
| `company.address` | Full address |
| `company.country` | Country |
| `company.email` | Email |
| `company.mobile` | Phone |
| `company.website` | Website URL |
| `company.logo.url` | Logo image URL (check `{% if company.logo %}` first) |
| `company.tax_label` / `company.tax_number` | Primary tax ID (e.g. GST, VAT) |
| `company.tax_label_2` / `company.tax_number_2` | Secondary tax ID (e.g. PAN, ABN) |
| `company.bank_account_holder` | Bank account name |
| `company.bank_account_number` | Account number |
| `company.bank_account_type` | Account type |
| `company.bank_name` | Bank name |
| `company.bank_routing_label` / `company.bank_routing_code` | Routing code (IFSC, SWIFT, etc.) |

### Invoice (`invoice.*`)

| Variable | Description |
|---|---|
| `invoice.invoice_number` | Invoice number |
| `invoice.date` | Issue date |
| `invoice.due_date` | Due date (may be blank) |
| `invoice.currency` | Currency code (USD, INR, GBP…) |
| `invoice.get_status_display` | Status label (Draft, Sent, Paid…) |
| `invoice.subtotal` | Sum of line items |
| `invoice.tax_rate` | Tax percentage |
| `invoice.tax_amount` | Calculated tax |
| `invoice.discount_amount` | Discount applied |
| `invoice.total_amount` | Final total |
| `invoice.notes` | Payment terms / notes |
| `invoice.ship_to_name` | Shipping recipient |
| `invoice.ship_to_address` | Shipping address |
| `invoice.ship_to_country` | Shipping country |

### Client (`invoice.client.*`)

`name`, `company_name`, `email`, `phone`, `address`, `country`, `gst_number`

### Line Items (`invoice.items.all`)

```html
{% for item in invoice.items.all %}
  {{ item.description }} | {{ item.unit }} | {{ item.quantity }} | {{ item.unit_price }} | {{ item.amount }}
{% endfor %}
```
