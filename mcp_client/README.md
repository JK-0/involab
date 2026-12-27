# Invoice Manager MCP Client (OpenAI)

A minimal Python client that lets OpenAI models drive the Invoice Manager MCP server. Built on the OpenAI **Responses API**, which has first-class support for remote MCP servers — the model discovers and calls the server's tools (`list_clients`, `create_invoice`, etc.) automatically.

---

## How it works

```
  ┌─────────────┐     prompt        ┌──────────────────┐    MCP/SSE     ┌────────────────────┐
  │   client.py │ ────────────────▶ │  OpenAI Responses│ ─────────────▶ │ mcp.involab.io/sse │
  │ (this repo) │ ◀──────────────── │       API        │ ◀───────────── │   (Invoice tools)  │
  └─────────────┘   text + tool     └──────────────────┘   tool results └────────────────────┘
                    call results
```

You ship one HTTP request to OpenAI declaring the MCP server as a `tool` of type `mcp`. OpenAI connects to the server (using your `X-API-Key`), lists its tools, decides which to call, runs them, and returns the final text. Multi-turn state is preserved with `previous_response_id`.

---

## Setup

### 1. Install dependencies

```bash
cd mcp_client
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure credentials

```bash
cp .env.example .env
```

Edit `.env`:

| Variable | What it is |
|---|---|
| `OPENAI_API_KEY` | Your OpenAI key — https://platform.openai.com/api-keys |
| `INVOICE_MCP_API_KEY` | Your Invoice Manager API key — https://involab.io → Dashboard → API Keys |
| `INVOICE_MCP_URL` | MCP server URL. Default `https://mcp.involab.io/sse` |
| `OPENAI_MODEL` | Defaults to `gpt-4.1`. Must support the Responses API + MCP tools. |

> ⚠️  Never commit `.env`. The repo's `.gitignore` already excludes it.

### 3. Run it

One-shot:
```bash
python client.py "List my unpaid invoices"
```

Interactive REPL (multi-turn, remembers context via `previous_response_id`):
```bash
python client.py
```

Example session:
```
you > Add a client: John Doe, john@acme.com, US-based
assistant > Created client #42 — John Doe (john@acme.com).

you > Now create a $1,500 invoice for him for design work, due in 30 days
assistant > Invoice INV-2026-007 created for $1,500, due 2026-05-29.
```

---

## Available tools (exposed by the MCP server)

| Tool | Purpose |
|---|---|
| `list_clients` / `create_client` | Manage clients |
| `list_companies` / `create_company` | Manage your sender companies |
| `list_invoices` / `create_invoice` / `get_invoice` | Invoice CRUD |
| `update_invoice_status` | Mark draft / sent / paid / overdue / cancelled |
| `get_invoice_pdf_url` | Direct PDF download link |

Tool schemas and docstrings are defined in [`../mcp_server/server.py`](../mcp_server/server.py) and discovered automatically — no client-side wiring needed.

---

## Notes

- **Auth.** The `X-API-Key` header is forwarded by OpenAI to the MCP server on every tool call. The MCP server scopes everything to that key's account, so you only ever see your own data.
- **Approvals.** `require_approval` is set to `"never"` — every tool call runs without prompting. Switch to `"always"` (or a per-tool dict) in `client.py` if you want a confirmation step.
- **Models.** Any Responses-API-capable model with MCP tool support works (e.g. `gpt-4.1`, `gpt-4o`, `o4-mini`). Set via `OPENAI_MODEL`.
- **Cost.** Every prompt sends the full tool list and any tool results to OpenAI; for chatty sessions, costs can climb. Use a smaller model for routine queries.
- **Transport.** This server speaks SSE (`/sse` endpoint). The Responses API auto-handles SSE and streamable-HTTP transports.

---

## Troubleshooting

**`401 Unauthorized` from the MCP server**
Your `INVOICE_MCP_API_KEY` is missing, wrong, or revoked. Regenerate at https://involab.io/dashboard.

**`Tool not found` / empty tool list**
The MCP server URL is wrong or unreachable. Verify with `curl -H "X-API-Key: $INVOICE_MCP_API_KEY" https://mcp.involab.io/sse` — you should see SSE event headers.

**`This model does not support MCP tools`**
Switch `OPENAI_MODEL` to one that does (e.g. `gpt-4.1`).
