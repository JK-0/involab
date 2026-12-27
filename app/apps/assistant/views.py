"""HTTP endpoints for the AI assistant widget.

All routes live under ``/u/assistant/``, require login, and 404 when the
feature flag is off. They speak JSON — the widget drives them with plain
``fetch`` calls.
"""
import functools
import json

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_http_methods

from django_ratelimit.decorators import ratelimit

from apps.assistant import llm, selectors
from apps.assistant.models import AssistantConversation, AssistantMessage, AssistantToolCall

# Friendly verbs for the write-confirmation card.
_WRITE_VERBS = {
    'create_client': 'Create a client',
    'create_company': 'Create a company',
    'create_invoice': 'Create an invoice',
    'update_invoice_status': 'Update an invoice status',
}


def _assistant_endpoint(view_func):
    """Gate a view on the feature flag (404 when off) and login (403 when out)."""
    @functools.wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not getattr(settings, 'ASSISTANT_ENABLED', False):
            raise Http404('Assistant is disabled.')
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Authentication required.'}, status=403)
        return view_func(request, *args, **kwargs)
    return wrapper


def _parse_json(request):
    """Parse the request body as JSON, returning (data, error_response)."""
    try:
        return json.loads(request.body or b'{}'), None
    except (json.JSONDecodeError, ValueError):
        return None, JsonResponse({'error': 'Invalid JSON.'}, status=400)


def _llm_config():
    """Collect the settings the tool-use loop needs."""
    return {
        'model': settings.ASSISTANT_MODEL,
        'mcp_url': settings.ASSISTANT_MCP_URL,
        'max_iterations': settings.ASSISTANT_MAX_ITERATIONS,
    }


def _pending_payload(pending):
    """Describe paused write tool calls for the confirmation card."""
    if not pending:
        return None
    cards = []
    for call in pending:
        name = call['function']['name']
        if name not in llm.WRITE_TOOLS:
            continue
        try:
            arguments = json.loads(call['function'].get('arguments') or '{}')
        except (json.JSONDecodeError, ValueError):
            arguments = {}
        cards.append({
            'tool_name': name,
            'label': _WRITE_VERBS.get(name, name),
            'arguments': arguments,
        })
    return cards


def _persist_outcome(conversation, outcome):
    """Save the messages and tool-call audit rows produced by one turn."""
    for msg in outcome.new_messages:
        AssistantMessage.objects.create(
            conversation=conversation,
            role=msg['role'],
            content=msg.get('display', ''),
            blocks=msg['content'],
            tokens_in=msg.get('tokens_in', 0),
            tokens_out=msg.get('tokens_out', 0),
        )
    for call in outcome.tool_calls:
        AssistantToolCall.objects.create(
            conversation=conversation,
            tool_name=call['tool_name'],
            arguments=call['arguments'],
            result_ok=call['result_ok'],
        )
    conversation.pending = outcome.pending or None
    conversation.save(update_fields=['pending', 'updated_at'])


def _reply_text(outcome):
    """The text to surface to the user — final answer, or the paused preamble."""
    if outcome.final_text:
        return outcome.final_text
    for msg in reversed(outcome.new_messages):
        if msg['role'] == AssistantMessage.ROLE_ASSISTANT and msg.get('display'):
            return msg['display']
    return ''


@require_http_methods(['POST'])
@_assistant_endpoint
@ratelimit(key='user', rate='20/m', method='POST', block=False)
def chat(request):
    """Send one user message; return the assistant's reply or a confirm card."""
    if getattr(request, 'limited', False):
        return JsonResponse(
            {'error': 'You are sending messages too quickly — please wait a moment.'},
            status=429,
        )

    data, error = _parse_json(request)
    if error:
        return error

    message = (data.get('message') or '').strip()
    if not message:
        return JsonResponse({'error': 'Message cannot be empty.'}, status=400)

    conversation = selectors.get_conversation(request.user, data.get('conversation_id'))
    if conversation is None:
        conversation = AssistantConversation.objects.create(
            user=request.user, title=message[:117],
        )
    if conversation.pending:
        return JsonResponse(
            {'error': 'Please confirm or cancel the pending action first.',
             'conversation_id': conversation.pk,
             'pending': _pending_payload(conversation.pending)},
            status=409,
        )

    AssistantMessage.objects.create(
        conversation=conversation,
        role=AssistantMessage.ROLE_USER,
        content=message,
        blocks={'role': 'user', 'content': message},
    )

    try:
        outcome = llm.run(
            selectors.build_api_messages(conversation),
            api_key=selectors.resolve_api_key(request.user),
            **_llm_config(),
        )
    except Exception:  # noqa: BLE001 — any LLM/MCP failure → graceful message
        return JsonResponse(
            {'error': 'The assistant is unavailable right now. Please try again.',
             'conversation_id': conversation.pk},
            status=502,
        )

    _persist_outcome(conversation, outcome)
    return JsonResponse({
        'conversation_id': conversation.pk,
        'reply': _reply_text(outcome),
        'pending': _pending_payload(outcome.pending),
    })


@require_http_methods(['POST'])
@_assistant_endpoint
@ratelimit(key='user', rate='20/m', method='POST', block=False)
def confirm_action(request):
    """Approve or cancel a pending write tool call, then resume the loop."""
    if getattr(request, 'limited', False):
        return JsonResponse(
            {'error': 'You are sending requests too quickly — please wait a moment.'},
            status=429,
        )

    data, error = _parse_json(request)
    if error:
        return error

    conversation = selectors.get_conversation(request.user, data.get('conversation_id'))
    if conversation is None or not conversation.pending:
        return JsonResponse({'error': 'No pending action to confirm.'}, status=404)

    approved = bool(data.get('approve'))
    pending = conversation.pending

    try:
        outcome = llm.resume(
            selectors.build_api_messages(conversation),
            pending,
            approved=approved,
            api_key=selectors.resolve_api_key(request.user),
            **_llm_config(),
        )
    except Exception:  # noqa: BLE001
        return JsonResponse(
            {'error': 'The assistant is unavailable right now. Please try again.',
             'conversation_id': conversation.pk},
            status=502,
        )

    _persist_outcome(conversation, outcome)
    return JsonResponse({
        'conversation_id': conversation.pk,
        'reply': _reply_text(outcome),
        'pending': _pending_payload(outcome.pending),
    })


@require_http_methods(['GET'])
@_assistant_endpoint
def conversation(request):
    """Return a conversation's messages — the widget's per-page bootstrap."""
    convo = (
        selectors.get_conversation(request.user, request.GET.get('conversation_id'))
        or selectors.latest_conversation(request.user)
    )
    if convo is None:
        return JsonResponse({'conversation_id': None, 'messages': [], 'pending': None})

    return JsonResponse({
        'conversation_id': convo.pk,
        'messages': selectors.display_messages(convo),
        'pending': _pending_payload(convo.pending),
    })
