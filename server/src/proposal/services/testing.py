"""Lets a manager make the next PDF, email or drafting step fail, once.

It exists so failure handling can be shown on the live app. It never bypasses a rule.
"""

from ..models import Proposal

STEPS = ("generation", "pdf", "email")


def take_test_failure(proposal_id: int, step: str) -> bool:
    waiting = Proposal.objects.filter(pk=proposal_id, test_failure=step)
    return bool(waiting.update(test_failure=""))
