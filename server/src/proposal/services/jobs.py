"""One Claude job at a time per proposal.

Jobs run in a thread and the page polls, because load balancers cut long requests.
A job lost in a restart frees itself after STUCK_AFTER.
"""

import logging
import threading
import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from ..models import Proposal, Section
from . import drafting
from .errors import DraftingError, JobRunning, ServiceError
from .events import log_event, log_failure
from .intake import lock_draft, lock_proposal
from .sections import replace_body
from .testing import take_test_failure

logger = logging.getLogger(__name__)
STUCK_AFTER = timedelta(minutes=6)


def is_job_running(proposal: Proposal) -> bool:
    return bool(
        proposal.job_id
        and proposal.job_started_at
        and proposal.job_started_at > timezone.now() - STUCK_AFTER
    )


def launch(job, *args) -> None:
    def work():
        try:
            job(*args)
        except Exception:
            logger.exception("A drafting job crashed outside its own error handling")
        finally:
            connection.close()

    threading.Thread(target=work, daemon=True).start()


@transaction.atomic
def start_job(proposal_id: int, actor: User, key: str = "", instruction: str = ""):
    if key and key not in drafting.DRAFTED_KEYS:
        raise ServiceError("This section comes straight from the form. Edit it there.")
    lock_draft(proposal_id)
    job_id = uuid.uuid4().hex
    now = timezone.now()
    claimed = (
        Proposal.objects.filter(pk=proposal_id)
        .filter(Q(job_id="") | Q(job_started_at__lte=now - STUCK_AFTER))
        .update(job_id=job_id, job_started_at=now)
    )
    if not claimed:
        raise JobRunning("Claude is already working on this proposal.")
    transaction.on_commit(
        lambda: launch(run_job, proposal_id, job_id, actor.pk, key, instruction)
    )
    return job_id


def run_job(proposal_id: int, job_id: str, actor_id: int, key: str, instruction: str):
    actor = User.objects.get(pk=actor_id)
    proposal = Proposal.objects.get(pk=proposal_id)
    try:
        if take_test_failure(proposal_id, "generation"):
            raise DraftingError("Test failure: the drafting step was made to fail.")
        if key:
            output, usage = drafting.draft_section(proposal, key, instruction)
        else:
            output, usage = drafting.draft_proposal(proposal)
        _save_result(proposal, job_id, actor, key, output, usage)
    except Exception as error:
        message = (
            error.message
            if isinstance(error, DraftingError)
            else "Drafting stopped unexpectedly. Your text is unchanged."
        )
        _save_failure(proposal, job_id, actor, message, error.__cause__ or error)


def settle_stuck_jobs() -> None:
    """Report a job that was lost, for example in a restart, instead of hiding it."""
    stuck = Proposal.objects.exclude(job_id="").filter(
        job_started_at__lte=timezone.now() - STUCK_AFTER
    )
    for proposal in stuck:
        with transaction.atomic():
            freed = stuck.filter(pk=proposal.pk, job_id=proposal.job_id)
            if freed.update(job_id="", job_started_at=None):
                log_failure(
                    proposal,
                    None,
                    "draft",
                    "Drafting was interrupted. Your text is unchanged. Try again.",
                )


def _owns_job(proposal: Proposal, job_id: str) -> bool:
    """A job older than the limit has lost its turn, so its result is ignored."""
    return (
        proposal.job_id == job_id
        and proposal.status == Proposal.Status.DRAFT
        and is_job_running(proposal)
    )


@transaction.atomic
def _save_result(before: Proposal, job_id, actor, key, output, usage) -> None:
    proposal = lock_proposal(before.pk)
    if not _owns_job(proposal, job_id):
        logger.warning("Ignored a late result for proposal %s", proposal.pk)
        return

    outputs = (
        {key: output} if key else {k: getattr(output, k) for k in drafting.DRAFTED_KEYS}
    )
    for section in proposal.sections.filter(key__in=outputs):
        replace_body(
            section,
            outputs[section.key].body,
            sources=outputs[section.key].sources,
            confirmed_figures=[],
            is_stale=proposal.version != before.version,
        )
    if not key:
        proposal.questions = [q.strip() for q in output.questions if q.strip()]
        proposal.conflicts = [
            {**conflict.model_dump(), "resolved": False}
            for conflict in output.conflicts
        ]
    proposal.job_id, proposal.job_started_at = "", None
    proposal.save()
    if key:
        log_event(
            proposal,
            actor,
            "section_drafted",
            f"Claude rewrote {Section.Key(key).label}",
            **usage,
        )
    else:
        log_event(proposal, actor, "drafted", "Claude drafted the proposal", **usage)


@transaction.atomic
def _save_failure(before: Proposal, job_id, actor, message, cause) -> None:
    proposal = lock_proposal(before.pk)
    if proposal.job_id != job_id:
        return
    Proposal.objects.filter(pk=proposal.pk).update(job_id="", job_started_at=None)
    log_failure(proposal, actor, "draft", message, cause)
