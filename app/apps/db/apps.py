from django.apps import AppConfig


class DbConfig(AppConfig):
    """AppConfig for the db module — owns all shared business models."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.db'
    label = 'db'

    def ready(self):
        """Wire up the post_save signal that auto-creates a UserBalance for new users."""
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save

        def _create_user_balance(sender, instance, created, **kwargs):
            """Create a UserBalance with 10 starter credits when a new User is saved."""
            if created:
                from apps.db.models import UserBalance
                UserBalance.objects.get_or_create(
                    user=instance,
                    defaults={'credits': 10},
                )

        post_save.connect(_create_user_balance, sender=get_user_model())
