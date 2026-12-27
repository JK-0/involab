from django.conf import settings


def app_version(request):
    return {
        'app_version': getattr(settings, 'APP_VERSION', ''),
        'ga_measurement_id': getattr(settings, 'GA_MEASUREMENT_ID', ''),
        'adsense_publisher_id': getattr(settings, 'ADSENSE_PUBLISHER_ID', ''),
    }
