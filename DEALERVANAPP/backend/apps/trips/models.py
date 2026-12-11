from django.conf import settings
from django.db import models

from apps.fleet.models import Vehicle


class Trip(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        ABORTED = "ABORTED", "Aborted"
        CANCELLED = "CANCELLED", "Cancelled"

    reference = models.CharField(max_length=40, unique=True)
    driver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_trips")
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="trips")
    outlet = models.ForeignKey(
        "organisation.Outlet",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="trips",
    )
    origin = models.CharField(max_length=200)
    destination = models.CharField(max_length=200)
    purpose = models.TextField()
    scheduled_date = models.DateField()
    start_odometer = models.PositiveIntegerField(null=True, blank=True)
    end_odometer = models.PositiveIntegerField(null=True, blank=True)
    departure_time = models.DateTimeField(null=True, blank=True)
    return_time = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    abort_reason = models.TextField(blank=True)
    cancellation_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="trips_created")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["driver", "status"]),
            models.Index(fields=["vehicle", "status"]),
            models.Index(fields=["scheduled_date", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_odometer__isnull=True) | models.Q(end_odometer__gte=models.F("start_odometer")),
                name="trip_odometer_valid",
            )
        ]


class TripStop(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.PROTECT, related_name="stops")
    sequence = models.PositiveIntegerField()
    location = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    planned_arrival = models.DateTimeField(null=True, blank=True)
    planned_departure = models.DateTimeField(null=True, blank=True)
    actual_arrival = models.DateTimeField(null=True, blank=True)
    actual_departure = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["trip", "sequence"], name="unique_trip_stop_sequence")]


class TripStatusHistory(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.PROTECT, related_name="status_history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    action = models.CharField(max_length=40)
    reason = models.TextField(blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    occurred_at = models.DateTimeField(auto_now_add=True)
