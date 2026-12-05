from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    class Classification(models.TextChoices):
        BUSINESS = "BUSINESS", "Business"
        SECURITY = "SECURITY", "Security"
        ADMINISTRATION = "ADMINISTRATION", "Administration"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_events")
    action = models.CharField(max_length=100)
    target_table = models.CharField(max_length=100)
    target_id = models.CharField(max_length=64)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    classification = models.CharField(max_length=20, choices=Classification.choices)
    success = models.BooleanField(default=True)
    message = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["target_table", "target_id", "created_at"]), models.Index(fields=["classification", "created_at"])]
