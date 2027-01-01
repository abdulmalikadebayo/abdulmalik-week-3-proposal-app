from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from rest_framework.test import APITestCase

from proposal.models import Proposal, Section
from user.models import Profile

from .helpers import INTAKE, make_pdf, make_user


class IntakeTests(APITestCase):
    def setUp(self):
        self.sales = make_user("sales", Profile.Role.SALES)
        self.other = make_user("other", Profile.Role.SALES)
        self.manager = make_user("manager", Profile.Role.MANAGER)
        self.client.force_authenticate(self.sales)

    def create(self, **changes):
        return self.client.post("/api/proposals/", {**INTAKE, **changes}, format="json")

    def body(self, proposal_id, key):
        return Section.objects.get(proposal_id=proposal_id, key=key).body

    def test_signed_out_users_get_nothing(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/proposals/").status_code, 401)
        self.assertEqual(self.create().status_code, 401)

    def test_a_manager_cannot_create_a_proposal(self):
        self.client.force_authenticate(self.manager)
        response = self.create()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.data, {"error": "Only a salesperson can create proposals."}
        )
        self.assertEqual(self.client.get("/api/proposals/").status_code, 200)

    def test_create_copies_timeline_and_pricing_word_for_word(self):
        response = self.create()
        self.assertEqual(response.status_code, 201)
        proposal_id = response.data["id"]
        self.assertEqual(self.body(proposal_id, "timeline"), "6-8 weeks")
        self.assertEqual(self.body(proposal_id, "pricing"), "₦2.5m")
        self.assertEqual(self.body(proposal_id, "scope"), "")
        self.assertEqual(response.data["status"], "draft")
        self.assertEqual(response.data["events"][0]["kind"], "created")

    def test_required_fields_are_named_in_the_error(self):
        response = self.create(client_email="not-an-email", company_name="  ")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data["fields"]), {"client_email", "company_name"})
        self.assertIn("error", response.data)

    def test_a_call_in_the_future_is_refused(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        response = self.create(date_of_call=tomorrow.isoformat())
        self.assertEqual(
            response.data["fields"],
            {"date_of_call": ["The call cannot be in the future."]},
        )
        today = timezone.localdate().isoformat()
        self.assertEqual(self.create(date_of_call=today).status_code, 201)

    def test_every_field_is_needed(self):
        blank = {field: "" for field in INTAKE} | {"date_of_call": None}
        for response in (
            self.create(**blank),
            self.client.post("/api/proposals/", {}, format="json"),
        ):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(set(response.data["fields"]), set(INTAKE))
        self.assertFalse(Proposal.objects.exists())

    def test_a_field_cannot_be_emptied_later(self):
        url = f"/api/proposals/{self.create().data['id']}/"
        edit = {"version": 1, "proposed_timeline": " "}
        response = self.client.patch(url, edit, format="json")
        self.assertEqual(set(response.data["fields"]), {"proposed_timeline"})

    def test_editing_updates_fixed_sections_and_marks_drafted_ones_stale(self):
        proposal_id = self.create().data["id"]
        Section.objects.filter(proposal_id=proposal_id, key="scope").update(body="Hi")
        response = self.client.patch(
            f"/api/proposals/{proposal_id}/",
            {"version": 1, "estimated_pricing": "₦3m"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(proposal_id, "pricing"), "₦3m")
        stale = Section.objects.filter(proposal_id=proposal_id, is_stale=True)
        self.assertEqual([s.key for s in stale], ["scope"])
        self.assertIn("estimated_pricing", response.data["events"][0]["message"])

    def test_changing_only_the_email_does_not_make_sections_stale(self):
        proposal_id = self.create().data["id"]
        Section.objects.filter(proposal_id=proposal_id, key="scope").update(body="Hi")
        self.client.patch(
            f"/api/proposals/{proposal_id}/",
            {"version": 1, "client_email": "new@brightfoods.example"},
            format="json",
        )
        self.assertFalse(Section.objects.filter(is_stale=True).exists())

    def test_an_edit_from_an_old_tab_is_refused(self):
        url = f"/api/proposals/{self.create().data['id']}/"
        first = {"version": 1, "company_name": "One"}
        second = {"version": 1, "company_name": "Two"}
        self.assertEqual(self.client.patch(url, first, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, second, format="json").status_code, 409)
        self.assertEqual(self.client.get(url).data["company_name"], "One")

    def test_nothing_can_be_edited_once_it_leaves_draft(self):
        proposal_id = self.create().data["id"]
        Proposal.objects.filter(pk=proposal_id).update(status="in_review")
        url = f"/api/proposals/{proposal_id}/"
        edit = self.client.patch(
            url, {"version": 1, "company_name": "X"}, format="json"
        )
        upload = self.client.post(
            f"{url}materials/", {"name": "n", "text": "hello"}, format="json"
        )
        self.assertEqual((edit.status_code, upload.status_code), (409, 409))

    def test_only_the_owner_can_edit_but_colleagues_can_read(self):
        url = f"/api/proposals/{self.create().data['id']}/"
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.patch(url, {"version": 1}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_a_likely_duplicate_is_pointed_out(self):
        first = self.create().data
        second = self.create(client_email="ADA@brightfoods.example").data
        self.assertIsNone(first["possible_duplicate"])
        self.assertEqual(second["possible_duplicate"], first["id"])

    def test_materials_can_be_uploaded_pasted_and_removed(self):
        proposal_id = self.create().data["id"]
        Section.objects.filter(proposal_id=proposal_id, key="scope").update(body="Hi")
        url = f"/api/proposals/{proposal_id}/materials/"
        content = make_pdf("Branch staff retype each order into two systems. " * 9)
        upload = self.client.post(
            url, {"file": SimpleUploadedFile("notes.pdf", content)}, format="multipart"
        )
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(upload.data["materials"][0]["name"], "notes.pdf")
        self.assertTrue(
            Section.objects.get(proposal_id=proposal_id, key="scope").is_stale
        )
        pasted = self.client.post(url, {"text": "Call notes"}, format="json")
        self.assertEqual(len(pasted.data["materials"]), 2)
        gone = self.client.delete(f"{url}{upload.data['materials'][0]['id']}/")
        self.assertEqual([m["name"] for m in gone.data["materials"]], ["Pasted notes"])

    def test_a_bad_upload_is_explained_and_logged(self):
        proposal_id = self.create().data["id"]
        response = self.client.post(
            f"/api/proposals/{proposal_id}/materials/",
            {"file": SimpleUploadedFile("scan.pdf", make_pdf("Page 1"))},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("scan", response.data["error"])
        self.assertTrue(response.data["reference"])
        events = self.client.get(f"/api/proposals/{proposal_id}/").data["events"]
        self.assertEqual(events[0]["reference"], response.data["reference"])

    def test_the_list_can_be_filtered_by_status(self):
        self.create()
        self.assertEqual(len(self.client.get("/api/proposals/").data), 1)
        self.assertEqual(len(self.client.get("/api/proposals/?status=sent").data), 0)

    def test_an_unknown_proposal_is_a_json_404(self):
        response = self.client.get("/api/proposals/9999/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.data)
