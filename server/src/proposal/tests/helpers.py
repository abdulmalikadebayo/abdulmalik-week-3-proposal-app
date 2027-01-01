from django.contrib.auth.models import User

from fpdf import FPDF

from proposal.models import Proposal
from proposal.services import intake, workflow
from proposal.services.sections import replace_body
from user.models import Profile

INTAKE = {
    "client_name": "Ada Obi",
    "client_email": "ada@brightfoods.example",
    "company_name": "Bright Foods",
    "date_of_call": "2026-12-28",
    "salesperson_name": "Sam Cole",
    "client_needs_summary": "Orders are copied by hand and arrive late.",
    "project_scope": "An order tracking app for 12 branches.",
    "goals_and_objectives": "Cut order errors by 30%.",
    "recommended_services": "Discovery, build and training.",
    "proposed_timeline": "6-8 weeks",
    "estimated_pricing": "₦2.5m",
}


def make_user(name: str, role: str) -> User:
    user = User.objects.create_user(
        username=f"{name}@demo.com", email=f"{name}@demo.com", password="a-good-pass-1"
    )
    Profile.objects.create(user=user, role=role)
    return user


def make_pdf(*pages: str, password: str = "") -> bytes:
    pdf = FPDF()
    pdf.set_font("helvetica", size=12)
    for text in pages:
        pdf.add_page()
        if text:
            pdf.multi_cell(0, 8, text)
    if password:
        pdf.set_encryption(owner_password="owner-pass", user_password=password)
    return bytes(pdf.output())


BODIES = {
    "introduction": "Bright Foods wants orders to arrive on time.",
    "scope": "An order tracking app for 12 branches.",
    "approach": "We start with discovery, then build.",
    "deliverables": "- Tracking app\n- Staff training",
    "next_steps": "Reply to agree a start date.",
}


def make_drafted(owner: User, **changes) -> Proposal:
    proposal = intake.create_proposal(owner, {**INTAKE, **changes})
    for section in proposal.sections.filter(key__in=BODIES):
        replace_body(section, BODIES[section.key])
    return proposal


def make_approved(owner: User, manager: User, **changes) -> Proposal:
    proposal = make_drafted(owner, **changes)
    workflow.submit(proposal.pk, owner)
    return workflow.decide(proposal.pk, manager, 1, True, "")
