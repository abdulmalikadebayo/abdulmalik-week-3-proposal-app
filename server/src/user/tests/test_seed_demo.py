from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase

SETTINGS = {
    "DEMO_SALES_EMAIL": "Sales@Example.com",
    "DEMO_SALES_PASSWORD": "sales-pass-123",
    "DEMO_MANAGER_EMAIL": "manager@example.com",
    "DEMO_MANAGER_PASSWORD": "manager-pass-123",
}


class SeedDemoTests(TestCase):
    def seed(self, **changes):
        output = StringIO()
        with patch.dict("os.environ", {**SETTINGS, **changes}):
            call_command("seed_demo", stdout=output)
        return output.getvalue()

    def test_creates_one_account_per_role_and_can_run_again(self):
        self.seed()
        output = self.seed(DEMO_SALES_PASSWORD="new-sales-pass-1")
        self.assertEqual(User.objects.count(), 2)
        sales = User.objects.get(username="sales@example.com")
        self.assertEqual(sales.profile.role, "sales")
        self.assertFalse(sales.is_staff)
        self.assertTrue(sales.check_password("new-sales-pass-1"))
        manager = User.objects.get(username="manager@example.com")
        self.assertEqual(manager.profile.role, "manager")
        self.assertNotIn("new-sales-pass-1", output)

    def test_missing_settings_change_nothing(self):
        with self.assertRaises(CommandError):
            self.seed(DEMO_MANAGER_PASSWORD="")
        self.assertEqual(User.objects.count(), 0)
