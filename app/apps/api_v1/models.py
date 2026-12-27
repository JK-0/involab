"""API key model for token-based authentication."""
import secrets

from django.contrib.auth import get_user_model
from django.db import models


class APIKey(models.Model):
    """A per-user API key used for authenticating REST API requests."""

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE, related_name='api_keys',
        help_text='The user this API key belongs to.',
    )
    name = models.CharField(
        max_length=100,
        help_text='A label for this key, e.g. "Production" or "CI pipeline".',
    )
    key = models.CharField(
        max_length=64, unique=True, editable=False,
        help_text='64-character hex token. Auto-generated on creation.',
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Inactive keys are rejected at authentication time.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        """Generate a cryptographically random 64-char hex token on first save."""
        if not self.pk:
            self.key = secrets.token_hex(32)
        super().save(*args, **kwargs)

    def __str__(self):
        """Return key name and owner email."""
        return f'{self.name} ({self.user.email})'
