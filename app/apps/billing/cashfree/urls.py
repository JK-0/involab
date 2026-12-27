"""Cashfree URL patterns — mounted at billing/cf/."""
from django.urls import path

from . import views

urlpatterns = [
    path('buy/', views.buy_credits, name='cf_buy'),
    path('create-order/', views.create_order, name='cf_create_order'),
    path('return/', views.payment_return, name='cf_return'),
    path('recover/', views.recover_cf_payment, name='cf_recover'),
]
