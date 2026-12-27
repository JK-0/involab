"""PayPal URL patterns — mounted at /paypal/ by the module urlconf."""
from django.urls import path

from . import views

urlpatterns = [
    path('checkout/<str:token>/', views.create_checkout, name='ip_paypal_checkout'),
    path('return/<str:token>/', views.capture_return, name='ip_paypal_return'),
    path('webhook/', views.webhook, name='ip_paypal_webhook'),
]
