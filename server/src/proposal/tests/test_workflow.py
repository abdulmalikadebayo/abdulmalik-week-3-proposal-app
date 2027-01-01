from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.utils import timezone

from rest_framework.test import APITestCase

from proposal.models import Proposal, Section
from proposal.services import intake
from user.models import Profile

from .helpers import INTAKE, make_approved, make_drafted, make_user


class WorkflowTestCase(APITestCase):
    def setUp(self):
        self.sales = make_user("sales", Profile.Role.SALES)
        self.manager = make_user("manager", Profile.Role.MANAGER)
        self.proposal = make_drafted(self.sales)

    def post(self, user, path, data=None, proposal=None):
        self.client.force_authenticate(user)
        pk = (proposal or self.proposal).pk
        return self.client.post(
            f"/api/proposals/{pk}/{path}/", data or {}, format="json"
        )

    def decide(self, user, decision="approve", revision=1, comment=""):
        data = {"decision": decision, "revision": revision, "comment": comment}
        return self.post(user, "decision", data)

    def status(self):
        return Proposal.objects.get(pk=self.proposal.pk).status

    def edit(self, key, **changes):
        Section.objects.filter(proposal=self.proposal, key=key).update(**changes)


class BlockerTests(WorkflowTestCase):
    def assertBlocked(self, *codes):
        response = self.post(self.sales, "submit")
        self.assertEqual(response.status_code, 409)
        self.assertEqual([b["code"] for b in response.data["blockers"]], list(codes))
        self.assertEqual(self.status(), "draft")
        return response.data["blockers"]

    def test_a_complete_proposal_can_be_submitted(self):
        response = self.post(self.sales, "submit")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "in_review")
        self.assertEqual(response.data["revision"], 1)

    def test_an_undrafted_section_blocks(self):
        self.edit("scope", body="")
        self.assertBlocked("not_drafted")

    def test_a_blank_form_field_blocks_and_names_itself(self):
        Proposal.objects.update(estimated_pricing="")
        self.edit("pricing", body="")
        self.assertIn("pricing", self.assertBlocked("missing")[0]["message"].lower())

    def test_a_marked_gap_blocks(self):
        self.edit("scope", body="Covers [To be confirmed: which branches].")
        self.assertBlocked("missing")

    def test_gaps_are_caught_however_they_are_written(self):
        for text in ("Covers (to be confirmed: branches)", "Users: TBC", "tbd"):
            with self.subTest(text):
                self.edit("scope", body=text)
                self.assertBlocked("missing")

    def test_a_gap_typed_into_pricing_blocks_too(self):
        Proposal.objects.update(estimated_pricing="[To be confirmed: price]")
        self.edit("pricing", body="[To be confirmed: price]")
        self.assertEqual(self.assertBlocked("missing")[0]["section"], "pricing")

    def test_an_invented_figure_blocks_until_confirmed(self):
        self.edit("approach", body="This saves 45% of your time.")
        self.assertEqual(self.assertBlocked("figure")[0]["figure"], "45%")
        wrong = self.post(self.sales, "sections/approach/confirm", {"figure": "46%"})
        self.assertEqual(wrong.status_code, 409)
        self.post(self.sales, "sections/approach/confirm", {"figure": "45%"})
        response = self.post(self.sales, "submit")
        self.assertEqual(response.status_code, 200)
        self.client.force_authenticate(self.manager)
        seen = self.client.get(f"/api/proposals/{self.proposal.pk}/").data
        approach = next(s for s in seen["sections"] if s["key"] == "approach")
        self.assertEqual(approach["confirmed_figures"], ["45%"])

    def test_a_figure_from_a_material_is_accepted(self):
        intake.add_material(self.proposal.pk, self.sales, "a.txt", "Errors cost 45%")
        self.edit("approach", body="Errors cost you 45%.", is_stale=False)
        Section.objects.update(is_stale=False)
        self.assertEqual(self.post(self.sales, "submit").status_code, 200)

    def test_an_out_of_date_section_blocks_until_checked(self):
        self.edit("scope", is_stale=True)
        self.assertBlocked("stale")
        self.post(self.sales, "sections/scope/confirm")
        self.assertEqual(self.post(self.sales, "submit").status_code, 200)

    def test_changing_the_field_in_the_form_settles_its_conflict(self):
        conflict = {
            "field": "estimated_pricing",
            "form_value": "₦2.5m",
            "material_name": "Notes",
            "material_value": "₦4m",
            "resolved": False,
        }
        other = {**conflict, "field": "proposed_timeline"}
        Proposal.objects.update(conflicts=[conflict, other])
        self.client.force_authenticate(self.sales)
        response = self.client.patch(
            f"/api/proposals/{self.proposal.pk}/",
            {"version": self.proposal.version, "estimated_pricing": "₦4m"},
            format="json",
        )
        self.assertEqual(
            [c["resolved"] for c in response.data["conflicts"] if "field" in c],
            [True, False],
        )

    def test_characters_the_pdf_cannot_show_block_and_are_named(self):
        self.edit("scope", body="At least ≥ 12 branches 🎉")
        message = self.assertBlocked("characters")[0]["message"]
        self.assertIn("≥", message)
        self.assertIn("🎉", message)

    def test_common_names_and_currencies_are_not_blocked(self):
        self.edit("scope", body="Ọláyínká’s café – €, £, ₦ “quoted” …\n- 12 branches")
        self.assertEqual(self.post(self.sales, "submit").status_code, 200)

    def test_a_small_price_change_does_not_settle_a_conflict(self):
        conflict = {
            "field": "estimated_pricing",
            "form_value": "$12,000",
            "material_name": "Notes",
            "material_value": "$10,000 budget",
            "resolved": True,
            "kept": True,
        }
        Proposal.objects.update(conflicts=[conflict])
        self.client.force_authenticate(self.sales)
        for price, resolved in (("$12,001", False), ("$10,000", True)):
            response = self.client.patch(
                f"/api/proposals/{self.proposal.pk}/",
                {"version": Proposal.objects.get().version, "estimated_pricing": price},
                format="json",
            )
            saved = response.data["conflicts"][0]
            self.assertEqual(
                (saved["form_value"], saved["resolved"]), (price, resolved)
            )
            self.assertFalse(saved["kept"])

    def test_a_conflict_blocks_until_resolved(self):
        conflict = {
            "field": "estimated_pricing",
            "form_value": "₦2.5m",
            "material_value": "₦4m",
            "material_name": "notes.txt",
            "resolved": False,
        }
        Proposal.objects.update(conflicts=[conflict])
        self.assertIn("₦4m", self.assertBlocked("conflict")[0]["message"])
        self.assertEqual(self.post(self.sales, "conflicts/5/resolve").status_code, 404)
        self.post(self.sales, "conflicts/0/resolve")
        response = self.post(self.sales, "submit")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["conflicts"][0]["kept"])

    def test_a_running_job_blocks(self):
        Proposal.objects.update(job_id="x", job_started_at=timezone.now())
        self.assertBlocked("job_running")


