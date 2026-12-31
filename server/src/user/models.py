from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    class Meta:
        verbose_name = "Profile"
        verbose_name_plural = "Profiles"

    class Role(models.TextChoices):
        SALES = "sales", "Sales"
        MANAGER = "manager", "Manager"

    user = models.OneToOneField(User, on_delete=models.CASCADE)

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SALES)

    def __str__(self):
        return self.user.username
