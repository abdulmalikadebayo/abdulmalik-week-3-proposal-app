"""Statuses, what blocks a submission, and approval.

Every function locks the proposal, checks the rule, changes the status and writes
the log entry in one transaction, so none of these can happen without the others.
"""

from django.contrib.auth.models import User
from django.db import transaction
from django.http import Http404

from ..models import Proposal, Section
from ..permissions import is_manager
from .drafting import DRAFTED_KEYS, PLACEHOLDER, PROMPT_FIELDS
from .errors import ServiceError, VersionConflict, WorkflowError
from .events import log_event
from .figures import unsupported_figures
from .intake import (
    FIXED_SECTIONS,
    INTAKE_FIELDS,
    SECTION_NOTES,
    lock_draft,
    lock_proposal,
)
from .jobs import is_job_running
from .pdf import unsupported_characters
from .sections import replace_body

Status = Proposal.Status
# Shown when a field the proposal needs was left blank.
NEEDED_FIELDS = {
    "date_of_call": ("Date of call", ""),
    "project_scope": ("Project scope", "scope"),
    "goals_and_objectives": ("Goals and objectives", "introduction"),
    "recommended_services": ("Recommended services", "deliverables"),
    "proposed_timeline": ("Proposed timeline", "timeline"),
    "estimated_pricing": ("Estimated pricing", "pricing"),
}

# Printed at the top and bottom of the PDF.
SHOWN_FIELDS = {
    "company_name": "Company name",
    "client_name": "Client name",
    "salesperson_name": "Salesperson name",
}


def _blocker(code: str, section: str, message: str, **extra) -> dict:
    return dict(code=code, section=section, message=message, **extra)


def _character_blocker(section: str, title: str, text: str) -> list[dict]:
    if not (found := unsupported_characters(text)):
        return []
    message = f"{title} has characters the PDF cannot show: {' '.join(found[:10])}"
    return [_blocker("characters", section, message)]


def submission_blockers(proposal: Proposal) -> list[dict]:
    blockers = []
    if is_job_running(proposal):
        blockers.append(_blocker("job_running", "", "Claude is still writing."))

    for field, (label, section) in NEEDED_FIELDS.items():
        if not getattr(proposal, field):
            blockers.append(
                _blocker("missing", section, f"{label} is blank in the form.")
            )

    for field, label in SHOWN_FIELDS.items():
        blockers += _character_blocker("", label, getattr(proposal, field))

    known = [str(getattr(proposal, field) or "") for field in PROMPT_FIELDS]
    known += [material.text for material in proposal.materials.all()]
    for section in proposal.sections.all():
        title = section.get_key_display()
        if PLACEHOLDER.search(section.body):
            blockers.append(
                _blocker(
                    "missing",
                    section.key,
                    f"{title} has a detail that is still to be confirmed.",
                )
            )
        blockers += _character_blocker(section.key, title, section.body)
        if section.key in FIXED_SECTIONS:
            continue
        if not section.body:
            blockers.append(
                _blocker("not_drafted", section.key, f"{title} has not been written.")
            )
            continue
        for figure in unsupported_figures(
            section.body, known, section.confirmed_figures
        ):
            blockers.append(
                _blocker(
                    "figure",
                    section.key,
                    f"“{figure}” is not in the form or materials.",
                    figure=figure,
                )
            )
        if section.is_stale:
            blockers.append(
                _blocker(
                    "stale",
                    section.key,
                    f"{title} may be out of date. Regenerate it or confirm it.",
                )
            )

    for index, conflict in enumerate(proposal.conflicts):
        if conflict.get("resolved"):
            continue
        if conflict.get("unchecked"):
            if not is_job_running(proposal):
                message = "Claude has not checked your latest changes."
                blockers.append(_blocker("unchecked", "", message, index=index))
        elif problem := conflict.get("problem"):
            blockers.append(_blocker("concern", "", problem, index=index))
        else:
            blockers.append(
                _blocker(
                    "conflict",
                    "",
                    f"The form says “{conflict['form_value']}” but "
                    f"{conflict['material_name']} says “{conflict['material_value']}”.",
                    index=index,
                )
            )
    return blockers


