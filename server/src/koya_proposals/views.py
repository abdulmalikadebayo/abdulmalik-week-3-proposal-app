from django.conf import settings
from django.http import HttpResponse, HttpResponseNotFound


def frontend(request):
    """Serve the React app for every page address. React picks the page."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponseNotFound("The frontend has not been built.")
    response = HttpResponse(index.read_text(encoding="utf-8"))
    # Always check for a new version. The files it names can be cached for good.
    response["Cache-Control"] = "no-cache"
    return response
