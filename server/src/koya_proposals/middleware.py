from django.db import connection
from django.http import JsonResponse


class HealthCheckMiddleware:
    """Answers health checks before the host check.

    AWS load balancers call the container by IP address, which ALLOWED_HOSTS refuses.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != "/api/health/":
            return self.get_response(request)
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ok"})
