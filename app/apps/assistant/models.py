"""Data model for the AI assistant — conversations, messages, tool-call audit."""
from django.contrib.auth import get_user_model
from django.db import models


class AssistantConversation(models.Model):
    """One chat thread between a user and the assistant.

    ``pending`` holds the raw ``tool_calls`` of an assistant turn that is
    waiting for the user to confirm a write action. It is non-empty only while
    a confirmation card is on screen; cleared once confirmed or cancelled.
    """

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE,
        related_name='assistant_conversations',
        help_text='The user this conversation belongs to.',
    )
    title = models.CharField(
        max_length=120, blank=True,
        help_text='Auto-set from the first user message, truncated.',
    )
    pending = models.JSONField(
        null=True, blank=True,
        help_text='tool_calls of a write turn awaiting confirmation.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        """Return the conversation title and owner email."""
        return f'{self.title or "(untitled)"} — {self.user.email}'


class AssistantMessage(models.Model):
    """One OpenAI Chat Completions message — persisted for replay and display.

    ``blocks`` is the exact message dict sent to / received from the API
    (``{'role': ..., 'content': ..., 'tool_calls': ...}``), used to faithfully
    rebuild the conversation. ``content`` is the plain-text rendering shown in
    the chat widget (empty for tool-result and tool-call-only messages, which
    carry no user-visible text).
    """

    ROLE_USER = 'user'
    ROLE_ASSISTANT = 'assistant'
    ROLE_TOOL = 'tool'
    ROLE_CHOICES = [
        (ROLE_USER, 'User'),
        (ROLE_ASSISTANT, 'Assistant'),
        (ROLE_TOOL, 'Tool'),
    ]

    conversation = models.ForeignKey(
        AssistantConversation, on_delete=models.CASCADE, related_name='messages',
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField(blank=True, help_text='Plain-text rendering for the UI.')
    blocks = models.JSONField(default=dict, help_text='Raw OpenAI message dict.')
    tokens_in = models.PositiveIntegerField(default=0)
    tokens_out = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        # Composite index matching the recent-window query
        # (.filter(conversation=…).order_by('-created_at', '-id')[:N]).
        # Lets Postgres index-range-scan the last N rows in constant time, so
        # fetching history stays fast no matter how large the thread grows.
        indexes = [
            models.Index(
                fields=['conversation', '-created_at', '-id'],
                name='assistant_msg_recent_idx',
            ),
        ]

    def __str__(self):
        """Return role and a short preview of the message text."""
        preview = (self.content or '').strip().replace('\n', ' ')
        return f'{self.role}: {preview[:50]}'


class AssistantToolCall(models.Model):
    """Audit log — one row per MCP tool call the assistant actually executed."""

    conversation = models.ForeignKey(
        AssistantConversation, on_delete=models.CASCADE, related_name='tool_calls',
    )
    tool_name = models.CharField(max_length=64)
    arguments = models.JSONField(default=dict)
    result_ok = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        """Return the tool name and outcome."""
        return f'{self.tool_name} ({"ok" if self.result_ok else "failed"})'
