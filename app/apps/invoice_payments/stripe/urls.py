"""Stripe URL patterns — mounted at /stripe/ by the module urlconf."""
from django.urls import path

from . import views

urlpatterns = [
    path('checkout/<str:token>/', views.create_checkout, name='ip_stripe_checkout'),
    path('oauth/callback/', views.oauth_callback, name='ip_stripe_oauth_callback'),
    path('webhook/', views.webhook, name='ip_stripe_webhook'),
]
