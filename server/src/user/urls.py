from django.urls import path

from . import api

urlpatterns = [
    path("login/", api.LoginAPIView.as_view(), name="login"),
    path("profile/", api.RetrieveProfileAPIView.as_view(), name="profile"),
]
