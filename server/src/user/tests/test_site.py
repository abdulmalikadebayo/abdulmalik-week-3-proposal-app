import tempfile
from pathlib import Path

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings


class HealthTests(TestCase):
    def test_health_works_for_a_load_balancer_that_uses_an_ip_address(self):
        response = self.client.get("/api/health/", headers={"host": "10.0.3.7"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class LoginLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_password_guessing_is_slowed_down(self):
        data = {"username": "a@example.com", "password": "guess"}
        codes = [
            self.client.post("/api/user/login/", data).status_code for _ in range(11)
        ]
        self.assertEqual(codes, [400] * 10 + [429])


class FrontendTests(SimpleTestCase):
    def test_every_page_address_loads_the_app(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "index.html").write_text("<div id=root></div>")
            with override_settings(FRONTEND_DIST=Path(folder)):
                for path in ("/", "/proposals/4", "/p/some-token"):
                    response = self.client.get(path)
                    self.assertContains(response, "id=root")
                    self.assertEqual(response["Cache-Control"], "no-cache")

    def test_unknown_api_addresses_do_not_return_a_page(self):
        response = self.client.get("/api/nope/")
        self.assertEqual(response.status_code, 404)

    def test_a_missing_build_is_explained(self):
        with override_settings(FRONTEND_DIST=Path("/nowhere")):
            self.assertContains(self.client.get("/"), "not been built", status_code=404)
