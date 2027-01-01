import secrets

from django.contrib.auth.models import User
from django.db import models


def new_client_token() -> str:
    return secrets.token_urlsafe(32)


class Proposal(models.Model):
    class Meta:
        verbose_name = "Proposal"
        verbose_name_plural = "Proposals"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                name="only_approved_proposals_are_sent",
                condition=models.Q(status__in=["draft", "in_review"])
                | models.Q(approver__isnull=False),
            )
        ]

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_REVIEW = "in_review", "In review"
        APPROVED = "approved", "Approved"
        SENDING = "sending", "Sending"
        SEND_FAILED = "send_failed", "Send failed"
        SEND_UNCONFIRMED = "send_unconfirmed", "Send unconfirmed"
        SENT = "sent", "Sent"

    # Intake
    client_name = models.CharField(max_length=200)
    client_email = models.EmailField()
    company_name = models.CharField(max_length=200)
    date_of_call = models.DateField(null=True, blank=True)
    salesperson_name = models.CharField(max_length=200)
    client_needs_summary = models.TextField()
    project_scope = models.TextField(blank=True)
    goals_and_objectives = models.TextField(blank=True)
    recommended_services = models.TextField(blank=True)
    proposed_timeline = models.TextField(blank=True)
    estimated_pricing = models.TextField(blank=True)

    # Workflow
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    owner = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="owned_proposals"
    )
    approver = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="approved_proposals",
        null=True,
        blank=True,
    )
    # Goes up on every intake edit, so an old browser tab cannot overwrite it.
    version = models.PositiveIntegerField(default=1)
    # Goes up on every submission. A decision names the revision it covers.
    revision = models.PositiveIntegerField(default=0)
    # The exact content the manager reviews and the client receives.
    snapshot = models.JSONField(null=True, blank=True)
    questions = models.JSONField(default=list, blank=True)
    conflicts = models.JSONField(default=list, blank=True)

    # Drafting job
    job_id = models.CharField(max_length=40, blank=True)
    job_started_at = models.DateTimeField(null=True, blank=True)

    # Delivery
    send_started_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    client_token = models.CharField(
        max_length=64, unique=True, default=new_client_token, editable=False
    )
    link_enabled = models.BooleanField(default=True)
    test_failure = models.CharField(max_length=20, blank=True)

    revised_from = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.company_name} ({self.status})"

    @property
    def is_visible_to_client(self) -> bool:
        hidden = (self.Status.DRAFT, self.Status.IN_REVIEW)
        return self.link_enabled and self.status not in hidden and not self.is_replaced

    @property
    def revision_made(self) -> "Proposal | None":
        return self.proposal_set.first()

    @property
    def is_replaced(self) -> bool:
        """The client has been sent a newer version."""
        return self.proposal_set.filter(status=self.Status.SENT).exists()


class Section(models.Model):
    class Meta:
        verbose_name = "Section"
        verbose_name_plural = "Sections"
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["proposal", "key"], name="one_section_per_key"
            )
        ]

    class Key(models.TextChoices):
        INTRODUCTION = "introduction", "Introduction"
        SCOPE = "scope", "Project scope"
        APPROACH = "approach", "Recommended approach"
        DELIVERABLES = "deliverables", "Deliverables"
        TIMELINE = "timeline", "Timeline"
        PRICING = "pricing", "Pricing"
        NEXT_STEPS = "next_steps", "Next steps"

    proposal = models.ForeignKey(
        Proposal, on_delete=models.CASCADE, related_name="sections"
    )
    key = models.CharField(max_length=20, choices=Key.choices)
    position = models.PositiveSmallIntegerField()
    body = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=1)
    sources = models.JSONField(default=list, blank=True)
    confirmed_figures = models.JSONField(default=list, blank=True)
    is_stale = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.proposal_id}: {self.key}"


class SectionVersion(models.Model):
    class Meta:
        verbose_name = "Section version"
        verbose_name_plural = "Section versions"
        ordering = ["-id"]

    section = models.ForeignKey(
        Section, on_delete=models.CASCADE, related_name="versions"
    )
    version = models.PositiveIntegerField()
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.section} v{self.version}"


class Material(models.Model):
    class Meta:
        verbose_name = "Material"
        verbose_name_plural = "Materials"
        ordering = ["id"]

    proposal = models.ForeignKey(
        Proposal, on_delete=models.CASCADE, related_name="materials"
    )
    name = models.CharField(max_length=200)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Event(models.Model):
    """One line of history. Never edited or deleted by the app."""

    class Meta:
        verbose_name = "Event"
        verbose_name_plural = "Events"
        ordering = ["-id"]

    proposal = models.ForeignKey(
        Proposal, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True)
    kind = models.CharField(max_length=40)
    message = models.TextField()
    # Set on failures only, and shown to the user so the log line can be found.
    reference = models.CharField(max_length=12, blank=True, db_index=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.kind}: {self.message[:60]}"