class EditingTests(WorkflowTestCase):
    def save(self, body, version, key="scope"):
        self.client.force_authenticate(self.sales)
        return self.client.patch(
            f"/api/proposals/{self.proposal.pk}/sections/{key}/",
            {"body": body, "version": version},
            format="json",
        )

    def test_a_save_from_an_old_tab_is_refused_and_shows_the_current_text(self):
        version = Section.objects.get(proposal=self.proposal, key="scope").version
        self.assertEqual(self.save("First tab", version).status_code, 200)
        response = self.save("Second tab", version)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["current"], "First tab")

    def test_old_text_can_be_restored(self):
        section = Section.objects.get(proposal=self.proposal, key="scope")
        original = section.body
        self.save("Changed", section.version)
        old = section.versions.first()
        response = self.post(
            self.sales, "sections/scope/restore", {"version_id": old.pk}
        )
        self.assertEqual(response.status_code, 200)
        section.refresh_from_db()
        self.assertEqual(section.body, original)
        self.assertTrue(section.is_stale)

    def test_pricing_and_timeline_are_edited_in_the_form_only(self):
        self.assertEqual(self.save("₦1", 1, key="pricing").status_code, 400)

    def test_an_empty_body_is_refused(self):
        self.assertEqual(self.save("  ", 2).status_code, 400)

    def test_sections_are_locked_after_submission(self):
        self.post(self.sales, "submit")
        self.assertEqual(self.save("Sneaky", 2).status_code, 409)


