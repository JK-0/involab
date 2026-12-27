from django.db import connection, OperationalError
from django.http import JsonResponse


def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
    except OperationalError:
        return JsonResponse({'status': 'error', 'detail': 'database unavailable'}, status=503)
    return JsonResponse({'status': 'ok'})
