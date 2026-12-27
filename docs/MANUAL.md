# InvoLab Product Manual

A complete guide to what InvoLab is, how it works, what it's built with, and how to run, configure and extend it.

| | |
|---|---|
| **Product** | InvoLab, open-source invoicing for freelancers and small businesses |
| **Hosted service** | https://involab.io |
| **Source** | https://github.com/JK-0/involab |
| **License** | [Apache 2.0](../LICENSE) |
| **Runtime** | Python 3.13, Django 5.2 |
| **Last updated** | 27 December 2026 (cloud architecture and cost section added) |

The diagrams use [Mermaid](https://mermaid.js.org), which GitHub renders automatically.

---

## Index

1. [Product overview](#1-product-overview)
2. [User workflow](#2-user-workflow)
3. [System architecture](#3-system-architecture)
4. [Key flows](#4-key-flows)
   - 4.1 [Signing in with a one-time code](#42-signing-in-with-a-one-time-code)
   - 4.2 [Creating and sending an invoice](#43-creating-and-sending-an-invoice)
   - 4.3 [A client paying an invoice online](#44-a-client-paying-an-invoice-online)
   - 4.4 [Buying credits](#45-buying-credits)
   - 4.5 [The REST API and MCP server](#46-the-rest-api-and-mcp-server)
   - 4.6 [The AI assistant](#47-the-ai-assistant)
5. [Data model](#5-data-model)
6. [The module system](#6-the-module-system)
7. [Code structure](#7-code-structure)
8. [Configuration reference](#8-configuration-reference)
9. [REST API reference](#9-rest-api-reference)
10. [MCP server](#10-mcp-server)
11. [Tech stack and versions](#11-tech-stack-and-versions)
12. [Running locally and testing](#12-running-locally-and-testing)
13. [Deployment](#13-deployment)
14. [**Cloud architecture and cost (involab.io)**](#14-cloud-architecture-and-cost-involabio)
15. [Security and privacy](#15-security-and-privacy)
16. [Limits](#16-limits)
17. [Glossary](#17-glossary)

---

## 1. Product overview

InvoLab lets you create professional invoices in a few clicks, download them as PDFs, email them to clients, and get paid online.

### Key features

| Feature | Details |
|---|---|
| Passwordless sign-in | Enter your email, receive a 6-digit code, done. An account is created on first sign-in. |
| Companies and clients | Your business profiles (logo, tax IDs, bank details) and your clients (address, country, GST number). |
| Invoices | Line items with automatic subtotal, tax, discount and total; bill-to and ship-to; statuses (draft, sent, paid, overdue, cancelled). |
| Templates | Built-in templates (Classic, Minimal, Bold) plus your own HTML templates using Django template syntax. |
| PDF | A4 PDFs rendered with WeasyPrint, live preview, one-click duplicate. |
| Email | Send an invoice to a client with a message; every send is logged. |
| Online payments | Clients pay through a shareable pay link, using Stripe or PayPal connected to **your own** account. |
| Credits | Creating or duplicating an invoice in the dashboard uses one credit. New accounts start with 10; more can be bought with Cashfree, LemonSqueezy or crypto. |
| REST API | `/api/v1/` for clients, companies and invoices, with per-user API keys. |
| MCP server | Lets AI clients such as Claude Desktop manage your invoices. |
| AI assistant | Optional chat widget in the dashboard that uses the MCP tools, and asks before changing anything. |

### Who it's for

- **Freelancers and small businesses** who need clean invoices and online payments without a heavy accounting suite.
- **Developers** who want a readable, modular Django codebase to self-host or extend.

---

## 2. User workflow

```mermaid
flowchart TD
    A([Visit the site]) --> B[Enter email on /otp_login/]
    B --> C[Receive a 6-digit code by email]
    C --> D[Enter code → signed in to /user_admin/]
    D --> E[Add your company profile]
    E --> F[Add a client]
    F --> G["Create an invoice<br/>(uses 1 credit)"]
    G --> H{What next?}
    H -- Preview / PDF --> I[Download the PDF]
    H -- Email --> J[Send to the client]
    H -- Get paid --> K[Create a pay link]
    K --> L[Client pays with Stripe or PayPal]
    L --> M[Invoice marked paid, receipt emailed]
    G -.-> N{Out of credits?}
    N -- Yes --> O[Buy credits on /billing/]
    O --> G
```

---

## 3. System architecture

```mermaid
flowchart LR
    U["Browser<br/>(users and clients)"]
    AI["AI clients<br/>(Claude Desktop, …)"]
    S["Scripts and<br/>integrations"]

    subgraph APP["InvoLab app (Django, Gunicorn, Docker)"]
        direction TB
        MK[marketing<br/>public pages]
        UA[user_admin<br/>dashboard + OTP login]
        API[api_v1<br/>REST API]
        BI[billing<br/>credits]
        IP[invoice_payments<br/>pay links]
        AS[assistant<br/>AI chat]
        DB[(db<br/>shared models)]
    end

    MCP["MCP server<br/>(FastMCP, SSE)"]
    PG[(PostgreSQL)]
    S3[(S3-compatible<br/>file storage)]
    SMTP[Email SMTP]
    PAY["Stripe / PayPal<br/>(user's own accounts)"]
    CR["Cashfree / LemonSqueezy /<br/>NOWPayments"]
    OAI[OpenAI]

    U --> MK & UA & IP
    S --> API
    AI --> MCP --> API
    UA --> AS --> OAI
    AS --> MCP
    UA & API & BI & IP & AS --> DB --> PG
    UA --> S3
    UA & IP --> SMTP
    IP --> PAY
    BI --> CR
```

| Component | Responsibility |
|---|---|
| `marketing` | Landing page, how-to, docs, FAQ, privacy, security and terms pages, sitemap, `robots.txt`, `ads.txt` |
| `user_admin` | The dashboard at `/user_admin/` (a Django `AdminSite` scoped to each user) and email OTP sign-in |
| `db` | Shared models: companies, clients, invoices, templates, credits, OTP codes, email log |
| `api_v1` | JSON API authenticated by `X-API-Key` |
| `billing` | Buying credits through Cashfree (INR), LemonSqueezy (USD) and NOWPayments (crypto) |
| `invoice_payments` | Pay links and checkout with each user's own Stripe or PayPal account; webhooks; receipts |
| `assistant` | Optional chat widget that runs an OpenAI tool-calling loop against the MCP server |
| `mcp_server/` | A separate service exposing the API as MCP tools |

---

## 4. Key flows

### 4.1 Signing in with a one-time code

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser
    participant A as InvoLab
    participant E as Email
    U->>B: Enter email on /otp_login/
    B->>A: POST email
    A->>A: Rate limit: 5 requests per 10 min (IP + email)
    A->>A: Get or create the user (new users get 10 credits)
    A->>A: Create a 6-digit OTPToken (valid 10 min)
    A->>E: Send the code
    A-->>B: Redirect to /otp_login/verify/
    U->>B: Enter code
    B->>A: POST code
    A->>A: Max 10 attempts per 10 min, code must be unused and unexpired
    A-->>B: Signed in → /user_admin/ (superusers → SUPERUSER_HOME_URL)
```

### 4.2 Creating and sending an invoice

```mermaid
sequenceDiagram
    actor U as User
    participant D as Dashboard
    participant DB as Database
    participant P as WeasyPrint
    participant E as Email
    U->>D: New invoice (company, client, template, items)
    D->>DB: In one transaction: credits − 1 (fails if 0), save invoice
    D->>DB: Each item saves → recalculate subtotal, tax, discount, total
    U->>D: Preview or download PDF
    D->>P: Render the template's HTML with the invoice
    P-->>U: A4 PDF
    U->>D: Send by email (recipient, message)
    D->>E: Email with the PDF attached
    D->>DB: InvoiceEmailLog row, sent_at set, a draft becomes sent
```

Duplicating an invoice also uses one credit. Invoices created through the REST API or MCP server don't use credits.

### 4.3 A client paying an invoice online

```mermaid
sequenceDiagram
    actor U as Invoice owner
    actor C as Client
    participant A as InvoLab
    participant G as Stripe / PayPal (owner's account)
    U->>A: Connect a gateway on /u/payments/gateways/
    Note over A: Credentials are encrypted at rest (Fernet)
    U->>A: Create a pay link for an invoice
    A-->>U: https://…/pay/<token>/
    U->>C: Share the link
    C->>A: Open the pay page
    C->>G: Pay through checkout
    G-->>A: Webhook (signature verified)
    A->>A: InvoicePayment saved, invoice → paid
    A->>C: Payment receipt by email
```

Each user connects **their own** gateway account, so money goes straight to them. Stripe can connect through OAuth (Stripe Connect); PayPal uses the merchant's own API credentials.

### 4.4 Buying credits

```mermaid
flowchart LR
    A[/billing/] --> B{Gateway}
    B -- "Cashfree (INR)" --> C[Create order → hosted checkout → return URL verifies → credits added]
    B -- "LemonSqueezy (USD)" --> D[Create checkout → return URL verifies → credits added]
    B -- "NOWPayments (crypto)" --> E[Create payment → pay to address within 60 min → status check → credits added]
```

Each gateway records its payments (`CFPaymentRecord`, `LSPaymentRecord`, `CryptoPayment`) so a payment can't add credits twice. Every gateway also has a **recover** page to claim credits for a payment whose return step didn't complete. Gateways are switched on with `CF_ENABLED`, `LS_ENABLED` and `CRYPTO_ENABLED`.

### 4.5 The REST API and MCP server

```mermaid
sequenceDiagram
    participant C as AI client
    participant M as MCP server
    participant A as InvoLab API
    C->>M: Connect to /sse with X-API-Key
    M->>A: Validate key
    alt invalid
        M-->>C: 401
    else valid
        C->>M: Call a tool, e.g. create_invoice
        M->>A: POST /api/v1/invoices/ (X-API-Key)
        A-->>M: JSON
        M-->>C: Tool result
    end
```

Users create API keys in the dashboard. A key gives full read and write access to that user's data.

### 4.6 The AI assistant

```mermaid
sequenceDiagram
    actor U as User
    participant W as Chat widget
    participant A as assistant app
    participant O as OpenAI
    participant M as MCP server
    U->>W: "Create an invoice for Acme for 3 hours of design"
    W->>A: POST /u/assistant/chat/
    loop up to ASSISTANT_MAX_ITERATIONS
        A->>O: Messages + MCP tools
        O-->>A: Tool call
        alt read-only tool
            A->>M: Call tool
            M-->>A: Result
        else write tool
            A-->>W: Confirmation card ("Create invoice …?")
            U->>W: Confirm or cancel
            W->>A: POST /u/assistant/confirm/
            A->>M: Call tool (only if confirmed)
        end
    end
    A-->>W: Final answer
```

Conversations, messages (with token counts) and tool calls are stored per user. The widget only appears when `ASSISTANT_ENABLED=true`.

---

## 5. Data model

```mermaid
erDiagram
    USER ||--|| USER_BALANCE : has
    USER ||--o{ COMPANY : owns
    USER ||--o{ CLIENT : owns
    USER ||--o{ INVOICE : owns
    USER ||--o{ INVOICE_TEMPLATE : "creates (custom)"
    USER ||--o{ API_KEY : has
    USER ||--o{ OTP_TOKEN : receives
    USER ||--o{ PAYMENT_GATEWAY_CONFIG : connects
    COMPANY ||--o{ INVOICE : issues
    CLIENT ||--o{ INVOICE : receives
    INVOICE_TEMPLATE ||--o{ INVOICE : renders
    INVOICE ||--o{ INVOICE_ITEM : contains
    INVOICE ||--o{ INVOICE_EMAIL_LOG : "sent as"
    INVOICE ||--o{ INVOICE_PAY_LINK : "shared via"
    INVOICE ||--o{ INVOICE_PAYMENT : "paid by"
    PAYMENT_GATEWAY_CONFIG ||--o{ INVOICE_PAYMENT : processes
    USER ||--o{ ASSISTANT_CONVERSATION : chats
    ASSISTANT_CONVERSATION ||--o{ ASSISTANT_MESSAGE : contains
    ASSISTANT_CONVERSATION ||--o{ ASSISTANT_TOOL_CALL : logs

    USER_BALANCE { int credits }
    INVOICE {
        string invoice_number
        date date
        date due_date
        string currency
        string status
        decimal subtotal
        decimal tax_amount
        decimal total_amount
    }
    INVOICE_ITEM {
        string description
        decimal quantity
        decimal unit_price
        decimal amount
    }
    PAYMENT_GATEWAY_CONFIG {
        string provider
        string mode
        binary encrypted_credentials
    }
```

| App | Models |
|---|---|
| `db` | `Company`, `Client`, `Invoice`, `InvoiceItem`, `InvoiceTemplate`, `UserBalance`, `OTPToken`, `InvoiceEmailLog` |
| `api_v1` | `APIKey` |
| `billing` | `CFPaymentRecord`, `LSPaymentRecord`, `CryptoPayment` |
| `invoice_payments` | `PaymentGatewayConfig`, `InvoicePayLink`, `InvoicePayment` |
| `assistant` | `AssistantConversation`, `AssistantMessage`, `AssistantToolCall` |

Templates with no `created_by` are global (the built-in ones); others belong to the user who created them.

---

## 6. The module system

Features are Django apps listed in `ENABLED_MODULES` in `app/core/settings.py`. At startup, `app/core/loader.py` reads each module's optional files:

```mermaid
flowchart LR
    A["ENABLED_MODULES<br/>(+ EXTRA_MODULES)"] --> B[core/loader.py]
    B --> C["&lt;module&gt;/conf.py<br/>INSTALLED_APPS, MIDDLEWARE,<br/>AUTHENTICATION_BACKENDS, MODULE_SETTINGS"]
    B --> D["&lt;module&gt;/urls.py<br/>urlpatterns + URL_PREFIX"]
    C --> E[Merged into Django settings<br/>duplicates removed]
    D --> F[Mounted in core/urls.py]
```

- **To disable a feature,** remove it from `ENABLED_MODULES`.
- **To add a module without editing settings,** set `EXTRA_MODULES`, comma-separated. Extra modules load right after `apps.db`, so their URLs take precedence over the catch-all marketing routes.
- **To build a new module,** create an app under `app/apps/` with a `conf.py` and a `urls.py` (both optional), and add it to `ENABLED_MODULES`.

---

## 7. Code structure

```
involab/
├── app/                          Django application
│   ├── core/                     settings.py, urls.py, loader.py, wsgi.py
│   ├── apps/
│   │   ├── db/                   Shared models, auth backend, seed commands
│   │   ├── user_admin/           Dashboard (UserAdminSite) and OTP login
│   │   ├── marketing/            Public pages, sitemap, robots.txt
│   │   ├── api_v1/               REST API, API keys, rate limiting
│   │   ├── billing/              cashfree/, lemonsqueezy/, crypto/
│   │   ├── invoice_payments/     stripe/, paypal/, pay links, receipts
│   │   └── assistant/            AI chat (llm.py, mcp_bridge.py)
│   ├── common/                   invoice_render.py, invoice_email.py, admin_mixins.py
│   ├── templates/                HTML templates
│   ├── tests/                    Test suite
│   ├── Dockerfile, entrypoint.sh, docker-compose.yml
│   ├── requirements.txt
│   └── .env.example              Every configuration variable, documented
├── mcp_server/                   MCP server (server.py, Dockerfile)
├── mcp_client/                   Example MCP client
├── docs/MANUAL.md                This manual
└── .github/workflows/ci.yml      Tests on every push and pull request
```

Management commands:

| Command | What it does |
|---|---|
| `python manage.py seed_templates` | Creates or updates the built-in invoice templates |
| `python manage.py seed_dummy_data [email]` | Adds sample companies, clients and invoices for a user |

---

## 8. Configuration reference

Everything is configured with environment variables. [`app/.env.example`](../app/.env.example) documents each one; copy it to `app/.env` for local development. `.env` is git-ignored.

| Group | Variable | Default | Purpose |
|---|---|---|---|
| Core | `SECRET_KEY` | dev-only key when `DEBUG=true` | Django secret key. **Required in production.** |
| | `DEBUG` | `true` | `true` uses SQLite and local files |
| | `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names |
| | `DATABASE_URL` | — | PostgreSQL URL. **Required when `DEBUG=false`.** |
| | `EXTRA_MODULES` | — | Extra modules to load (see [section 6](#6-the-module-system)) |
| | `SUPERUSER_HOME_URL` | `/user_admin/` | Where superusers land after sign-in |
| Site | `SITE_URL`, `SITE_NAME`, `SITE_DESCRIPTION`, `SUPPORT_EMAIL` | involab.io values | Used in pages, emails and SEO tags |
| HTTPS | `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | `true` in production | Set to `false` only for local HTTP |
| Email | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Gmail in debug, Resend in production | SMTP for codes, invoices and receipts |
| Storage | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_S3_REGION_NAME`, `AWS_S3_CUSTOM_DOMAIN`, `AWS_QUERYSTRING_AUTH` | local disk | Any S3-compatible store for logos and uploads |
| Credits | `CF_ENABLED`, `LS_ENABLED`, `CRYPTO_ENABLED` | on, off, on | Which credit gateways are offered |
| | `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY`, `CASHFREE_ENV`, `CF_CREDITS_PER_PACK`, `CF_PRICE_INR` | — | Cashfree |
| | `LEMONSQUEEZY_API_KEY`, `LEMONSQUEEZY_STORE_ID`, `LEMONSQUEEZY_VARIANT_ID`, `LS_CREDITS_PER_PACK` | — | LemonSqueezy |
| | `NOWPAYMENTS_API_KEY`, `NOWPAYMENTS_ENV`, `CRYPTO_PRICE_USD`, `CRYPTO_CREDITS_PER_PACK` | — | NOWPayments |
| Invoice payments | `STRIPE_ENABLED`, `PAYPAL_ENABLED` | `false` | Offer each gateway to users |
| | `INVOICE_PAYMENTS_FERNET_KEY` | — | Encrypts stored gateway credentials. **Required when either gateway is on. Don't change it once credentials are stored.** |
| | `STRIPE_CONNECT_CLIENT_ID`, `STRIPE_PLATFORM_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | — | Stripe Connect (OAuth) and webhook verification |
| AI assistant | `ASSISTANT_ENABLED`, `OPENAI_API_KEY`, `ASSISTANT_MODEL`, `ASSISTANT_MCP_URL`, `ASSISTANT_MAX_ITERATIONS` | off, —, `gpt-4.1-nano`, —, `8` | The chat widget |
| Monitoring | `SENTRY_DSN`, `SENTRY_ENVIRONMENT`, `SENTRY_RELEASE` | off | Error reporting (errors only, no personal data) |
| Analytics | `GA_MEASUREMENT_ID`, `ADSENSE_PUBLISHER_ID` | off | Google Analytics and AdSense |

The MCP server uses `INVOICE_API_BASE` (the app's `/api/v1` URL), plus the optional `SENTRY_DSN` and `SENTRY_ENVIRONMENT`.

---

## 9. REST API reference

Base URL: `https://<your-host>/api/v1/`. Send the key in the `X-API-Key` header with every request.

| Method | Path | Description | Rate limit |
|---|---|---|---|
| GET, POST | `clients/` | List or create clients | 100/min per key |
| GET, POST | `companies/` | List or create companies | 100/min |
| GET, POST | `invoices/` | List or create invoices (with items) | 100/min |
| GET | `invoices/<id>/` | Invoice details | 100/min |
| PATCH | `invoices/<id>/status/` | Change status | 100/min |
| GET | `invoices/<id>/pdf/` | Download the PDF | 10/min |

| Status | Meaning |
|---|---|
| 401 | Missing or invalid `X-API-Key` |
| 400 | Invalid input (the JSON body explains why) |
| 404 | Not found, or belongs to another user |
| 429 | Rate limit exceeded |

Full request and response examples are on the site's `/docs/` page.

---

## 10. MCP server

`mcp_server/server.py` is a [FastMCP](https://gofastmcp.com) server using the SSE transport. It forwards each tool call to the REST API with the caller's `X-API-Key`, and rejects connections without a valid key.

| Tool | API call |
|---|---|
| `list_clients`, `create_client` | `GET`, `POST /clients/` |
| `list_companies`, `create_company` | `GET`, `POST /companies/` |
| `list_invoices` (optional status filter), `create_invoice` | `GET`, `POST /invoices/` |
| `get_invoice` | `GET /invoices/<id>/` |
| `update_invoice_status` | `PATCH /invoices/<id>/status/` |
| `get_invoice_pdf_url` | PDF link for `/invoices/<id>/pdf/` |

[`mcp_server/claude_desktop_config.json`](../mcp_server/claude_desktop_config.json) is an example Claude Desktop configuration, and `mcp_client/` is a small example client. The site's `/docs/mcp/` page has setup steps.

---

## 11. Tech stack and versions

Versions are the ranges declared in `requirements.txt`; Docker builds install the newest release in each range.

### Application (`app/requirements.txt`)

| Package | Version | Role |
|---|---|---|
| Python | 3.13 (`python:3.13-slim` image) | Runtime |
| Django | ≥ 5.2, < 6.0 | Web framework |
| WeasyPrint | ≥ 62.0 | HTML to PDF |
| Gunicorn | ≥ 22.0 | Production server |
| WhiteNoise (brotli) | ≥ 6.12 | Static files |
| dj-database-url | ≥ 3.1 | `DATABASE_URL` parsing |
| psycopg2-binary | ≥ 2.9 | PostgreSQL driver |
| django-storages (s3), boto3 | ≥ 1.14, ≥ 1.24 | S3-compatible file storage |
| Pillow | ≥ 10.0 | Logo images |
| django-ratelimit | ≥ 4.0 | API and login rate limits |
| python-dotenv | ≥ 0.19 | Loads `.env` |
| requests | ≥ 2.31 | Gateway API calls |
| stripe | ≥ 8, < 11 | Stripe SDK |
| cryptography | ≥ 42 | Fernet encryption of gateway credentials |
| openai | ≥ 1.40 | AI assistant |
| mcp | ≥ 1.0 | MCP client for the assistant |
| sentry-sdk (django) | ≥ 2.0, < 3 | Error reporting |

### MCP server (`mcp_server/requirements.txt`)

| Package | Version |
|---|---|
| fastmcp | 3.2.4 |
| httpx | 0.28.1 |
| sentry-sdk | ≥ 2.0, < 3 |

### System libraries (in the Dockerfile)

Pango, Cairo, HarfBuzz, fontconfig, GLib and Liberation fonts, which WeasyPrint needs.

### Tooling

| Tool | Role |
|---|---|
| Docker, Docker Compose | Build and local runs |
| GitHub Actions | `ci.yml`: Django checks and tests on Python 3.13 |

---

## 12. Running locally and testing

```mermaid
flowchart LR
    A["cp .env.example .env"] --> B{Docker?}
    B -- Yes --> C["docker compose up<br/>docker compose exec web python manage.py migrate"]
    B -- No --> D["pip install -r requirements.txt<br/>python manage.py migrate"]
    C & D --> E["python manage.py seed_templates"]
    E --> F["http://localhost:8000"]
```

With `DEBUG=true`, the app uses SQLite and local files, so it needs no database server or cloud services. Without SMTP settings, sign-in codes can't be emailed; run `python manage.py createsuperuser`, or set Gmail SMTP details in `.env`.

**Tests:**

```bash
cd app
SECRET_KEY=test python manage.py test
```

The suite covers every module, and CI runs it on every push and pull request.

---

## 13. Deployment

InvoLab is a standard Django app in a Docker image, so it runs anywhere that runs containers.

```mermaid
flowchart LR
    A[docker build app/] --> B[Push image to a registry]
    B --> C["Run the container<br/>listens on $PORT (default 8080)"]
    C --> D[(PostgreSQL)]
    C --> E[(S3-compatible storage)]
    C --> F[SMTP]
    G[docker build mcp_server/] --> H["Run the MCP server<br/>INVOICE_API_BASE = https://your-host/api/v1"]
```

1. **Database:** create a PostgreSQL database and set `DATABASE_URL`.
2. **Required settings:** set `DEBUG=false`, `SECRET_KEY`, `ALLOWED_HOSTS` and `SITE_URL`, plus SMTP and any optional features.
3. **Migrate and seed:** run `python manage.py migrate` and `python manage.py seed_templates` once, for example as a one-off container.
4. **Start the container.** Static files are collected at build time and served by WhiteNoise.
5. **Optional MCP server:** deploy `mcp_server/` as a second container.

**Webhooks:** if Stripe or PayPal is enabled, point their webhooks at `https://<host>/stripe/webhook/` and `https://<host>/paypal/webhook/`.

**Keep secrets out of git.** Use your platform's secret store or environment settings.

---

## 14. Cloud architecture and cost (involab.io)

> **The hosted service at involab.io runs inside free tiers, so infrastructure costs $0 a month.** The only usage-based costs are optional: OpenAI tokens when the AI assistant is used, and the gateways' own per-transaction fees when someone buys credits. Plus the yearly domain.

### 14.1 Cloud architecture

```mermaid
flowchart TB
    subgraph USERS["Who uses it"]
        U["Users<br/>(browser)"]
        C["Their clients<br/>(pay links)"]
        AIC["AI clients<br/>(Claude Desktop, …)"]
        DEV["Scripts<br/>(REST API)"]
    end

    subgraph GCP["Google Cloud: us-central1, free tier"]
        direction TB
        DM1["Domain mapping<br/>involab.io (managed HTTPS)"]
        DM2["Domain mapping<br/>mcp.involab.io"]
        subgraph RUN["Cloud Run: scale to zero"]
            APP["invoice-m<br/>Django + Gunicorn + WeasyPrint<br/>WhiteNoise static files<br/>1 vCPU · 512 MiB · max 3 instances"]
            MCPS["invoice-m-mcp<br/>FastMCP (SSE)<br/>max 3 instances"]
        end
        AR[("Artifact Registry<br/>container images<br/>cleanup: keep latest only")]
    end

    subgraph DATA["Managed data services (free tiers)"]
        NEON[("Neon<br/>serverless PostgreSQL<br/>scale to zero")]
        B2[("Backblaze B2<br/>logos and uploads<br/>S3-compatible")]
    end

    subgraph EXT["External services"]
        RES["Resend<br/>email (codes, invoices, receipts)"]
        SEN["Sentry<br/>error reporting"]
        OAI["OpenAI<br/>AI assistant"]
        GW1["Cashfree · NOWPayments<br/>credit purchases"]
        GW2["Stripe · PayPal<br/>each user's own account"]
    end

    GH["GitHub<br/>public repo + CI tests (free)"]

    U & C & DEV --> DM1 --> APP
    AIC --> DM2 --> MCPS -- "REST API" --> APP
    APP --> NEON & B2 & RES & SEN
    APP --> OAI
    APP -. "assistant tools" .-> MCPS
    APP --> GW1 & GW2
    MCPS --> SEN
    AR -. "images" .-> RUN
    GH -. "source" .-> AR
```

Cloud Run starts containers only while requests are coming in, and shuts them down when traffic stops. The database (Neon) also suspends itself after 5 idle minutes. **When nobody is using InvoLab, almost nothing is running.**

### 14.2 What it costs each month

| Component | Provider and plan | Free allowance | Monthly cost |
|---|---|---|---|
| App and MCP containers | Google Cloud Run, request-based billing | 2 million requests, 180,000 vCPU-seconds, 360,000 GiB-seconds, 1 GiB egress (North America), per billing account | **$0** |
| Container images | Artifact Registry | 0.5 GB storage (only the latest image of each service is kept, about 0.2 GB) | **$0** |
| HTTPS certificates and domain mapping | Cloud Run domain mappings | Included | **$0** |
| PostgreSQL | Neon Free | 100 CU-hours and 1 GB storage per project; scale to zero after 5 min | **$0** |
| File storage | Backblaze B2 | First 10 GB free; free egress up to 3× stored data | **$0** |
| Email | Resend Free | 3,000 emails a month, **100 a day** | **$0** |
| Error reporting | Sentry Developer | 5,000 errors a month | **$0** |
| Source code and CI | GitHub, public repo | Unlimited standard Actions minutes | **$0** |
| Client invoice payments | Stripe / PayPal | Each user's **own** account, so the platform pays nothing | **$0** |
| Credit purchases | Cashfree, NOWPayments | No monthly fee; the gateway takes its fee per purchase | Per transaction only |
| AI assistant | OpenAI (`gpt-4.1-nano` by default) | Pay per token, only when used | Usage-based, small |
| Domain `involab.io` | Registrar | Yearly registration | Yearly |
| **Total infrastructure** | | | **$0 a month** |

### 14.3 Why this design is cost-effective

| Design choice | What it saves |
|---|---|
| **Serverless containers that scale to zero** (Cloud Run, no minimum instances) | No always-on server. Cost is only for the seconds spent handling requests, and those are covered by the free tier. |
| **One container does everything** | Pages, dashboard, API, PDF generation (WeasyPrint) and static files (WhiteNoise) all run in one service. No separate PDF API, CDN, worker fleet or load balancer. |
| **Capped scale** (max 3 instances) | Traffic spikes or abuse can't multiply costs without limit |
| **Serverless PostgreSQL** (Neon) | Suspends after 5 idle minutes and wakes on the next query. No fixed-price database instance. |
| **Cheap object storage** (Backblaze B2) | 10 GB free, then about $6.95 per TB a month, with free egress up to 3× stored data |
| **Passwordless email login** | No paid authentication provider; the codes go out through the same free email plan |
| **Users bring their own Stripe or PayPal** | Payments go straight to the user. No platform payment fees, and no payment data held by InvoLab. |
| **Credits for invoices** | Revenue from credits can cover the usage-based costs (AI tokens, gateway fees) |
| **Image cleanup policy** | Artifact Registry keeps only the latest image, staying under its free 0.5 GB |
| **Errors-only monitoring** | Sentry sends errors only, with no performance tracing, so it stays inside the free quota |
| **Free CI** | The public repo gets unlimited GitHub Actions minutes for tests |

### 14.4 Compared with other ways to host it

Rough monthly cost for a Django app with a database and file storage, at small-business traffic:

| Architecture | Monthly cost | Trade-offs |
|---|---|---|
| **Cloud Run + Neon + B2 (this)** | **$0** (within free tiers) | Scales to zero and up automatically; managed HTTPS; nothing to patch |
| Single VPS running app + Postgres | About $5–20 | Always on; you manage the OS, backups, TLS and security updates |
| Classic PaaS (app dyno + managed Postgres) | About $10–30+ | Simple, but you pay for always-on instances and a fixed-size database |
| Kubernetes (managed) | $70+ | Far more than this app needs |
| VM + managed Cloud SQL | $10+ for the database alone | A fixed-price database instance runs even when idle |

### 14.5 What the free tiers can handle

| Limit | Free amount | What it means |
|---|---|---|
| Cloud Run requests | 2 million a month | ≈ 65,000 requests a day |
| Cloud Run memory | 360,000 GiB-seconds | At 512 MiB, ≈ 200 hours of busy instance time a month, with many requests sharing each instance |
| Neon compute | 100 CU-hours per project | Hundreds of hours of active database time, because it suspends when idle |
| Neon storage | 1 GB | Hundreds of thousands of invoices (text rows); logos live in B2 |
| B2 storage | 10 GB | Thousands of company logos and uploads |
| **Resend** | **100 emails a day** | **The first limit to hit:** about 100 sign-in codes, invoice emails and receipts a day in total |

### 14.6 If it grows

| When you outgrow… | Next step | Cost |
|---|---|---|
| Resend's 100 emails a day | Resend Pro | $20 a month for 50,000 emails |
| Cloud Run's free tier | Pay per use automatically; still billed only while handling requests | Grows with traffic |
| Neon Free | Neon Launch (pay as you go, no minimum) | $0.106 per CU-hour, $0.35 per GB-month |
| B2's 10 GB | Pay as you go | About $6.95 per TB a month |
| Sentry's 5,000 errors | Sentry Team | $29 a month |

None of these need code changes, only configuration.

*Prices and free allowances are from each provider's pricing page as of December 2026, and can change. Google's free tier is per billing account and applies in its listed regions, including us-central1.*

---

## 15. Security and privacy

| Topic | How InvoLab handles it |
|---|---|
| Sign-in | Email one-time codes: 6 digits, valid 10 minutes, single use, rate-limited |
| Data isolation | Every dashboard query and API call is scoped to the signed-in user or API key owner |
| API keys | Per user, can be deactivated; only the last 8 characters are shown in lists |
| Gateway credentials | Encrypted at rest with Fernet (`INVOICE_PAYMENTS_FERNET_KEY`) |
| Webhooks | Stripe and PayPal webhook signatures are verified |
| Credits | Deducted atomically in the same transaction as the invoice, so they can't go negative |
| Transport | HTTPS redirect and secure cookies in production |
| Error reporting | Sentry is optional; no personal data, local variables or performance traces are sent |
| Secrets | Only environment variables; `.env` and key files are git-ignored |

To report a vulnerability, see [SECURITY.md](../SECURITY.md).

---

## 16. Limits

| Limit | Value |
|---|---|
| Starting credits | 10 per new account |
| Credit cost | 1 per invoice created or duplicated in the dashboard |
| Sign-in code requests | 5 per 10 minutes per IP and email |
| Sign-in code attempts | 10 per 10 minutes |
| Sign-in code lifetime | 10 minutes |
| API rate limit | 100 requests per minute per key (PDF: 10 per minute) |
| Crypto payment window | 60 minutes |
| Assistant tool loop | `ASSISTANT_MAX_ITERATIONS` (default 8) |

---

## 17. Glossary

| Term | Meaning |
|---|---|
| **Credit** | One invoice creation or duplication in the dashboard |
| **Dashboard** | The signed-in area at `/user_admin/` |
| **Fernet** | Symmetric encryption from the `cryptography` package, used for stored gateway credentials |
| **MCP** | Model Context Protocol: a standard way for AI clients to call tools |
| **Module** | A Django app plugged in through `ENABLED_MODULES` or `EXTRA_MODULES` |
| **OTP** | One-time password: the 6-digit sign-in code |
| **Pay link** | A tokenized public URL where a client pays an invoice |
| **SSE** | Server-Sent Events: the transport the MCP server uses |
| **WeasyPrint** | The library that turns invoice HTML into PDF |
