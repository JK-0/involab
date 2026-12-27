"""assistant module settings — AI chat assistant feature flag and LLM config.

The assistant drives the OpenAI Chat Completions function-calling loop while
Django stays the MCP client. All values are read from the environment; the
feature stays dormant (routes 404, widget hidden) until ASSISTANT_ENABLED is on.
"""
import os

INSTALLED_APPS = ['apps.assistant']


def _flag(name: str, default: bool) -> bool:
    """Read a boolean env var. Truthy values: 1, true, yes, on (case-insensitive)."""
    return os.environ.get(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


def _int(name: str, default: int) -> int:
    """Read an integer env var, falling back to the default on a bad value."""
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


MODULE_SETTINGS = {
    # Feature flag — disabled → routes stay registered but 404, widget hidden.
    'ASSISTANT_ENABLED': _flag('ASSISTANT_ENABLED', False),

    # Platform's OpenAI key — server-side only, REQUIRED when the flag is on.
    'OPENAI_API_KEY': os.environ.get('OPENAI_API_KEY', ''),

    # Model — a small, fast model keeps cost/latency low; override for quality.
    'ASSISTANT_MODEL': os.environ.get('ASSISTANT_MODEL', 'gpt-4.1-nano'),

    # The project's MCP server SSE endpoint.
    'ASSISTANT_MCP_URL': os.environ.get('ASSISTANT_MCP_URL', 'https://mcp.involab.io/sse'),

    # Tool-loop safety cap — bounds cost and stops runaway loops.
    'ASSISTANT_MAX_ITERATIONS': _int('ASSISTANT_MAX_ITERATIONS', 8),
}
