"""Billing URL configuration — gateway selector + sub-package includes."""
from django.urls import include, path

from . import views

URL_PREFIX = 'billing/'

# All gateway URLs stay registered so deep links keep working when a gateway
# is re-enabled. Visibility on the choose-plan page is gated by the
# CF_ENABLED / LS_ENABLED / CRYPTO_ENABLED settings (see views.choose_plan).
urlpatterns = [
    path('', views.choose_plan, name='billing_choose'),
    path('history/', views.transaction_history, name='billing_history'),
    path('cf/', include('apps.billing.cashfree.urls')),
    path('ls/', include('apps.billing.lemonsqueezy.urls')),
    path('crypto/', include('apps.billing.crypto.urls')),
]
