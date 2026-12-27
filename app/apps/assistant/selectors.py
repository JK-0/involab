"""Read/query helpers for the assistant — conversations, messages, API keys."""
from apps.assistant.models import AssistantConversation, AssistantMessage

# How many trailing messages to replay to the model. Kept small for fast,
# cheap OpenAI calls — the model sees roughly the last 3-4 turns. A single
# multi-step tool exchange can exceed this; _HISTORY_CEILING is the safety
# valve that widens the window just enough to keep the message list valid.
_HISTORY_LIMIT = 12
_HISTORY_CEILING = 60

# How many trailing messages the chat widget re-hydrates on page load. The
# widget is a small panel, so older history does not need to be shipped.
_DISPLAY_LIMIT = 50


def _recent_rows(conversation, limit: int) -> list:
    """Fetch the last ``limit`` messages, oldest-first, in a single query.

    The slice is applied in the database — ``order_by(...)[:limit]`` becomes a
    ``LIMIT`` — so only ``limit`` rows are ever loaded, never the whole thread.
    Backed by ``assistant_msg_recent_idx`` it runs in constant time however
    large the conversation gets.
    """
    newest_first = conversation.messages.order_by('-created_at', '-id')[:limit]
    return list(reversed(list(newest_first)))


def resolve_api_key(user) -> str:
    """Return the user's active API key string, auto-provisioning one if absent.

    The assistant calls the MCP server with the user's *own* key, so every
    action is hard-scoped to that user. A first-time user has no key yet —
    one labelled "AI Assistant" is created transparently.
    """
    from apps.api_v1.models import APIKey

    key_obj = (
        APIKey.objects.filter(user=user, is_active=True)
        .order_by('created_at')
        .first()
    )
    if key_obj is None:
        key_obj = APIKey.objects.create(user=user, name='AI Assistant')
    return key_obj.key


def get_conversation(user, conversation_id):
    """Return the user's conversation by id, or None (never another user's)."""
    if not conversation_id:
        return None
    return AssistantConversation.objects.filter(
        pk=conversation_id, user=user,
    ).first()


def latest_conversation(user):
    """Return the user's most recently updated conversation, or None."""
    return AssistantConversation.objects.filter(user=user).first()


def build_api_messages(conversation) -> list:
    """Rebuild the OpenAI ``messages`` array from persisted rows.

    Takes the last ``_HISTORY_LIMIT`` messages, then drops any leading messages
    until the first is a plain user text message — a window must not start on a
    ``tool`` message, which would be an orphaned reply with no matching
    ``tool_calls``.

    If that trimming empties the window — possible when one tool-heavy exchange
    is longer than the limit — the window is widened (doubling, capped at
    ``_HISTORY_CEILING``) just enough to reach the exchange's opening user
    message, so the message list handed to OpenAI is always valid.
    """
    limit = _HISTORY_LIMIT
    while True:
        rows = _recent_rows(conversation, limit)
        trimmed = list(rows)
        while trimmed and not _is_plain_user_text(trimmed[0]):
            trimmed.pop(0)

        # Good window, or the whole thread is already loaded, or cap reached.
        if trimmed or len(rows) < limit or limit >= _HISTORY_CEILING:
            return [row.blocks for row in trimmed]
        limit = min(limit * 2, _HISTORY_CEILING)


def display_messages(conversation) -> list:
    """Return UI-facing messages — role + text, skipping tool-only turns.

    Bounded to the last ``_DISPLAY_LIMIT`` rows so the widget bootstrap stays
    fast and its payload stays small on long-running conversations.
    """
    items = []
    for row in _recent_rows(conversation, _DISPLAY_LIMIT):
        text = (row.content or '').strip()
        if text:
            items.append({'role': row.role, 'text': text})
    return items


def _is_plain_user_text(message: AssistantMessage) -> bool:
    """True if the message is a user turn carrying a plain text body."""
    if message.role != AssistantMessage.ROLE_USER:
        return False
    blocks = message.blocks or {}
    return isinstance(blocks, dict) and isinstance(blocks.get('content'), str)
