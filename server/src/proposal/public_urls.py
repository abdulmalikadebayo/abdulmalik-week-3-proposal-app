from django.urls import path

from . import api

urlpatterns = [
    path(
        "<str:token>/",
        api.RetrieveClientProposalAPIView.as_view(),
        name="client-proposal",
    ),
    path(
        "<str:token>/pdf/",
        api.DownloadClientProposalAPIView.as_view(),
        name="client-proposal-pdf",
    ),
]
