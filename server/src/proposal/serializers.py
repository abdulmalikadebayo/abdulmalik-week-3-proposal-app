from django.utils import timezone

from rest_framework import serializers

from .models import Event, Material, Proposal, Section, SectionVersion
from .services.delivery import client_link
from .services.intake import INTAKE_FIELDS, SECTION_NOTES
from .services.jobs import is_job_running
from .services.workflow import allowed_actions, submission_blockers


class IntakeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Proposal
        fields = INTAKE_FIELDS
        # The model allows blanks, because older drafts have them.
        extra_kwargs = {
            field: {"required": True, "allow_blank": False}
            for field in INTAKE_FIELDS
            if field != "date_of_call"
        } | {
            "date_of_call": {
                "required": True,
                "allow_null": False,
                "error_messages": {"null": "This field may not be blank."},
            }
        }

    def validate_date_of_call(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("The call cannot be in the future.")
        return value


class SectionVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SectionVersion
        fields = ["id", "version", "body", "created_at"]


class SectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Section
        fields = [
            "key",
            "title",
            "body",
            "version",
            "sources",
            "confirmed_figures",
            "is_stale",
            "versions",
            "note",
        ]

    title = serializers.CharField(source="get_key_display")
    versions = SectionVersionSerializer(many=True)
    note = serializers.SerializerMethodField()

    def get_note(self, section) -> str:
        return SECTION_NOTES.get(section.key, "")


class MaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Material
        fields = ["id", "name", "characters"]

    characters = serializers.SerializerMethodField()

    def get_characters(self, material) -> int:
        return len(material.text)


class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = Event
        fields = ["id", "kind", "message", "reference", "actor", "created_at"]

    actor = serializers.CharField(source="actor.username", default="")


class ProposalListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Proposal
        fields = [
            "id",
            "client_name",
            "company_name",
            "salesperson_name",
            "status",
            "owner",
            "approver",
            "sent_at",
            "created_at",
            "updated_at",
        ]

    owner = serializers.CharField(source="owner.username")
    approver = serializers.CharField(source="approver.username", default="")


class ProposalSerializer(ProposalListSerializer):
    class Meta:
        model = Proposal
        fields = [
            *dict.fromkeys(ProposalListSerializer.Meta.fields + INTAKE_FIELDS),
            "version",
            "revision",
            "questions",
            "conflicts",
            "link_enabled",
            "revised_from",
            "revised_by",
            "is_replaced",
            "sections",
            "materials",
            "events",
            "possible_duplicate",
            "is_drafting",
            "blockers",
            "actions",
            "client_link",
            "test_failure",
        ]

    sections = SectionSerializer(many=True)
    materials = MaterialSerializer(many=True)
    events = EventSerializer(many=True)
    revised_by = serializers.IntegerField(source="revision_made.pk", default=None)
    possible_duplicate = serializers.SerializerMethodField()
    is_drafting = serializers.SerializerMethodField()
    blockers = serializers.SerializerMethodField()
    actions = serializers.SerializerMethodField()
    client_link = serializers.SerializerMethodField()

    def get_client_link(self, proposal) -> str:
        """Empty until approval, because the page does not exist before then."""
        return client_link(proposal) if proposal.is_visible_to_client else ""

    def get_blockers(self, proposal) -> list[dict]:
        if proposal.status != Proposal.Status.DRAFT:
            return []
        return submission_blockers(proposal)

    def get_actions(self, proposal) -> list[str]:
        return allowed_actions(proposal, self.context["user"])

    def get_is_drafting(self, proposal) -> bool:
        return is_job_running(proposal)

    def get_possible_duplicate(self, proposal) -> int | None:
        """An older proposal for the same client and call, unless this revises it."""
        if not proposal.date_of_call:
            return None
        return (
            Proposal.objects.filter(
                client_email__iexact=proposal.client_email,
                date_of_call=proposal.date_of_call,
                pk__lt=proposal.pk,
            )
            .exclude(pk=proposal.revised_from_id)
            .values_list("pk", flat=True)
            .first()
        )
