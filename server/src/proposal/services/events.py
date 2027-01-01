import logging
import secrets

from django.contrib.auth.models import User

from ..models import Event, Proposal

logger = logging.getLogger(__name__)


def new_reference() -> str:
    return secrets.token_hex(4).upper()


def log_event(
    proposal: Proposal,
    actor: User | None,
    kind: str,
    message: str,
    reference: str = "",
    **details,
) -> Event:
    return Event.objects.create(
        proposal=proposal,
        actor=actor,
        kind=kind,
        message=message,
        reference=reference,
        details=details,
    )


def log_failure(
    proposal: Proposal,
    actor: User | None,
    kind: str,
    message: str,
    error: BaseException | None = None,
    **details,
) -> str:
    """Record a failed step and return the reference shown to the user.

    The technical cause goes to the server log and the event details only.
    """
    reference = new_reference()
    # A file the user can replace is not a fault in the app, so it raises no alert.
    logger.log(
        logging.WARNING if kind == "material" else logging.ERROR,
        "%s failed for proposal %s [%s]: %s",
        kind,
        proposal.pk,
        reference,
        message,
        exc_info=error,
    )
    if error:
        details["cause"] = f"{type(error).__name__}: {error}".replace("\x00", "")[:500]
    log_event(proposal, actor, f"{kind}_failed", message, reference, **details)
    return reference
