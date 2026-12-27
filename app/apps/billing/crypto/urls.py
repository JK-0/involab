"""NOWPayments crypto URL patterns — mounted at billing/crypto/."""
from django.urls import path

from . import views

urlpatterns = [
    path('buy/', views.buy_crypto, name='crypto_buy'),
    path('create/', views.create_payment_view, name='crypto_create_payment'),
    path('status/<str:nowpayments_id>/', views.payment_status_view, name='crypto_payment_status'),
    path('recover/', views.recover_crypto_payment, name='crypto_recover'),
]
