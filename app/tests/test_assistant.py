"""Tests for the assistant module — tool-use loop, scoping, persistence, gating.

The two external boundaries are mocked everywhere: ``llm.call_openai`` (the
OpenAI Chat Completions call) and the ``mcp_bridge`` functions (the MCP
server). No network is touched.
"""
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.api_v1.models import APIKey
from apps.assistant import llm, mcp_bridge, selectors
from apps.assistant.llm import OpenAITurn
from apps.assistant.models import (
    AssistantConversation, AssistantMessage, AssistantToolCall,
)

User = get_user_model()

# A minimal OpenAI-ready tool list, as mcp_bridge.list_tools would return.
_TOOLS = [{
    'type': 'function',
    'function': {'name': 'list_invoices', 'description': '',
                 'parameters': {'type': 'object'}},
}]

_ASSISTANT_SETTINGS = dict(
    ASSISTANT_ENABLED=True,
    OPENAI_API_KEY='test-key',
    ASSISTANT_MODEL='gpt-4.1-mini',
    ASSISTANT_MCP_URL='http://mcp.test/sse',
    ASSISTANT_MAX_ITERATIONS=8,
)


def _text_turn(text):
    """A final assistant turn carrying only text."""
    return OpenAITurn(
        message={'role': 'assistant', 'content': text},
        finish_reason='stop', tokens_in=12, tokens_out=7,
    )


def _tool_turn(call_id, name, args, text=None):
    """An assistant turn that requests a tool call."""
    return OpenAITurn(
        message={
            'role': 'assistant',
            'content': text,
            'tool_calls': [{
                'id': call_id,
                'type': 'function',
                'function': {'name': name, 'arguments': json.dumps(args)},
            }],
        },
        finish_reason='tool_calls', tokens_in=12, tokens_out=9,
    )


def _user_message(text):
    """A starting user message in OpenAI Chat Completions shape."""
    return [{'role': 'user', 'content': text}]


def _assistant_tool_call(call_id, name, args):
    """A persisted assistant turn that called a tool (for resume tests)."""
    return {
        'role': 'assistant',
        'content': None,
        'tool_calls': [{
            'id': call_id,
            'type': 'function',
            'function': {'name': name, 'arguments': json.dumps(args)},
        }],
    }


# ── Schema conversion ────────────────────────────────────────────────────────


class TestToolSchemaConversion(TestCase):
    """mcp_bridge.to_openai_tools maps MCP schemas to OpenAI function tools."""

    def test_input_schema_becomes_a_function_tool(self):
        raw = [{
            'name': 'create_client',
            'description': 'Create a client',
            'inputSchema': {'type': 'object', 'properties': {'name': {'type': 'string'}}},
        }]
        tools = mcp_bridge.to_openai_tools(raw)
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0]['type'], 'function')
        fn = tools[0]['function']
        self.assertEqual(fn['name'], 'create_client')
        self.assertEqual(fn['description'], 'Create a client')
        self.assertEqual(fn['parameters']['properties']['name']['type'], 'string')

    def test_missing_schema_gets_an_empty_object(self):
        tools = mcp_bridge.to_openai_tools([{'name': 't', 'description': ''}])
        self.assertEqual(tools[0]['function']['parameters']['type'], 'object')


# ── Tool-use loop ────────────────────────────────────────────────────────────


