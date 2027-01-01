from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404

from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from koya_proposals.parsers import clean_text, get_text

from .models import Proposal
from .permissions import CanCreateProposal, IsManager, IsOwnerOrReadOnly
from .serializers import IntakeSerializer, ProposalListSerializer, ProposalSerializer
from .services import delivery, intake, jobs, workflow
from .services.errors import JobRunning, MaterialError, ProposalReplaced, ServiceError
from .services.events import log_event, log_failure
from .services.export import export_csv
from .services.materials import MAX_BYTES, extract_text
from .services.pdf import build_pdf
from .services.testing import STEPS


class ProposalBaseAPIView(APIView):
    """Loads the proposal, checks permission and answers with its latest state."""

    permission_classes = [IsAuthenticated, IsOwnerOrReadOnly]

    def get_proposal(self, pk: int) -> Proposal:
        jobs.settle_stuck_jobs()
        delivery.settle_stuck_sends()
        proposal = get_object_or_404(Proposal, pk=pk)
        self.check_object_permissions(self.request, proposal)
        return proposal

    def respond(self, pk: int, status: int = 200) -> Response:
        proposal = (
            Proposal.objects.select_related("owner", "approver")
            .prefetch_related("sections__versions", "materials", "events__actor")
            .get(pk=pk)
        )
        serializer = ProposalSerializer(proposal, context=dict(user=self.request.user))
        return Response(data=serializer.data, status=status)


class ListCreateProposalAPIView(ProposalBaseAPIView):
    permission_classes = [IsAuthenticated, CanCreateProposal]

    def get(self, request):
        jobs.settle_stuck_jobs()
        delivery.settle_stuck_sends()
        proposals = Proposal.objects.select_related("owner", "approver")
        if status := request.query_params.get("status"):
            proposals = proposals.filter(status=clean_text(status))
        return Response(data=ProposalListSerializer(proposals, many=True).data)

    def post(self, request):
        serializer = IntakeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        proposal = intake.create_proposal(request.user, serializer.validated_data)
        return self.respond(proposal.pk, status=201)


