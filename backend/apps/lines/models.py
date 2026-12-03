from django.conf import settings
from django.db import models


def normalize_serial(value):
    return str(value or "").strip().upper()


class LineBatch(models.Model):
    name = models.CharField(max_length=150, unique=True)
    reference = models.CharField(max_length=100, unique=True)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_batches")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Line(models.Model):
    class Status(models.TextChoices):
        IN_STOCK = "IN_STOCK", "In stock"
        ALLOCATED = "ALLOCATED", "Allocated"
        REGISTERED = "REGISTERED", "Registered"
        DEACTIVATED = "DEACTIVATED", "Deactivated"

    serial_number = models.CharField(max_length=100, unique=True)
    batch = models.ForeignKey(LineBatch, on_delete=models.PROTECT, related_name="lines")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_STOCK)
    allocated_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="allocated_lines"
    )
    activated_at = models.DateTimeField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.serial_number = normalize_serial(self.serial_number)
        super().save(*args, **kwargs)


class LineAllocation(models.Model):
    line = models.ForeignKey(Line, on_delete=models.PROTECT, related_name="allocations")
    ambassador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_allocations")
    allocated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_allocations_made")
    effective_from = models.DateTimeField()
    effective_to = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LineRegistration(models.Model):
    line = models.OneToOneField(Line, on_delete=models.PROTECT, related_name="registration")
    registered_by = (
        models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
        if False
        else models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_registrations")
    )
    customer_name = models.CharField(max_length=200, blank=True)
    customer_phone = models.CharField(max_length=20, blank=True)
    activation_confirmed = models.BooleanField(default=False)
    registered_at = models.DateTimeField(auto_now_add=True)
