from django.conf import settings
from django.db import models

from apps.organisation.models import Outlet


class FieldActivity(models.Model):
    ambassador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="field_activities")
    outlet = models.ForeignKey(Outlet, on_delete=models.PROTECT, related_name="field_activities")
    activity_type = models.CharField(
        max_length=30,
        choices=[
            ("FIELD_VISIT", "Field visit"),
            ("CUSTOMER_DISTRIBUTION", "Customer distribution"),
            ("ACTIVATION_CONFIRMATION", "Activation confirmation"),
        ],
    )
    occurred_at = models.DateTimeField()
    outcome = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    customer_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class DailyActivitySummary(models.Model):
    ambassador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="daily_summaries")
    date = models.DateField()
    outlet = models.ForeignKey(Outlet, on_delete=models.PROTECT)
    visits = models.PositiveIntegerField(default=0)
    distributions = models.PositiveIntegerField(default=0)
    registrations = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ambassador", "outlet", "date"], name="unique_daily_activity_summary")]