class ApprovalTests(WorkflowTestCase):
    def test_a_manager_approves(self):
        self.post(self.sales, "submit")
        response = self.decide(self.manager)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "approved")
        self.assertEqual(response.data["approver"], "manager@demo.com")

    def test_a_salesperson_cannot_approve(self):
        self.post(self.sales, "submit")
        self.assertEqual(self.decide(self.sales).status_code, 403)
        self.assertEqual(self.status(), "in_review")

    def test_a_manager_cannot_approve_their_own_proposal(self):
        self.proposal = make_drafted(self.manager)
        self.post(self.manager, "submit")
        self.assertEqual(self.decide(self.manager).status_code, 409)
        self.assertEqual(self.status(), "in_review")

    def test_a_draft_cannot_be_approved(self):
        self.assertEqual(self.decide(self.manager, revision=0).status_code, 409)

    def test_returning_needs_a_comment_and_unlocks_editing(self):
        self.post(self.sales, "submit")
        self.assertEqual(self.decide(self.manager, "return").status_code, 400)
        response = self.decide(self.manager, "return", comment="Fix the scope")
        self.assertEqual(response.data["status"], "draft")
        self.assertIn("Fix the scope", response.data["events"][0]["message"])

    def test_an_unknown_decision_is_refused(self):
        self.post(self.sales, "submit")
        self.assertEqual(self.decide(self.manager, "maybe").status_code, 400)
        self.assertEqual(self.status(), "in_review")

    def test_a_withdrawn_or_older_version_cannot_be_approved(self):
        self.post(self.sales, "submit")
        self.post(self.sales, "withdraw")
        self.assertEqual(self.decide(self.manager).status_code, 409)
        self.post(self.sales, "submit")
        self.assertEqual(self.decide(self.manager, revision=1).status_code, 409)
        self.assertEqual(self.decide(self.manager, revision=2).status_code, 200)

    def test_withdrawing_after_approval_needs_a_new_approval(self):
        self.post(self.sales, "submit")
        self.decide(self.manager)
        response = self.post(self.sales, "withdraw")
        self.assertEqual(
            (response.data["status"], response.data["approver"]), ("draft", "")
        )

    def test_no_status_change_without_its_log_entry(self):
        self.client.raise_request_exception = False
        with (
            patch(
                "proposal.services.workflow.log_event", side_effect=RuntimeError("disk")
            ),
            self.assertLogs("koya_proposals", "ERROR"),
        ):
            response = self.post(self.sales, "submit")
        self.assertEqual(response.status_code, 500)
        self.assertTrue(response.data["reference"])
        self.assertEqual(self.status(), "draft")

    def test_the_database_itself_refuses_an_unapproved_send(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Proposal.objects.filter(pk=self.proposal.pk).update(status="sent")

    def test_actions_offered_match_the_role_and_status(self):
        def actions(user):
            self.client.force_authenticate(user)
            url = f"/api/proposals/{self.proposal.pk}/"
            return set(self.client.get(url).data["actions"])

        self.assertEqual(actions(self.sales), {"edit", "submit"})
        self.assertEqual(actions(self.manager), {"test_failure"})
        self.post(self.sales, "submit")
        self.assertEqual(actions(self.sales), {"withdraw", "notify"})
        self.assertEqual(actions(self.manager), {"decide", "test_failure"})
        self.decide(self.manager)
        self.assertEqual(actions(self.sales), {"send", "withdraw"})
        self.assertEqual(actions(self.manager), {"link", "test_failure"})


class RevisionTests(WorkflowTestCase):
    def test_a_revision_is_a_new_draft_and_the_original_never_changes(self):
        original = make_approved(
            self.sales, self.manager, client_email="other@client.example"
        )
        intake_before = original.snapshot
        self.assertEqual(
            self.post(self.sales, "revise", proposal=original).status_code, 409
        )
        Proposal.objects.filter(pk=original.pk).update(status="sent")
        response = self.post(self.sales, "revise", proposal=original)
        self.assertEqual(response.status_code, 201)
        copy = Proposal.objects.get(pk=response.data["id"])
        original.refresh_from_db()
        self.assertEqual(
            (copy.status, copy.approver, copy.revision), ("draft", None, 0)
        )
        self.assertEqual(copy.revised_from, original)
        self.assertNotEqual(copy.client_token, original.client_token)
        self.assertEqual(copy.company_name, INTAKE["company_name"])
        self.assertEqual(
            list(copy.sections.values_list("key", "body")),
            list(original.sections.values_list("key", "body")),
        )
        self.assertIsNone(response.data["possible_duplicate"])
        self.assertEqual((original.status, original.snapshot), ("sent", intake_before))

    def test_a_sent_proposal_has_one_revision_at_a_time(self):
        original = make_approved(self.sales, self.manager)
        Proposal.objects.filter(pk=original.pk).update(status="sent")
        copy = self.post(self.sales, "revise", proposal=original).data["id"]
        response = self.post(self.sales, "revise", proposal=original)
        self.assertEqual(response.status_code, 409)
        self.assertIn(f"#{copy}", response.data["error"])

    def test_a_revision_keeps_what_the_manager_needs_to_know(self):
        original = make_approved(self.sales, self.manager)
        kept = {"field": "estimated_pricing", "resolved": True, "kept": True}
        Proposal.objects.filter(pk=original.pk).update(
            status="sent", conflicts=[kept], questions=["Who signs?"]
        )
        response = self.post(self.sales, "revise", proposal=original)
        self.assertEqual(response.data["conflicts"], [kept])
        self.assertEqual(response.data["questions"], ["Who signs?"])
