"""assistant module — conversational AI chat assistant inside user_admin."""
from django.apps import AppConfig


class AssistantConfig(AppConfig):
    """Configuration for the assistant module."""

    name = 'apps.assistant'
    label = 'assistant'
    default_auto_field = 'django.db.models.BigAutoField'
