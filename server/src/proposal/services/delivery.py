"""Emails, and sending an approved proposal once.

The status moves to `sending` in one conditional update before any email leaves, so
a second click finds nothing to send. Email itself cannot promise exactly-once: when
the outcome is unknown the proposal becomes `send_unconfirmed` and a person decides.
"""

import logging
import smtplib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import EmailMessage, mailers
from django.db import transaction
from django.utils import timezone

from user.models import Profile

from ..models import Event, Proposal
from .errors import ServiceError, WorkflowError
from .events import log_event, log_failure
from .intake import lock_proposal
from .pdf import build_pdf
from .testing import take_test_failure

logger = logging.getLogger(__name__)
Status = Proposal.Status
STUCK_AFTER = timedelta(minutes=6)
SENDABLE = (Status.APPROVED, Status.SEND_FAILED)
# The server answered and said no, so nothing was delivered.
REFUSED = (
    smtplib.SMTPRecipientsRefused,
    smtplib.SMTPSenderRefused,
    smtplib.SMTPDataError,
)

CLIENT_EMAIL = """\
Hi {client_name},

Thanks again for taking the time to speak with us. Based on our conversation, we have \
put together a customized proposal for your review.

You can view the proposal here: {link}

A PDF copy is attached. This document outlines the project scope, timeline, pricing \
details, and recommended approach.

If you have any questions or would like to make adjustments, feel free to reach out. \
We are happy to iterate with you.

Looking forward to hearing your thoughts.

Best regards,

{salesperson_name}

Koya Talent"""

MANAGER_EMAIL = """\
{owner} submitted a proposal for {company_name} and needs your decision.

Review it here: {link}

You will need to sign in. Nothing goes to the client until you approve it."""


class EmailLimitReached(ServiceError):
    status = 429


def get_mailer():
    if not settings.EMAIL_CONFIGURED:
        raise ServiceError("Email is not set up yet. An administrator must add it.")
    return mailers.default


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _check_daily_limit() -> None:
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    used = Event.objects.filter(
        kind__in=["sending", "manager_notified"], created_at__gte=today
    ).count()
    if used >= settings.DAILY_EMAIL_LIMIT:
        raise EmailLimitReached("The app has reached its email limit for today.")


def client_link(proposal: Proposal) -> str:
    return f"{settings.PUBLIC_URL}/p/{proposal.client_token}"


# To the manager


