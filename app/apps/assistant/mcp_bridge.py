"""MCP client bridge — Django speaks to the project's MCP server as a client.

The MCP server runs over SSE and authenticates each connection with the
``X-API-Key`` header. Django injects *the logged-in user's own* key, so the
assistant is hard-scoped to that user's data.

Each public function opens a fresh short-lived SSE session. A chat turn makes
only a handful of tool calls, so the extra handshakes are cheap and keep the
bridge fully synchronous-facing — easy to call from a Django view and easy to
mock in tests (patch ``list_tools`` / ``call_tool`` directly).
"""
import asyncio


def list_tools(mcp_url: str, api_key: str) -> list[dict]:
    """Connect to the MCP server and return its tools as OpenAI tool defs."""
    raw = asyncio.run(_alist_tools(mcp_url, api_key))
    return to_openai_tools(raw)


def call_tool(mcp_url: str, api_key: str, name: str, arguments: dict) -> dict:
    """Execute one MCP tool. Returns ``{'ok': bool, 'content': str}``."""
    return asyncio.run(_acall_tool(mcp_url, api_key, name, arguments or {}))


def to_openai_tools(raw_tools: list[dict]) -> list[dict]:
    """Convert MCP tool schemas to OpenAI Chat Completions function tools.

    MCP exposes a flat ``{name, description, inputSchema}``; OpenAI expects
    ``{type: 'function', function: {name, description, parameters}}``.
    """
    converted = []
    for tool in raw_tools:
        converted.append({
            'type': 'function',
            'function': {
                'name': tool['name'],
                'description': tool.get('description') or '',
                'parameters': tool.get('inputSchema') or tool.get('parameters') or {
                    'type': 'object', 'properties': {},
                },
            },
        })
    return converted


# ── Async internals ──────────────────────────────────────────────────────────


async def _alist_tools(mcp_url: str, api_key: str) -> list[dict]:
    """Open an SSE session, list tools, return raw MCP-shaped dicts."""
    from mcp import ClientSession
    from mcp.client.sse import sse_client

    async with sse_client(mcp_url, headers={'X-API-Key': api_key}) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()
            return [
                {
                    'name': t.name,
                    'description': t.description,
                    'inputSchema': t.inputSchema,
                }
                for t in result.tools
            ]


async def _acall_tool(mcp_url: str, api_key: str, name: str, arguments: dict) -> dict:
    """Open an SSE session and invoke a single tool."""
    from mcp import ClientSession
    from mcp.client.sse import sse_client

    async with sse_client(mcp_url, headers={'X-API-Key': api_key}) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            return {
                'ok': not bool(getattr(result, 'isError', False)),
                'content': _result_text(result),
            }


def _result_text(result) -> str:
    """Flatten an MCP CallToolResult's content blocks into a single string."""
    parts = []
    for item in getattr(result, 'content', None) or []:
        text = getattr(item, 'text', None)
        if text is not None:
            parts.append(text)
    return '\n'.join(parts) if parts else '(no output)'
