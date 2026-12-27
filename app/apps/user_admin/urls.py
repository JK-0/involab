"""URL configuration for the user_admin module."""
from django.urls import path

from apps.user_admin import views
from apps.user_admin.admin import user_admin_site

URL_PREFIX = ''

urlpatterns = [
    path('otp_login/', views.otp_request, name='otp_request'),
    path('otp_login/verify/', views.otp_verify, name='otp_verify'),
    path('user_admin/', user_admin_site.urls),
]
