"""assistant URL configuration.

URL_PREFIX is '' because the routes live under ``/u/assistant/`` — the
issuer-side surface, matching the ``/u/payments/`` convention.
"""
from django.urls import path

from . import views

URL_PREFIX = ''

urlpatterns = [
    path('u/assistant/chat/', views.chat, name='assistant_chat'),
    path('u/assistant/conversation/', views.conversation, name='assistant_conversation'),
    path('u/assistant/confirm/', views.confirm_action, name='assistant_confirm'),
]