def allowed_actions(proposal: Proposal, user: User) -> list[str]:
    """What this user may do now. The page shows only these; the server rechecks."""
    owns, manages = proposal.owner_id == user.pk, is_manager(user)
    status = proposal.status
    rules = {
        "edit": owns and status == Status.DRAFT,
        "submit": owns and status == Status.DRAFT,
        "withdraw": owns and status in WITHDRAWABLE,
        "notify": owns and status == Status.IN_REVIEW,
        "decide": manages and not owns and status == Status.IN_REVIEW,
        "send": owns
        and proposal.link_enabled
        and status in (Status.APPROVED, Status.SEND_FAILED),
        "resolve_send": owns and status == Status.SEND_UNCONFIRMED,
        "revise": owns and status == Status.SENT and not proposal.revision_made,
        "link": manages
        and status not in (Status.DRAFT, Status.IN_REVIEW)
        and not proposal.is_replaced,
        "test_failure": manages and status != Status.SENT,
    }
    return [action for action, allowed in rules.items() if allowed]


WITHDRAWABLE = (Status.IN_REVIEW, Status.APPROVED, Status.SEND_FAILED)


# Editing


def _lock_section(proposal: Proposal, key: str) -> Section:
    if key not in DRAFTED_KEYS:
        raise ServiceError("Edit the timeline and pricing in the form.")
    if is_job_running(proposal):
        raise WorkflowError("Claude is still writing. Wait for it to finish.")
    return proposal.sections.get(key=key)


@transaction.atomic
def save_section(proposal_id: int, actor: User, key: str, body: str, version) -> None:
    proposal = lock_draft(proposal_id)
    section = _lock_section(proposal, key)
    if version != section.version:
        raise VersionConflict(
            "This section changed after you opened it. Your text has not been saved.",
            current=section.body,
            version=section.version,
        )
    if not body.strip():
        raise ServiceError("A section cannot be empty.")
    replace_body(section, body.strip())
    title = section.get_key_display()
    log_event(proposal, actor, "section_edited", f"{title} edited")


@transaction.atomic
def restore_section(proposal_id: int, actor: User, key: str, version_id) -> None:
    proposal = lock_draft(proposal_id)
    section = _lock_section(proposal, key)
    old = section.versions.filter(pk=version_id).first()
    if not old:
        raise Http404("That version does not exist.")
    # The old text may predate a form edit, so it has to be checked again.
    replace_body(section, old.body, is_stale=True)
    log_event(
        proposal,
        actor,
        "section_restored",
        f"{section.get_key_display()} restored to version {old.version}",
    )


@transaction.atomic
def confirm_section(proposal_id: int, actor: User, key: str) -> None:
    proposal = lock_draft(proposal_id)
    section = _lock_section(proposal, key)
    section.is_stale = False
    section.save(update_fields=["is_stale"])
    title = section.get_key_display()
    log_event(proposal, actor, "section_confirmed", f"{title} confirmed as current")


@transaction.atomic
def confirm_figure(proposal_id: int, actor: User, key: str, figure: str) -> None:
    proposal = lock_draft(proposal_id)
    section = _lock_section(proposal, key)
    flagged = [
        b["figure"]
        for b in submission_blockers(proposal)
        if b["code"] == "figure" and b["section"] == key
    ]
    if figure not in flagged:
        raise WorkflowError("That figure is not waiting to be confirmed.")
    section.confirmed_figures = [*section.confirmed_figures, figure]
    section.save(update_fields=["confirmed_figures"])
    log_event(
        proposal,
        actor,
        "figure_confirmed",
        f"“{figure}” confirmed in {section.get_key_display()}",
    )


@transaction.atomic
def resolve_conflict(proposal_id: int, actor: User, index: int) -> None:
    proposal = lock_draft(proposal_id)
    if index >= len(proposal.conflicts):
        raise Http404("That conflict does not exist.")
    conflict = proposal.conflicts[index]
    if is_job_running(proposal):
        raise WorkflowError("Claude is still writing. Wait for it to finish.")
    if conflict.get("unchecked"):
        raise WorkflowError("Ask Claude to check your latest changes first.")
    conflict["resolved"] = conflict["kept"] = True
    proposal.save(update_fields=["conflicts", "updated_at"])
    if problem := conflict.get("problem"):
        log_event(proposal, actor, "concern_accepted", f"Accepted as it is: {problem}")
        return
    log_event(
        proposal,
        actor,
        "conflict_resolved",
        f"Kept “{conflict['form_value']}” from the form over "
        f"“{conflict['material_value']}” in {conflict['material_name']}",
    )


