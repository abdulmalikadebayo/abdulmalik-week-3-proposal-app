from unittest.mock import patch

from django.test import TransactionTestCase

from proposal.models import Event
from proposal.services import jobs, workflow
from proposal.services.errors import JobRunning, WorkflowError
from user.models import Profile

from .helpers import make_drafted, make_user
from .races import run_together


class RaceTests(TransactionTestCase):
    def setUp(self):
        self.sales = make_user("sales", Profile.Role.SALES)
        self.proposal = make_drafted(self.sales)

    def test_two_managers_deciding_at_once_make_one_decision(self):
        workflow.submit(self.proposal.pk, self.sales)
        one = make_user("one", Profile.Role.MANAGER)
        two = make_user("two", Profile.Role.MANAGER)
        results = run_together(
            lambda: workflow.decide(self.proposal.pk, one, 1, True, ""),
            lambda: workflow.decide(self.proposal.pk, two, 1, False, "No"),
        )
        self.assertEqual(sum(isinstance(r, WorkflowError) for r in results), 1)
        decisions = Event.objects.filter(kind__in=["approved", "returned"])
        self.assertEqual(decisions.count(), 1)

    def test_two_generate_clicks_at_once_start_one_job(self):
        with patch.object(jobs, "launch") as launch:
            results = run_together(
                *[lambda: jobs.start_job(self.proposal.pk, self.sales)] * 2
            )
        self.assertEqual(sum(isinstance(r, JobRunning) for r in results), 1)
        self.assertEqual(launch.call_count, 1)
