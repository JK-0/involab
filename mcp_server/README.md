# Invoice Manager MCP Server

Connect Claude (or any MCP-compatible AI) to your Invoice Manager account. Create invoices, manage clients, update statuses — all through natural language.

---

## What You Can Do

Just talk to Claude:

> "Create an invoice for Acme Corp for 10 hours of design at $150/hr, due in 30 days"

> "List all my unpaid invoices"

> "Mark invoice INV-2026-005 as paid"

> "Add a new client — John Doe, john@acme.com, based in the US"

---

## Available Tools

| Tool | Description |
|------|-------------|
| `list_clients` | List all your clients |
| `create_client` | Add a new client |
| `list_companies` | List your company profiles |
| `create_company` | Add a new company profile |
| `list_invoices` | List invoices (optional status filter) |
| `create_invoice` | Create an invoice with line items |
| `get_invoice` | Get full invoice details |
| `update_invoice_status` | Change invoice status (draft/sent/paid/overdue/cancelled) |
| `get_invoice_pdf_url` | Get the PDF download link for an invoice |

---

## Setup

### Step 1 — Get Your API Key

1. Log in to [involab.io](https://involab.io)
2. Go to **User Dashboard → API Keys**
3. Click **Add API Key**, give it a name, and save
4. Copy the full key shown on the detail page

### Step 2 — Configure Claude Desktop

Open your Claude Desktop config file:

- **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`

Add the following inside `"mcpServers"`:

```json
{
  "mcpServers": {
    "invoice-manager": {
      "type": "sse",
      "url": "https://mcp.involab.io/sse",
      "headers": {
        "X-API-Key": "YOUR_API_KEY_HERE"
      }
    }
  }
}
```

Replace `YOUR_API_KEY_HERE` with the key you copied in Step 1.

### Step 3 — Restart Claude Desktop

Quit and reopen Claude Desktop. You should see **Invoice Manager** listed under connected tools.

---

## How Auth Works

Your API key is sent with every request via the `X-API-Key` header. The MCP server is shared (runs on Google Cloud Run), but each request is fully isolated to your account — you can only see and modify your own data.

---

## Troubleshooting

**Tools not showing in Claude Desktop**
- Make sure the JSON config is valid (no trailing commas)
- Restart Claude Desktop completely

**"401 Unauthorized" errors**
- Double-check your API key is copied correctly with no extra spaces
- Make sure the key is marked as active in your dashboard

**"404 Not Found" on invoices**
- The invoice ID must belong to your account
- Use `list_invoices` first to get valid IDs
