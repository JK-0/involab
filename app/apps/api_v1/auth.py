"""Authentication and rate-limiting decorators for the REST API."""
import functools
import json

from django.http import JsonResponse

from django_ratelimit.decorators import ratelimit


def require_api_key(view_func):
    """Reject requests without a valid, active API key in the X-API-Key header."""
    @functools.wraps(view_func)
    def wrapper(request, *args, **kwargs):
        api_key = request.META.get('HTTP_X_API_KEY')
        if not api_key:
            return JsonResponse(
                {'error': 'Missing X-API-Key header.'}, status=401,
            )

        from apps.api_v1.models import APIKey
        try:
            key_obj = APIKey.objects.select_related('user').get(
                key=api_key, is_active=True,
            )
        except APIKey.DoesNotExist:
            return JsonResponse(
                {'error': 'Invalid or inactive API key.'}, status=401,
            )

        request.api_user = key_obj.user
        return view_func(request, *args, **kwargs)
    return wrapper


def rate_limit(rate='100/m'):
    """Return 429 JSON when the per-key rate is exceeded."""
    def decorator(view_func):
        @ratelimit(key='header:x-api-key', rate=rate, method=ratelimit.ALL)
        @functools.wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if getattr(request, 'limited', False):
                return JsonResponse(
                    {'error': 'Rate limit exceeded.'}, status=429,
                )
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
