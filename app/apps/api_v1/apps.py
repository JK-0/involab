"""AppConfig for the api_v1 module."""
from django.apps import AppConfig


class ApiV1Config(AppConfig):
    """Token-authenticated REST API with per-key rate limiting."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.api_v1'
    label = 'api_v1'

    def ready(self):
        """Register APIKey on user_admin_site if the user_admin module is enabled."""
        try:
            from apps.user_admin.admin import UserModelAdmin, user_admin_site
        except ImportError:
            return

        from apps.api_v1.models import APIKey

        class UserAPIKeyAdmin(UserModelAdmin):
            """User-facing admin for API keys — scoped to the current user."""

            list_display = ('name', 'key_preview', 'is_active', 'created_at')
            readonly_fields = ('key', 'created_at')
            exclude = ('user',)

            def get_queryset(self, request):
                """Show only keys belonging to the current user."""
                from django.contrib import admin
                return admin.ModelAdmin.get_queryset(self, request).filter(user=request.user)

            def save_model(self, request, obj, form, change):
                """Auto-assign user on creation."""
                if not obj.pk:
                    obj.user = request.user
                super(UserModelAdmin, self).save_model(request, obj, form, change)

            def key_preview(self, obj):
                """Show only the last 8 characters of the API key for security."""
                return f'...{obj.key[-8:]}'
            key_preview.short_description = 'Key (last 8)'

        user_admin_site.register(APIKey, UserAPIKeyAdmin)
