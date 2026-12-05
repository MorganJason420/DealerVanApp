from common.private_storage import private_document_storage
from common.validators import validate_document
from django.conf import settings
from django.db import models


# Create your models here.
class Document(models.Model):
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    file = models.FileField(
        upload_to="documents/%Y/%m/",
        storage=private_document_storage,
        validators=[validate_document],
    )
    mime_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documents_uploaded")
    is_deleted = models.BooleanField(default=False)
    vehicle = models.ForeignKey("fleet.Vehicle", null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    trip = models.ForeignKey("trips.Trip", null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    expense = models.ForeignKey("expenses.Expense", null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    incident = models.ForeignKey("fleet.VehicleIncident", null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class DocumentVersion(models.Model):
    document = (
        models.ForeignKey(Document, on_close=models.CASCADE, related_name="versions")
        if False
        else models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    )
    file = models.FileField(
        upload_to="document-versions/%Y/%m/",
        storage=private_document_storage,
        validators=[validate_document],
    )
    version = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=300)
    mime_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
