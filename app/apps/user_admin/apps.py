"""AppConfig for the user_admin module."""
from django.apps import AppConfig


class UserAdminConfig(AppConfig):
    """User-facing dashboard via a custom AdminSite open to any authenticated user."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.user_admin'
    label = 'user_admin'
