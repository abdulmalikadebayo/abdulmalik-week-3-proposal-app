from django.contrib import admin
from django.urls import include, path, re_path

from .views import frontend

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/user/", include("user.urls")),
    path("api/proposals/", include("proposal.urls")),
    path("api/public/proposals/", include("proposal.public_urls")),
    re_path(r"^(?!api/|admin/|static/|assets/).*$", frontend, name="frontend"),
]
