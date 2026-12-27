"""
OpenAI MCP client for the Invoice Manager MCP server.

Uses OpenAI's Responses API, which has native support for remote MCP servers.
The model can call tools on the MCP server (list_clients, create_invoice, etc.)
without us having to bridge function-calling manually.

Usage:
    python client.py "List my unpaid invoices"
    python client.py            # interactive REPL
"""

import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
INVOICE_MCP_API_KEY = os.environ.get('INVOICE_MCP_API_KEY')
INVOICE_MCP_URL = os.environ.get('INVOICE_MCP_URL', 'https://mcp.involab.io/sse')
OPENAI_MODEL = os.environ.get('OPENAI_MODEL', 'gpt-4.1')

if not OPENAI_API_KEY:
    sys.exit('OPENAI_API_KEY is not set. Copy .env.example to .env and fill it in.')
if not INVOICE_MCP_API_KEY:
    sys.exit('INVOICE_MCP_API_KEY is not set. Copy .env.example to .env and fill it in.')

client = OpenAI(api_key=OPENAI_API_KEY)

MCP_TOOL = {
    'type': 'mcp',
    'server_label': 'invoice-manager',
    'server_url': INVOICE_MCP_URL,
    'headers': {'X-API-Key': INVOICE_MCP_API_KEY},
    'require_approval': 'never',
}

SYSTEM = (
    'You are an assistant for the Invoice Manager MCP server. '
    'Use the connected tools to help the user manage clients, companies, '
    'and invoices. Confirm before destructive actions.'
)


def ask(prompt: str, previous_response_id: str | None = None) -> tuple[str, str]:
    """Send one prompt and return (assistant_text, response_id)."""
    response = client.responses.create(
        model=OPENAI_MODEL,
        tools=[MCP_TOOL],
        instructions=SYSTEM,
        input=prompt,
        previous_response_id=previous_response_id,
    )
    return response.output_text, response.id


def repl() -> None:
    print(f'Invoice Manager MCP client — model={OPENAI_MODEL}')
    print(f'Connected to {INVOICE_MCP_URL}')
    print('Type your request, or Ctrl-D / "exit" to quit.\n')
    last_id: str | None = None
    while True:
        try:
            prompt = input('you > ').strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not prompt:
            continue
        if prompt.lower() in {'exit', 'quit'}:
            return
        try:
            text, last_id = ask(prompt, previous_response_id=last_id)
        except Exception as e:
            print(f'error: {e}\n')
            continue
        print(f'\nassistant > {text}\n')


def main() -> None:
    if len(sys.argv) > 1:
        prompt = ' '.join(sys.argv[1:])
        text, _ = ask(prompt)
        print(text)
    else:
        repl()


if __name__ == '__main__':
    main()
