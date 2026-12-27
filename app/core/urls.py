from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from core.loader import load_module_urls
from core.views import health_check

urlpatterns = [
    path('health/', health_check),
] + [
    path(prefix, include(urlconf))
    for prefix, urlconf in load_module_urls(settings.ENABLED_MODULES)
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=getattr(settings, 'MEDIA_ROOT', ''))
