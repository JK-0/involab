"""LemonSqueezy URL patterns — mounted at billing/ls/."""
from django.urls import path

from . import views

urlpatterns = [
    path('buy/', views.buy_ls, name='ls_buy'),
    path('create-checkout/', views.create_checkout_view, name='ls_create_checkout'),
    path('return/', views.payment_return, name='ls_return'),
    path('recover/', views.recover_ls_payment, name='ls_recover'),
]