@override_settings(**_ASSISTANT_SETTINGS)
class TestToolLoop(TestCase):
    """llm.run / llm.resume drive reads automatically and pause on writes."""

    def _run(self, turns, message='hello'):
        """Run the loop with scripted OpenAI turns and a stub MCP server."""
        with patch.object(llm, 'call_openai', side_effect=turns) as openai, \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool',
                          return_value={'ok': True, 'content': '{"count": 3}'}) as call_tool:
            outcome = llm.run(
                _user_message(message), model='m', mcp_url='u',
                api_key='k', max_iterations=8,
            )
        return outcome, openai, call_tool

    def test_read_tool_runs_automatically(self):
        turns = [_tool_turn('c1', 'list_invoices', {}), _text_turn('You have 3 invoices.')]
        outcome, openai, call_tool = self._run(turns)

        self.assertEqual(outcome.final_text, 'You have 3 invoices.')
        self.assertIsNone(outcome.pending)
        self.assertEqual(openai.call_count, 2)
        call_tool.assert_called_once()
        self.assertEqual(len(outcome.tool_calls), 1)
        self.assertTrue(outcome.tool_calls[0]['result_ok'])

    def test_write_tool_pauses_for_confirmation(self):
        turns = [_tool_turn('w1', 'create_client', {'name': 'Acme Ltd'},
                            text='Sure, creating that now.')]
        outcome, openai, call_tool = self._run(turns, message='create client Acme Ltd')

        self.assertIsNone(outcome.final_text)
        self.assertIsNotNone(outcome.pending)
        self.assertEqual(outcome.pending[0]['function']['name'], 'create_client')
        # The write must NOT have run yet.
        call_tool.assert_not_called()
        self.assertEqual(openai.call_count, 1)

    def test_resume_executes_the_write_when_approved(self):
        messages = _user_message('create client Acme Ltd') + [
            _assistant_tool_call('w1', 'create_client', {'name': 'Acme Ltd'}),
        ]
        pending = messages[-1]['tool_calls']

        with patch.object(llm, 'call_openai',
                          side_effect=[_text_turn('Created Acme Ltd.')]), \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool',
                          return_value={'ok': True, 'content': 'ok'}) as call_tool:
            outcome = llm.resume(messages, pending, approved=True,
                                 model='m', mcp_url='u', api_key='k', max_iterations=8)

        self.assertEqual(outcome.final_text, 'Created Acme Ltd.')
        call_tool.assert_called_once()
        self.assertEqual(outcome.tool_calls[0]['tool_name'], 'create_client')
        self.assertEqual(outcome.tool_calls[0]['arguments'], {'name': 'Acme Ltd'})

    def test_resume_skips_the_write_when_cancelled(self):
        messages = _user_message('create client Acme Ltd') + [
            _assistant_tool_call('w1', 'create_client', {'name': 'Acme Ltd'}),
        ]
        pending = messages[-1]['tool_calls']

        with patch.object(llm, 'call_openai',
                          side_effect=[_text_turn('No problem, cancelled.')]), \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool') as call_tool:
            outcome = llm.resume(messages, pending, approved=False,
                                 model='m', mcp_url='u', api_key='k', max_iterations=8)

        self.assertEqual(outcome.final_text, 'No problem, cancelled.')
        call_tool.assert_not_called()
        self.assertEqual(outcome.tool_calls, [])

    def test_iteration_cap_stops_a_runaway_loop(self):
        # OpenAI never stops asking for a (read) tool — the cap must bite.
        with patch.object(llm, 'call_openai',
                          side_effect=lambda **kw: _tool_turn('c', 'list_invoices', {})) as openai, \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool',
                          return_value={'ok': True, 'content': 'x'}):
            outcome = llm.run(_user_message('go'), model='m', mcp_url='u',
                              api_key='k', max_iterations=3)

        self.assertEqual(openai.call_count, 3)
        self.assertIn('too many steps', outcome.final_text)
        self.assertIsNone(outcome.pending)


# ── Per-user scoping ─────────────────────────────────────────────────────────


class TestApiKeyResolution(TestCase):
    """The assistant calls the MCP server with the user's own API key."""

    def setUp(self):
        self.user = User.objects.create_user('scoped@test.com', password='pass')

    def test_auto_provisions_a_key_when_absent(self):
        self.assertFalse(APIKey.objects.filter(user=self.user).exists())
        key = selectors.resolve_api_key(self.user)
        self.assertEqual(len(key), 64)
        provisioned = APIKey.objects.get(user=self.user)
        self.assertEqual(provisioned.name, 'AI Assistant')
        self.assertEqual(provisioned.key, key)

    def test_reuses_an_existing_active_key(self):
        existing = APIKey.objects.create(user=self.user, name='Production')
        key = selectors.resolve_api_key(self.user)
        self.assertEqual(key, existing.key)
        self.assertEqual(APIKey.objects.filter(user=self.user).count(), 1)


# ── View gating ──────────────────────────────────────────────────────────────


class TestRouteGating(TestCase):
    """Routes 404 when the flag is off and 403 when unauthenticated."""

    def setUp(self):
        self.user = User.objects.create_user('gate@test.com', password='pass')

    def test_flag_off_returns_404_and_calls_no_llm(self):
        self.client.force_login(self.user)
        with patch.object(llm, 'call_openai') as openai:
            for path in ('/u/assistant/chat/', '/u/assistant/confirm/'):
                resp = self.client.post(path, data='{}', content_type='application/json')
                self.assertEqual(resp.status_code, 404)
            resp = self.client.get('/u/assistant/conversation/')
            self.assertEqual(resp.status_code, 404)
        openai.assert_not_called()

    @override_settings(**_ASSISTANT_SETTINGS)
    def test_login_required_on_every_route(self):
        resp = self.client.get('/u/assistant/conversation/')
        self.assertEqual(resp.status_code, 403)
        for path in ('/u/assistant/chat/', '/u/assistant/confirm/'):
            resp = self.client.post(path, data='{}', content_type='application/json')
            self.assertEqual(resp.status_code, 403, path)


