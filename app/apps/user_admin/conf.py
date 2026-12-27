"""Module configuration merged by core.loader at startup."""

INSTALLED_APPS = [
    # The user dashboard is built on Django's admin framework (its own AdminSite).
    'django.contrib.admin',
    'apps.user_admin',
]

MODULE_SETTINGS = {
    'LOGIN_URL': '/user_admin/login/',
}
