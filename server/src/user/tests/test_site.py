from django.core.cache import cache
from django.test import TestCase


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
        error = self.client.post("/api/user/login/", data).json()["error"]
        self.assertRegex(error, r"^Too many attempts\. Try again in \d+ seconds?\.$")

    def test_changing_the_forwarded_address_does_not_reset_the_limit(self):
        data = {"username": "a@example.com", "password": "guess"}
        codes = [
            self.client.post(
                "/api/user/login/",
                data,
                headers={"x-forwarded-for": f"10.0.0.{i}, 1.1.1.1"},
            ).status_code
            for i in range(11)
        ]
        self.assertEqual(codes[-1], 429)

    def test_one_blocked_account_does_not_block_another(self):
        for _ in range(11):
            self.client.post("/api/user/login/", {"username": "a@example.com"})
        response = self.client.post("/api/user/login/", {"username": "b@example.com"})
        self.assertEqual(response.status_code, 400)