# ── Persistence through the chat endpoint ────────────────────────────────────


@override_settings(**_ASSISTANT_SETTINGS)
class TestChatPersistence(TestCase):
    """The chat endpoint persists conversations, messages, and tool-call audit."""

    def setUp(self):
        self.user = User.objects.create_user('chat@test.com', password='pass')
        self.client.force_login(self.user)

    def _post(self, url, payload):
        return self.client.post(url, data=json.dumps(payload),
                                content_type='application/json')

    def test_read_message_persists_full_turn(self):
        turns = [_tool_turn('c1', 'list_invoices', {}), _text_turn('You have 3 invoices.')]
        with patch.object(llm, 'call_openai', side_effect=turns), \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool',
                          return_value={'ok': True, 'content': '{}'}):
            resp = self._post('/u/assistant/chat/', {'message': 'list my invoices'})

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['reply'], 'You have 3 invoices.')
        self.assertIsNone(body['pending'])

        convo = AssistantConversation.objects.get(user=self.user)
        # user text + assistant tool_call + tool result + assistant text
        self.assertEqual(convo.messages.count(), 4)
        self.assertEqual(convo.tool_calls.count(), 1)
        self.assertEqual(convo.tool_calls.first().tool_name, 'list_invoices')
        self.assertEqual(convo.title, 'list my invoices')
        # token usage recorded on assistant messages
        assistant_msgs = convo.messages.filter(role=AssistantMessage.ROLE_ASSISTANT)
        self.assertTrue(any(m.tokens_out > 0 for m in assistant_msgs))
        # the tool result is persisted as a replayable tool message
        tool_msg = convo.messages.get(role=AssistantMessage.ROLE_TOOL)
        self.assertEqual(tool_msg.blocks['role'], 'tool')
        self.assertIn('tool_call_id', tool_msg.blocks)

    def test_write_flow_pauses_then_confirms(self):
        # 1. The write request pauses for confirmation.
        pause_turn = _tool_turn('w1', 'create_client', {'name': 'Acme Ltd'},
                                text='I will create that client.')
        with patch.object(llm, 'call_openai', side_effect=[pause_turn]), \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool') as call_tool:
            resp = self._post('/u/assistant/chat/', {'message': 'create client Acme Ltd'})
            call_tool.assert_not_called()

        body = resp.json()
        self.assertIsNotNone(body['pending'])
        self.assertEqual(body['pending'][0]['tool_name'], 'create_client')
        self.assertEqual(body['pending'][0]['arguments'], {'name': 'Acme Ltd'})
        convo = AssistantConversation.objects.get(user=self.user)
        self.assertIsNotNone(convo.pending)

        # 2. Confirming runs the write and resumes the loop.
        with patch.object(llm, 'call_openai',
                          side_effect=[_text_turn('Created Acme Ltd.')]), \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool',
                          return_value={'ok': True, 'content': 'ok'}) as call_tool:
            resp = self._post('/u/assistant/confirm/',
                              {'conversation_id': convo.pk, 'approve': True})
            call_tool.assert_called_once()

        body = resp.json()
        self.assertEqual(body['reply'], 'Created Acme Ltd.')
        self.assertIsNone(body['pending'])
        convo.refresh_from_db()
        self.assertIsNone(convo.pending)
        self.assertEqual(convo.tool_calls.filter(tool_name='create_client').count(), 1)

    def test_conversation_endpoint_rehydrates_the_thread(self):
        turns = [_text_turn('Hello there!')]
        with patch.object(llm, 'call_openai', side_effect=turns), \
             patch.object(mcp_bridge, 'list_tools', return_value=_TOOLS), \
             patch.object(mcp_bridge, 'call_tool'):
            self._post('/u/assistant/chat/', {'message': 'hi'})

        resp = self.client.get('/u/assistant/conversation/')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIsNotNone(body['conversation_id'])
        texts = [m['text'] for m in body['messages']]
        self.assertIn('hi', texts)
        self.assertIn('Hello there!', texts)

    def test_other_users_conversation_is_not_reachable(self):
        other = User.objects.create_user('other@test.com', password='pass')
        convo = AssistantConversation.objects.create(user=other, title='theirs')
        resp = self.client.get(f'/u/assistant/conversation/?conversation_id={convo.pk}')
        # Falls back to this user's (empty) history, never the other user's.
        self.assertNotEqual(resp.json()['conversation_id'], convo.pk)
