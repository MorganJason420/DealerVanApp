from django.conf import settings
from django.db import models

from apps.organisation.models import Outlet


class Vehicle(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        ASSIGNED = "ASSIGNED", "Assigned"
        ON_TRIP = "ON_TRIP", "On trip"
        UNDER_MAINTENANCE = "UNDER_MAINTENANCE", "Under maintenance"
        OUT_OF_SERVICE = "OUT_OF_SERVICE", "Out of service"
        RETIRED = "RETIRED", "Retired"

    registration_number = models.CharField(max_length=30, unique=True)
    make = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    year = models.PositiveIntegerField()
    vehicle_type = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE)
    current_odometer = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.registration_number = self.registration_number.strip().upper()
        super().save(*args, **kwargs)


class VehicleOutletAssignment(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="outlet_assignments")
    outlet = models.ForeignKey(Outlet, on_delete=models.PROTECT, related_name="vehicle_assignments")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["vehicle", "effective_from", "effective_to"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="vehicle_outlet_assignment_valid_dates",
            )
        ]


class VehicleDriverAssignment(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="driver_assignments")
    driver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="vehicle_assignments")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["vehicle", "effective_from", "effective_to"]),
            models.Index(fields=["driver", "effective_from", "effective_to"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="vehicle_driver_assignment_valid_dates",
            )
        ]


class VehicleStatusHistory(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="status_history")
    status = models.CharField(max_length=20)
    reason = models.CharField(max_length=300)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    occurred_at = models.DateTimeField(auto_now_add=True)


class MaintenanceRecord(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="maintenance_records")
    record_type = models.CharField(max_length=30, choices=[("SERVICE", "Servicing"), ("REPAIR", "Repair")])
    description = models.TextField()
    odometer = models.PositiveIntegerField(null=True, blank=True)
    service_date = models.DateField()
    next_service_date = models.DateField(null=True, blank=True)
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class ComplianceRecord(models.Model):
    class Category(models.TextChoices):
        COMPLIANCE = "COMPLIANCE", "Compliance"
        INSURANCE = "INSURANCE", "Insurance"
        INSPECTION = "INSPECTION", "Inspection"
        LICENSING = "LICENSING", "Licensing"

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="compliance_records")
    category = models.CharField(max_length=20, choices=Category.choices)
    reference = models.CharField(max_length=100, blank=True)
    issue_date = models.DateField()
    expiry_date = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class VehicleIncident(models.Model):
    class Type(models.TextChoices):
        ACCIDENT = "ACCIDENT", "Accident"
        BREAKDOWN = "BREAKDOWN", "Breakdown"
        DAMAGE = "DAMAGE", "Tyre or vehicle damage"
        THEFT = "THEFT", "Theft or security incident"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        REPORTED = "REPORTED", "Reported"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        ACTION_REQUIRED = "ACTION_REQUIRED", "Action required"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="incidents")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="incidents_reported")
    incident_type = models.CharField(max_length=20, choices=Type.choices)
    description = models.TextField()
    occurred_at = models.DateTimeField()
    location = models.CharField(max_length=300)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REPORTED)
    is_serious = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class IncidentHistory(models.Model):
    incident = models.ForeignKey(VehicleIncident, on_delete=models.PROTECT, related_name="history")
    status = models.CharField(max_length=20)
    action = models.TextField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
