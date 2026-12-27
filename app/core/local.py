"""Local-development Django settings.

Mirrors ``core.settings`` but runs under the development server: ``DEBUG`` is on
so ``runserver`` serves static files directly (no ``collectstatic`` needed),
while the database still comes from the ``DATABASE_URL`` environment variable —
the real Postgres, not the ``DEBUG=True`` SQLite fallback.
"""
import os

from core.settings import *  # noqa: F401,F403

DEBUG = True

# Use the database from the environment (DATABASE_URL) rather than the
# SQLite fallback that core.settings selects when DEBUG is True.
import dj_database_url

DATABASES = {
    'default': dj_database_url.parse(os.environ['DATABASE_URL'], conn_max_age=600),
}

# Plain (non-manifest) static storage so {% static %} resolves without a prior
# collectstatic run; runserver serves the files via the staticfiles finders.
STORAGES = {
    **STORAGES,  # noqa: F405
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
