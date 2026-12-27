from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """Authenticate with email address instead of username."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        """
        Authenticate a user by email address and password.

        Looks up the user by email (passed as the ``username`` parameter to
        stay compatible with Django's auth machinery), then delegates to
        ModelBackend.user_can_authenticate() for active-user checks.
        Returns the User instance on success, None otherwise.
        """
        UserModel = get_user_model()
        try:
            user = UserModel.objects.get(email=username)
        except UserModel.DoesNotExist:
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
