from django.urls import path

from . import api

urlpatterns = [
    path("", api.ListCreateProposalAPIView.as_view(), name="proposals"),
    path("<int:pk>/", api.RetrieveUpdateProposalAPIView.as_view(), name="proposal"),
    path("<int:pk>/materials/", api.CreateMaterialAPIView.as_view(), name="materials"),
    path(
        "<int:pk>/materials/<int:material_pk>/",
        api.DestroyMaterialAPIView.as_view(),
        name="material",
    ),
    path("<int:pk>/generate/", api.GenerateProposalAPIView.as_view(), name="generate"),
    path("<int:pk>/check/", api.CheckProposalAPIView.as_view(), name="check"),
    path(
        "<int:pk>/sections/<str:key>/regenerate/",
        api.RegenerateSectionAPIView.as_view(),
        name="regenerate-section",
    ),
    path(
        "<int:pk>/sections/<str:key>/",
        api.UpdateSectionAPIView.as_view(),
        name="section",
    ),
    path(
        "<int:pk>/sections/<str:key>/confirm/",
        api.ConfirmSectionAPIView.as_view(),
        name="confirm-section",
    ),
    path(
        "<int:pk>/sections/<str:key>/restore/",
        api.RestoreSectionAPIView.as_view(),
        name="restore-section",
    ),
    path(
        "<int:pk>/conflicts/<int:index>/resolve/",
        api.ResolveConflictAPIView.as_view(),
        name="resolve-conflict",
    ),
    path("<int:pk>/submit/", api.SubmitProposalAPIView.as_view(), name="submit"),
    path("<int:pk>/withdraw/", api.WithdrawProposalAPIView.as_view(), name="withdraw"),
    path("<int:pk>/decision/", api.DecideProposalAPIView.as_view(), name="decision"),
    path("<int:pk>/revise/", api.ReviseProposalAPIView.as_view(), name="revise"),
    path("<int:pk>/notify/", api.NotifyManagerAPIView.as_view(), name="notify"),
    path("<int:pk>/send/", api.SendProposalAPIView.as_view(), name="send"),
    path(
        "<int:pk>/resolve-send/", api.ResolveSendAPIView.as_view(), name="resolve-send"
    ),
    path("<int:pk>/link/", api.ToggleLinkAPIView.as_view(), name="link"),
    path(
        "<int:pk>/test-failure/", api.TestFailureAPIView.as_view(), name="test-failure"
    ),
    path("export/", api.ExportProposalsAPIView.as_view(), name="export"),
]
