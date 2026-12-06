import re

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models


def normalize_phone(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if digits.startswith("254"):
        return "+" + digits
    if digits.startswith("0"):
        digits = "254" + digits[1:]
    return "+" + digits if digits else ""


class UserManager(BaseUserManager):
    def create_user(self, phone, password=None, role="DRIVER", **extra):
        if not phone:
            raise ValueError("A phone number is required")
        phone = normalize_phone(phone)
        user = self.model(phone=phone, role=role, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra):
        extra.setdefault("role", "ADMINISTRATOR")
        extra.setdefault("status", "ACTIVE")
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        ADMINISTRATOR = "ADMINISTRATOR", "Administrator"
        BRAND_AMBASSADOR = "BRAND_AMBASSADOR", "Brand Ambassador"
        DRIVER = "DRIVER", "Driver"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"
        DEACTIVATED = "DEACTIVATED", "Deactivated"

    phone = models.CharField(max_length=20, unique=True)
    full_name = models.CharField(max_length=200)
    role = models.CharField(max_length=20, choices=Role.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = UserManager()
    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = ["full_name", "role"]

    def clean(self):
        super().clean()
        self.phone = normalize_phone(self.phone)
        if not re.fullmatch(r"\+?[1-9][0-9]{7,14}", self.phone):
            raise ValidationError({"phone": "Enter a valid international phone number."})

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} ({self.phone})"