# Approval


def build_snapshot(proposal: Proposal) -> dict:
    return {
        "client_name": proposal.client_name,
        "client_email": proposal.client_email,
        "company_name": proposal.company_name,
        "salesperson_name": proposal.salesperson_name,
        "date_of_call": proposal.date_of_call.isoformat(),
        "sections": [
            {
                "key": s.key,
                "title": s.get_key_display(),
                "body": s.body,
                "note": SECTION_NOTES.get(s.key, ""),
            }
            for s in proposal.sections.all()
        ],
    }


@transaction.atomic
def submit(proposal_id: int, actor: User) -> Proposal:
    proposal = lock_draft(proposal_id)
    if blockers := submission_blockers(proposal):
        raise WorkflowError("This proposal is not ready to submit.", blockers=blockers)
    proposal.status = Status.IN_REVIEW
    proposal.revision += 1
    proposal.snapshot = build_snapshot(proposal)
    # Drops a stuck job, so its late result cannot change locked content.
    proposal.job_id, proposal.job_started_at = "", None
    proposal.save()
    log_event(
        proposal, actor, "submitted", f"Submitted for approval (v{proposal.revision})"
    )
    return proposal


@transaction.atomic
def withdraw(proposal_id: int, actor: User) -> Proposal:
    proposal = lock_proposal(proposal_id)
    if proposal.status not in WITHDRAWABLE:
        raise WorkflowError("This proposal can no longer be withdrawn.")
    proposal.status, proposal.approver = Status.DRAFT, None
    proposal.save()
    log_event(proposal, actor, "withdrawn", "Withdrawn for more changes")
    return proposal


@transaction.atomic
def decide(
    proposal_id: int, actor: User, revision: int, approved: bool, comment: str
) -> Proposal:
    proposal = lock_proposal(proposal_id)
    if not is_manager(actor):
        raise WorkflowError("Only a manager can decide.")
    if proposal.owner_id == actor.pk:
        raise WorkflowError("You cannot decide on your own proposal.")
    if proposal.status != Status.IN_REVIEW:
        raise WorkflowError(
            "This proposal is no longer waiting for a decision. "
            f"It is now: {proposal.get_status_display().lower()}."
        )
    if revision != proposal.revision:
        raise WorkflowError("A newer version was submitted. Reload and review that.")
    comment = comment.strip()
    if not approved and not comment:
        raise ServiceError("Say what needs to change.")

    proposal.status = Status.APPROVED if approved else Status.DRAFT
    proposal.approver = actor if approved else None
    proposal.save()
    verb = "Approved" if approved else "Returned"
    log_event(
        proposal,
        actor,
        verb.lower(),
        f"{verb} (v{revision})" + (f": {comment}" if comment else ""),
    )
    return proposal


@transaction.atomic
def create_revision(proposal_id: int, actor: User) -> Proposal:
    original = lock_proposal(proposal_id)
    if original.status != Status.SENT:
        raise WorkflowError("Only a sent proposal can be revised.")
    if existing := original.revision_made:
        raise WorkflowError(f"Proposal #{existing.pk} already revises this one.")
    copy = Proposal.objects.create(
        owner=actor,
        revised_from=original,
        questions=original.questions,
        conflicts=original.conflicts,
        **{field: getattr(original, field) for field in INTAKE_FIELDS},
    )
    Section.objects.bulk_create(
        Section(
            proposal=copy,
            key=s.key,
            position=s.position,
            body=s.body,
            sources=s.sources,
            confirmed_figures=s.confirmed_figures,
        )
        for s in original.sections.all()
    )
    for material in original.materials.all():
        copy.materials.create(name=material.name, text=material.text)
    log_event(copy, actor, "created", f"Created as a revision of #{original.pk}")
    log_event(original, actor, "revised", f"Revision #{copy.pk} created")
    return copy