class RetrieveUpdateProposalAPIView(ProposalBaseAPIView):
    def get(self, request, pk):
        return self.respond(self.get_proposal(pk).pk)

    def patch(self, request, pk):
        proposal = self.get_proposal(pk)
        serializer = IntakeSerializer(proposal, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        proposal = intake.update_intake(
            pk, request.user, request.data.get("version"), serializer.validated_data
        )
        if intake.needs_check(proposal):
            try:
                jobs.start_job(pk, request.user, jobs.CHECK)
            except JobRunning:
                # The edit is saved, and stays blocked until it is checked.
                pass
        return self.respond(pk)


class CreateMaterialAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        proposal = self.get_proposal(pk)
        upload = request.FILES.get("file")
        name = clean_text(upload.name) if upload else "Pasted notes"
        try:
            if upload:
                # One byte over the limit is enough to know the file is too big.
                text = extract_text(name, upload.read(MAX_BYTES + 1))
            else:
                pasted = get_text(request, "text")
                text = extract_text("pasted.txt", pasted.encode())
        except MaterialError as error:
            error.reference = log_failure(
                proposal,
                request.user,
                "material",
                f"{name}: {error.message}",
                error.__cause__,
            )
            raise
        intake.add_material(pk, request.user, name, text)
        return self.respond(pk, status=201)


class DestroyMaterialAPIView(ProposalBaseAPIView):
    def delete(self, request, pk, material_pk):
        proposal = self.get_proposal(pk)
        get_object_or_404(proposal.materials, pk=material_pk)
        intake.remove_material(pk, request.user, material_pk)
        return self.respond(pk)


class GenerateProposalAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        jobs.start_job(pk, request.user)
        return self.respond(pk, status=202)


class CheckProposalAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        jobs.start_job(pk, request.user, jobs.CHECK)
        return self.respond(pk, status=202)


class RegenerateSectionAPIView(ProposalBaseAPIView):
    def post(self, request, pk, key):
        proposal = self.get_proposal(pk)
        get_object_or_404(proposal.sections, key=key)
        instruction = get_text(request, "instruction")[:2000]
        jobs.start_job(pk, request.user, key, instruction)
        return self.respond(pk, status=202)


class UpdateSectionAPIView(ProposalBaseAPIView):
    def patch(self, request, pk, key):
        proposal = self.get_proposal(pk)
        get_object_or_404(proposal.sections, key=key)
        body = get_text(request, "body")
        workflow.save_section(pk, request.user, key, body, request.data.get("version"))
        return self.respond(pk)


class ConfirmSectionAPIView(ProposalBaseAPIView):
    """Confirm one flagged figure, or that an out-of-date section is still right."""

    def post(self, request, pk, key):
        proposal = self.get_proposal(pk)
        get_object_or_404(proposal.sections, key=key)
        if figure := get_text(request, "figure"):
            workflow.confirm_figure(pk, request.user, key, figure)
        else:
            workflow.confirm_section(pk, request.user, key)
        return self.respond(pk)


class RestoreSectionAPIView(ProposalBaseAPIView):
    def post(self, request, pk, key):
        proposal = self.get_proposal(pk)
        get_object_or_404(proposal.sections, key=key)
        version_id = request.data.get("version_id")
        if not isinstance(version_id, int):
            raise ServiceError("Choose a version to restore.")
        workflow.restore_section(pk, request.user, key, version_id)
        return self.respond(pk)


class ResolveConflictAPIView(ProposalBaseAPIView):
    def post(self, request, pk, index):
        self.get_proposal(pk)
        workflow.resolve_conflict(pk, request.user, index)
        return self.respond(pk)


class SubmitProposalAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        proposal = workflow.submit(pk, request.user)
        try:
            delivery.notify_manager(proposal, request.user)
        except ServiceError:
            # Already logged. The submission stands and the email can be resent.
            pass
        return self.respond(pk)


class WithdrawProposalAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        workflow.withdraw(pk, request.user)
        return self.respond(pk)


class DecideProposalAPIView(ProposalBaseAPIView):
    permission_classes = [IsAuthenticated, IsManager]

    def post(self, request, pk):
        self.get_proposal(pk)
        decision = request.data.get("decision")
        if decision not in ("approve", "return"):
            raise ServiceError("Choose to approve or return the proposal.")
        workflow.decide(
            pk,
            request.user,
            request.data.get("revision"),
            decision == "approve",
            get_text(request, "comment"),
        )
        return self.respond(pk)


class ReviseProposalAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        copy = workflow.create_revision(pk, request.user)
        return self.respond(copy.pk, status=201)


class NotifyManagerAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        proposal = self.get_proposal(pk)
        if proposal.status != Proposal.Status.IN_REVIEW:
            raise ServiceError("This proposal is not waiting for approval.")
        delivery.notify_manager(proposal, request.user)
        return self.respond(pk)


class SendProposalAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        delivery.send_to_client(pk, request.user)
        return self.respond(pk)


class ResolveSendAPIView(ProposalBaseAPIView):
    def post(self, request, pk):
        self.get_proposal(pk)
        was_sent = request.data.get("was_sent")
        if not isinstance(was_sent, bool):
            raise ServiceError("Say whether the email was sent.")
        delivery.resolve_unconfirmed(pk, request.user, was_sent)
        return self.respond(pk)


class ToggleLinkAPIView(ProposalBaseAPIView):
    permission_classes = [IsAuthenticated, IsManager]

    def post(self, request, pk):
        self.get_proposal(pk)
        enabled = request.data.get("enabled")
        if not isinstance(enabled, bool):
            raise ServiceError("Choose whether the link is on or off.")
        delivery.set_link(pk, request.user, enabled)
        return self.respond(pk)


class TestFailureAPIView(ProposalBaseAPIView):
    permission_classes = [IsAuthenticated, IsManager]

    def post(self, request, pk):
        proposal = self.get_proposal(pk)
        step = get_text(request, "step")
        if step not in STEPS:
            raise ServiceError(f"Choose one of: {', '.join(STEPS)}.")
        Proposal.objects.filter(pk=pk).update(test_failure=step)
        log_event(
            proposal, request.user, "test_failure_set", f"Next {step} step will fail"
        )
        return self.respond(pk)


class ExportProposalsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        response = HttpResponse(export_csv(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="proposals.csv"'
        return response


class ClientProposalBaseAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    def get_snapshot(token: str) -> dict:
        """One answer for every closed link, so it reveals nothing."""
        proposal = Proposal.objects.filter(client_token=clean_text(token)).first()
        if proposal and proposal.link_enabled and proposal.is_replaced:
            raise ProposalReplaced(
                "This proposal has been replaced by a newer version. Use the link in our "
                "latest email, or contact Koya Talent."
            )
        if not proposal or not proposal.is_visible_to_client:
            raise Http404
        return proposal.snapshot

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        # So a copy does not outlive a link that is switched off.
        response["Cache-Control"] = "no-store"
        return response

    def handle_exception(self, exc):
        if isinstance(exc, Http404):
            text = "This proposal is not available. Please contact Koya Talent."
            return Response(data=dict(error=text), status=404)
        return super().handle_exception(exc)


class RetrieveClientProposalAPIView(ClientProposalBaseAPIView):
    def get(self, request, token):
        snapshot = self.get_snapshot(token)
        fields = [
            "client_name",
            "company_name",
            "salesperson_name",
            "date_of_call",
            "sections",
        ]
        return Response(data={field: snapshot[field] for field in fields})


class DownloadClientProposalAPIView(ClientProposalBaseAPIView):
    def get(self, request, token):
        pdf = build_pdf(self.get_snapshot(token))
        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = 'inline; filename="Proposal.pdf"'
        return response