def notify_manager(proposal: Proposal, actor: User) -> None:
    """Ask every other manager to review. Raises ServiceError after logging it."""
    managers = (
        User.objects.filter(profile__role=Profile.Role.MANAGER, is_active=True)
        .exclude(pk=proposal.owner_id)
        .exclude(email="")
    )
    recipients = list(managers.values_list("email", flat=True))
    try:
        if not recipients:
            raise ServiceError("There is no manager to email. Add one first.")
        _check_daily_limit()
        message = EmailMessage(
            subject=f"Approval needed: {_one_line(proposal.company_name)}",
            body=MANAGER_EMAIL.format(
                owner=proposal.owner.get_full_name() or proposal.owner.username,
                company_name=proposal.company_name,
                link=f"{settings.PUBLIC_URL}/proposals/{proposal.pk}",
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=recipients,
        )
        mailer = get_mailer()
        mailer.open()
        mailer.send_messages([message])
        _close(mailer)
    except Exception as error:
        text = (
            error.message
            if isinstance(error, ServiceError)
            else ("The manager could not be emailed. The proposal is still in review.")
        )
        reference = log_failure(proposal, actor, "manager_email", text, error)
        raise ServiceError(text, reference) from error
    log_event(proposal, actor, "manager_notified", f"Emailed {', '.join(recipients)}")


# To the client


def _close(mailer) -> None:
    try:
        mailer.close()
    except Exception:
        # The message is already handed over, so this must not look like a failure.
        logger.info("The mail server closed the connection early", exc_info=True)


def _build_message(proposal: Proposal, pdf: bytes) -> EmailMessage:
    snapshot = proposal.snapshot
    company = _one_line(snapshot["company_name"])
    message = EmailMessage(
        subject=f"Proposal for {company}",
        body=CLIENT_EMAIL.format(
            client_name=snapshot["client_name"],
            salesperson_name=snapshot["salesperson_name"],
            link=client_link(proposal),
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[snapshot["client_email"]],
        reply_to=[proposal.owner.email] if proposal.owner.email else None,
    )
    message.attach("Proposal.pdf", pdf, "application/pdf")
    return message


@transaction.atomic
def _claim(proposal: Proposal, actor: User) -> None:
    # Naming the revision means the PDF just built is the version being sent.
    claimed = Proposal.objects.filter(
        pk=proposal.pk,
        status__in=SENDABLE,
        revision=proposal.revision,
        link_enabled=True,
    ).update(status=Status.SENDING, send_started_at=timezone.now())
    if not claimed:
        raise WorkflowError("This proposal is already being sent, or has changed.")
    log_event(
        proposal,
        actor,
        "sending",
        f"Sending v{proposal.revision} to {proposal.snapshot['client_email']}",
    )


@transaction.atomic
def _finish(proposal: Proposal, actor: User, status: str, message: str, error=None):
    now = timezone.now()
    Proposal.objects.filter(pk=proposal.pk).update(
        status=status, sent_at=now if status == Status.SENT else None, updated_at=now
    )
    if status == Status.SENT:
        log_event(proposal, actor, "sent", message)
        return ""
    return log_failure(proposal, actor, "send", message, error)


def send_to_client(proposal_id: int, actor: User) -> None:
    proposal = Proposal.objects.get(pk=proposal_id)
    if proposal.status not in SENDABLE:
        raise WorkflowError(
            "Only an approved proposal can be sent. "
            f"This one is: {proposal.get_status_display().lower()}."
        )
    if not proposal.link_enabled:
        raise WorkflowError(
            "A manager switched off the client link, so this cannot be sent."
        )
    _check_daily_limit()

    try:
        if take_test_failure(proposal.pk, "pdf"):
            raise ServiceError("Test failure: the PDF step was made to fail.")
        pdf = build_pdf(proposal.snapshot)
    except Exception as error:
        text = (
            error.message
            if isinstance(error, ServiceError)
            else ("The PDF could not be created, so nothing was sent.")
        )
        problem = ServiceError(text, log_failure(proposal, actor, "pdf", text, error))
        problem.status = 500
        raise problem from error

    _claim(proposal, actor)
    status, text = Status.SEND_FAILED, "The email could not be sent. You can try again."
    try:
        if take_test_failure(proposal.pk, "email"):
            raise ServiceError("Test failure: the email step was made to fail.")
        message = _build_message(proposal, pdf)
        mailer = get_mailer()
        mailer.open()
        try:
            mailer.send_messages([message])
        except REFUSED:
            text = "The mail server refused this email. Check the client's address."
            raise
        except ValueError:
            # Django refused to build the message, so nothing left the app.
            text = "The email could not be created. Check the client's address."
            raise
        except Exception:
            status = Status.SEND_UNCONFIRMED
            text = (
                "The connection dropped while sending, so the email may or may not "
                "have gone. Check the sent emails in Resend, then say what happened."
            )
            raise
        _close(mailer)
    except Exception as error:
        if isinstance(error, ServiceError):
            text = error.message
        problem = ServiceError(text, _finish(proposal, actor, status, text, error))
        problem.status = 502
        raise problem from error
    recipient = proposal.snapshot["client_email"]
    _finish(proposal, actor, Status.SENT, f"Sent v{proposal.revision} to {recipient}")


def settle_stuck_sends() -> None:
    """A send with no recorded outcome after 6 minutes needs a person to check it."""
    stuck = Proposal.objects.filter(
        status=Status.SENDING, send_started_at__lte=timezone.now() - STUCK_AFTER
    )
    for proposal in stuck:
        with transaction.atomic():
            moved = stuck.filter(pk=proposal.pk).update(status=Status.SEND_UNCONFIRMED)
            if moved:
                log_failure(
                    proposal,
                    None,
                    "send",
                    "Sending was interrupted, so the email may or may not have gone. "
                    "Check the sent emails in Resend, then say what happened.",
                )


@transaction.atomic
def resolve_unconfirmed(proposal_id: int, actor: User, was_sent: bool) -> None:
    proposal = lock_proposal(proposal_id)
    if proposal.status != Status.SEND_UNCONFIRMED:
        raise WorkflowError("This proposal has no unconfirmed send.")
    proposal.status = Status.SENT if was_sent else Status.SEND_FAILED
    proposal.sent_at = timezone.now() if was_sent else None
    proposal.save()
    answer = "had arrived in Sent" if was_sent else "had not gone out"
    log_event(proposal, actor, "send_resolved", f"Confirmed that the email {answer}")


@transaction.atomic
def set_link(proposal_id: int, actor: User, enabled: bool) -> None:
    proposal = lock_proposal(proposal_id)
    proposal.link_enabled = enabled
    proposal.save(update_fields=["link_enabled", "updated_at"])
    state = "on" if enabled else "off"
    log_event(proposal, actor, "link_changed", f"Client link switched {state}")
