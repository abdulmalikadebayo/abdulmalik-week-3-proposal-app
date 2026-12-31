import os

from django.contrib.auth.models import User
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from user.models import Profile


class Command(BaseCommand):
    help = "Create or update the demo accounts from DEMO_* settings. Safe to repeat."

    accounts = [
        ("SALES", Profile.Role.SALES, "Demo", "Salesperson"),
        ("MANAGER", Profile.Role.MANAGER, "Demo", "Manager"),
    ]

    @staticmethod
    def setting(name: str) -> str:
        value = os.environ.get(name, "").strip()
        if not value:
            raise CommandError(f"{name} is not set.")
        return value

    @transaction.atomic
    def handle(self, *args, **options):
        for prefix, role, first_name, last_name in self.accounts:
            email = self.setting(f"DEMO_{prefix}_EMAIL").lower()
            password = self.setting(f"DEMO_{prefix}_PASSWORD")
            user, created = User.objects.get_or_create(username=email)
            user.email = email
            user.first_name, user.last_name = first_name, last_name
            user.set_password(password)
            user.save()
            Profile.objects.update_or_create(user=user, defaults={"role": role})
            self.stdout.write(f"{'Created' if created else 'Updated'} {email} ({role})")
