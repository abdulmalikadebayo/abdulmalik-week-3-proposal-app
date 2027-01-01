from django.contrib.auth.models import User
from django.core.cache import cache

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from user.models import Profile


class LoginTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="sales@demo.com", email="sales@demo.com", password="a-good-pass-1"
        )
        Profile.objects.create(user=self.user, role=Profile.Role.SALES)

    def login(self, username, password, **extra):
        return self.client.post(
            "/api/user/login/",
            {"username": username, "password": password, **extra},
            format="json",
        )

    def test_login_ignores_case_and_spaces_in_the_email(self):
        response = self.login(" Sales@Demo.com ", "a-good-pass-1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["profile"]["role"], "sales")
        self.assertEqual(response.data["profile"]["user"]["email"], "sales@demo.com")

    def test_login_creates_a_missing_token(self):
        self.assertFalse(Token.objects.exists())
        response = self.login("sales@demo.com", "a-good-pass-1")
        self.assertEqual(response.data["token"], Token.objects.get().key)

    def test_wrong_password_is_refused(self):
        response = self.login("sales@demo.com", "nope")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data, {"error": "Invalid username or password"})

    def test_missing_password_is_refused(self):
        response = self.client.post("/api/user/login/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    def test_user_without_a_profile_gets_a_clear_error(self):
        User.objects.create_user(username="bare@demo.com", password="a-good-pass-1")
        response = self.login("bare@demo.com", "a-good-pass-1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.data["error"])

    def test_choosing_the_matching_role_signs_in(self):
        response = self.login("sales@demo.com", "a-good-pass-1", role="sales")
        self.assertEqual(response.status_code, 200)

    def test_choosing_the_other_role_names_the_right_one(self):
        response = self.login("sales@demo.com", "a-good-pass-1", role="manager")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data,
            {"error": "This is a Sales account. Choose Sales to sign in."},
        )

    def test_a_wrong_password_does_not_reveal_the_role(self):
        response = self.login("sales@demo.com", "nope", role="manager")
        self.assertEqual(response.data, {"error": "Invalid username or password"})

    def test_profile_needs_a_token(self):
        self.assertEqual(self.client.get("/api/user/profile/").status_code, 401)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/user/profile/").data["role"], "sales")

    def test_public_registration_does_not_exist(self):
        response = self.client.post("/api/user/register/", {}, format="json")
        self.assertEqual(response.status_code, 404)
