from django.contrib import admin
from django.urls import include, path

from user.api import HealthAPIView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthAPIView.as_view(), name="health"),
    path("api/user/", include("user.urls")),
]
