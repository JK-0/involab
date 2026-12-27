"""invoice_payments URL configuration.

URL_PREFIX is '' because the module exposes both a public ``/pay/`` surface
and an issuer-side ``/u/payments/`` surface, plus the per-provider
``/stripe/`` and ``/paypal/`` routes.
"""
from django.urls import include, path

from . import views

URL_PREFIX = ''

urlpatterns = [
    # Public — invoice recipient, no login required
    path('pay/<str:token>/', views.pay_invoice, name='ip_pay'),
    path('pay/<str:token>/success/', views.pay_success, name='ip_pay_success'),
    path('pay/<str:token>/cancelled/', views.pay_cancelled, name='ip_pay_cancelled'),

    # Issuer-side — login required
    path('u/payments/gateways/', views.gateway_list, name='ip_gateway_list'),
    path('u/payments/gateways/connect/', views.gateway_connect, name='ip_gateway_connect'),
    path('u/payments/gateways/<int:pk>/disable/', views.gateway_disable, name='ip_gateway_disable'),
    path('u/payments/gateways/<int:pk>/enable/', views.gateway_enable, name='ip_gateway_enable'),
    path('u/payments/invoices/<int:invoice_id>/link/', views.create_or_get_link, name='ip_create_link'),
    path('u/payments/invoices/<int:invoice_id>/payments/', views.invoice_payments, name='ip_invoice_payments'),

    # Provider routes (checkout creation, callbacks, webhooks)
    path('stripe/', include('apps.invoice_payments.stripe.urls')),
    path('paypal/', include('apps.invoice_payments.paypal.urls')),
]
