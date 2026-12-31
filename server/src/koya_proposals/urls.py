from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/user/", include("user.urls")),
    path("api/proposals/", include("proposal.urls")),
    path("api/public/proposals/", include("proposal.public_urls")),
]
