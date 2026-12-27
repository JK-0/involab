"""URL configuration for the api_v1 module."""
from django.urls import path

from apps.api_v1 import views

URL_PREFIX = 'api/v1/'

urlpatterns = [
    path('clients/', views.clients, name='api_clients'),
    path('companies/', views.companies, name='api_companies'),
    path('invoices/', views.invoices, name='api_invoices'),
    path('invoices/<int:invoice_id>/', views.invoice_detail, name='api_invoice_detail'),
    path('invoices/<int:invoice_id>/status/', views.invoice_status, name='api_invoice_status'),
    path('invoices/<int:invoice_id>/pdf/', views.invoice_pdf, name='api_invoice_pdf'),
]
