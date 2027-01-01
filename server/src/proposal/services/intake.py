from django.contrib.auth.models import User
from django.db import transaction

from ..models import Material, Proposal, Section
from .errors import MaterialError, VersionConflict, WorkflowError
from .events import log_event
from .figures import extract_figures, unsupported_figures
from .materials import MAX_FILES

INTAKE_FIELDS = [
    "client_name",
    "client_email",
    "company_name",
    "date_of_call",
    "salesperson_name",
    "client_needs_summary",
    "project_scope",
    "goals_and_objectives",
    "recommended_services",
    "proposed_timeline",
    "estimated_pricing",
]
# A change to one of these can make the form contradict itself or the materials.
CHECKED_FIELDS = {
    "client_needs_summary",
    "project_scope",
    "goals_and_objectives",
    "recommended_services",
    "proposed_timeline",
    "estimated_pricing",
}
# Stands in the conflicts list until Claude has checked the latest form.
UNCHECKED = {"unchecked": True, "resolved": False}
# The template's own wording, shown under these sections.
SECTION_NOTES = {
    Section.Key.TIMELINE: "This includes implementation, testing, and feedback "
    "iteration.",
    Section.Key.PRICING: "If your needs change during the project, we will work with "
    "you to adjust the scope and pricing.",
}
# Written by code from the intake, never by Claude.
FIXED_SECTIONS = {
    Section.Key.TIMELINE: "proposed_timeline",
    Section.Key.PRICING: "estimated_pricing",
}


def lock_proposal(proposal_id: int) -> Proposal:
    """Fetch a proposal and hold its row. Call inside a transaction."""
    return Proposal.objects.select_for_update().get(pk=proposal_id)


def lock_draft(proposal_id: int) -> Proposal:
    proposal = lock_proposal(proposal_id)
    if proposal.status != Proposal.Status.DRAFT:
        raise WorkflowError(
            f"This proposal is {proposal.get_status_display().lower()}, "
            "so it can no longer be edited."
        )
    return proposal


def mark_stale(proposal: Proposal) -> bool:
    """Claude's text no longer reflects the form and materials. False if no text."""
    marked = (
        proposal.sections.exclude(key__in=FIXED_SECTIONS)
        .exclude(body="")
        .update(is_stale=True)
    )
    return bool(marked)


def needs_check(proposal: Proposal) -> bool:
    return any(conflict.get("unchecked") for conflict in proposal.conflicts)


def _bump_version(proposal: Proposal) -> None:
    proposal.version += 1
    proposal.save(update_fields=["version", "updated_at"])


def _copy_fixed_sections(proposal: Proposal) -> None:
    for key, field in FIXED_SECTIONS.items():
        proposal.sections.filter(key=key).update(body=getattr(proposal, field))


@transaction.atomic
def create_proposal(owner: User, values: dict) -> Proposal:
    proposal = Proposal.objects.create(owner=owner, **values)
    Section.objects.bulk_create(
        Section(proposal=proposal, key=key, position=position)
        for position, key in enumerate(Section.Key.values)
    )
    _copy_fixed_sections(proposal)
    log_event(proposal, owner, "created", "Proposal created")
    return proposal


def _agrees(conflict: dict) -> bool:
    """The form now has every figure the material has. Otherwise a person decides."""
    material = conflict["material_value"]
    return bool(extract_figures(material)) and not unsupported_figures(
        material, [conflict["form_value"]], []
    )


@transaction.atomic
def update_intake(proposal_id: int, actor: User, version: int, values: dict):
    proposal = lock_draft(proposal_id)
    if version != proposal.version:
        raise VersionConflict(
            "This form changed after you opened it. Your answers have not been saved.",
            version=proposal.version,
        )
    changed = [f for f, v in values.items() if getattr(proposal, f) != v]
    if not changed:
        return proposal
    for field in changed:
        setattr(proposal, field, values[field])
    for conflict in proposal.conflicts:
        if conflict.get("material_value") and conflict["field"] in changed:
            conflict["form_value"] = values[conflict["field"]]
            conflict["resolved"] = _agrees(conflict)
            conflict["kept"] = False
    proposal.version += 1
    _copy_fixed_sections(proposal)
    is_drafted = set(changed) - {"client_email"} and mark_stale(proposal)
    if is_drafted and CHECKED_FIELDS & set(changed):
        # Concerns were about the old answers. The next check raises them again.
        proposal.conflicts = [
            c for c in proposal.conflicts if c.get("material_value")
        ] + [UNCHECKED]
    proposal.save()
    log_event(proposal, actor, "intake_edited", f"Form edited: {', '.join(changed)}")
    return proposal


@transaction.atomic
def add_material(proposal_id: int, actor: User, name: str, text: str) -> Material:
    proposal = lock_draft(proposal_id)
    if proposal.materials.count() >= MAX_FILES:
        raise MaterialError(f"A proposal can have up to {MAX_FILES} materials.")
    material = proposal.materials.create(name=name[:200], text=text)
    _bump_version(proposal)
    mark_stale(proposal)
    log_event(proposal, actor, "material_added", f"Material added: {material.name}")
    return material


@transaction.atomic
def remove_material(proposal_id: int, actor: User, material_id: int) -> None:
    proposal = lock_draft(proposal_id)
    material = proposal.materials.get(pk=material_id)
    material.delete()
    _bump_version(proposal)
    mark_stale(proposal)
    log_event(proposal, actor, "material_removed", f"Material removed: {material.name}")
