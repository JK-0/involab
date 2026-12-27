"""URL configuration for the marketing module."""
from django.contrib.sitemaps.views import sitemap
from django.urls import path

from apps.marketing import views
from apps.marketing.sitemaps import StaticViewSitemap

URL_PREFIX = ''

_sitemaps = {'static': StaticViewSitemap}

urlpatterns = [
    path('', views.landing, name='landing'),
    path('how-to/', views.how_to, name='how_to'),
    path('solutions/', views.solutions, name='solutions'),
    path('docs/', views.docs, name='docs'),
    path('docs/mcp/', views.docs_mcp, name='docs_mcp'),
    path('faq/', views.faq, name='faq'),
    path('privacy/', views.privacy, name='privacy'),
    path('security/', views.security, name='security'),
    path('terms/', views.terms, name='terms'),
    path('contact/', views.contact, name='contact'),
    path('ads.txt', views.ads_txt, name='ads_txt'),
    path('robots.txt', views.robots_txt, name='robots_txt'),
    path(
        'sitemap.xml', sitemap, {'sitemaps': _sitemaps},
        name='django.contrib.sitemaps.views.sitemap',
    ),
]
