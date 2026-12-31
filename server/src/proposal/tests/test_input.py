import json

from user.models import Profile

from .helpers import make_user
from .test_workflow import WorkflowTestCase


class MalformedInputTests(WorkflowTestCase):
    """Bad input is refused with a reason. It never becomes a server error."""

    def raw(self, path, body, method="post"):
        self.client.force_authenticate(self.sales)
        return getattr(self.client, method)(
            path, data=body, content_type="application/json"
        )

    def test_bodies_that_are_not_objects_are_refused(self):
        base = f"/api/proposals/{self.proposal.pk}/"
        paths = [
            "/api/user/login/",
            "/api/proposals/",
            f"{base}materials/",
            f"{base}sections/scope/confirm/",
            f"{base}sections/scope/restore/",
            f"{base}sections/scope/regenerate/",
            f"{base}resolve-send/",
        ]
        for path in paths:
            for body in ("[]", '["a"]', '"x"', "5", "null", "{"):
                with self.subTest(path=path, body=body):
                    response = self.raw(path, body)
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("error", response.json())

    def test_text_fields_accept_only_text(self):
        url = f"/api/proposals/{self.proposal.pk}/sections/scope/"
        for value in ({"a": 1}, ["a"], 5, True):
            body = json.dumps({"body": value, "version": 2})
            with self.subTest(value=value):
                self.assertEqual(self.raw(url, body, "patch").status_code, 400)

    def test_characters_the_database_refuses_are_removed(self):
        url = f"/api/proposals/{self.proposal.pk}/sections/scope/"
        body = '{"body": "A\\u0000B\\ud800C", "version": 2}'
        response = self.raw(url, body, "patch")
        self.assertEqual(response.status_code, 200)
        scope = next(s for s in response.data["sections"] if s["key"] == "scope")
        self.assertEqual(scope["body"], "ABC")

    def test_null_characters_elsewhere_are_harmless(self):
        login = self.client.post(
            "/api/user/login/", {"username": "a\x00", "password": "b"}
        )
        self.assertEqual(login.status_code, 400)
        self.client.force_authenticate(self.sales)
        listing = self.client.get("/api/proposals/?status=%00")
        self.assertEqual((listing.status_code, len(listing.data)), (200, 0))

    def test_another_salesperson_can_change_nothing(self):
        other = make_user("other", Profile.Role.SALES)
        for path in (
            "generate",
            "submit",
            "withdraw",
            "send",
            "revise",
            "notify",
            "resolve-send",
            "conflicts/0/resolve",
            "sections/scope/confirm",
            "materials",
        ):
            with self.subTest(path):
                self.assertEqual(self.post(other, path).status_code, 403)
