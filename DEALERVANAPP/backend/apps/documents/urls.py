import hashlib
from pathlib import Path

import magic
from common.permissions import IsActiveUser, IsAdministrator
from common.validators import validate_document
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files import File
from django.db import transaction
from django.http import FileResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.routers import DefaultRouter

from apps.audit.models import AuditEvent

from .models import Document, DocumentVersion


def _file_metadata(uploaded):
    uploaded.seek(0)
    checksum = hashlib.sha256(uploaded.read()).hexdigest()
    uploaded.seek(0)
    mime_type = magic.from_buffer(uploaded.read(2048), mime=True)
    uploaded.seek(0)
    return mime_type, uploaded.size, checksum


def _record_document_audit(actor, document, action, before, after, reason=""):
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_table=document._meta.label_lower,
        target_id=str(document.pk),
        before=before,
        after=after,
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


class DocumentUploadField(serializers.FileField):
    def to_internal_value(self, data):
        uploaded = super().to_internal_value(data)
        try:
            validate_document(uploaded)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return uploaded


class DocumentSerializer(serializers.ModelSerializer):
    file = DocumentUploadField(write_only=True, required=True)
    file_name = serializers.SerializerMethodField()
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)
    download_url = serializers.SerializerMethodField()
    version_count = serializers.IntegerField(source="versions.count", read_only=True)

    class Meta:
        model = Document
        fields = [
            "id",
            "title",
            "category",
            "file",
            "file_name",
            "mime_type",
            "size",
            "checksum",
            "uploaded_by",
            "uploaded_by_name",
            "vehicle",
            "trip",
            "expense",
            "incident",
            "download_url",
            "version_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uploaded_by",
            "mime_type",
            "size",
            "checksum",
            "created_at",
            "updated_at",
        ]

    def get_file_name(self, document):
        return Path(document.file.name).name

    def get_download_url(self, document):
        return reverse(
            "document-download",
            kwargs={"pk": document.pk},
        )

    def validate(self, attrs):
        request = self.context["request"]
        if request.user.role != "ADMINISTRATOR" and any(
            attrs.get(field)
            for field in ("vehicle", "trip", "expense", "incident")
        ):
            raise serializers.ValidationError(
                "Only Administrators may associate a document with an operational record."
            )
        return attrs


class DocumentVersionSerializer(serializers.ModelSerializer):
    file_name = serializers.SerializerMethodField()
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)

    class Meta:
        model = DocumentVersion
        fields = [
            "id",
            "version",
            "file_name",
            "mime_type",
            "size",
            "checksum",
            "uploaded_by",
            "uploaded_by_name",
            "reason",
            "created_at",
        ]

    def get_file_name(self, version):
        return Path(version.file.name).name


class DocumentReplaceSerializer(serializers.Serializer):
    file = DocumentUploadField()
    reason = serializers.CharField(max_length=300, allow_blank=False)

    def validate_reason(self, value):
        reason = value.strip()
        if not reason:
            raise serializers.ValidationError("Provide a reason for replacing the document.")
        return reason


class DocumentViewSet(viewsets.ModelViewSet):
    queryset = Document.objects.filter(is_deleted=False).select_related(
        "uploaded_by",
        "vehicle",
        "trip",
        "expense",
        "incident",
    ).prefetch_related("versions")
    serializer_class = DocumentSerializer
    permission_classes = [IsActiveUser]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["category", "vehicle", "trip", "expense", "incident"]
    search_fields = ["title", "category"]
    ordering_fields = ["title", "category", "size", "created_at", "updated_at"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role == "ADMINISTRATOR":
            return queryset
        return queryset.filter(uploaded_by=self.request.user)

    @transaction.atomic
    def perform_create(self, serializer):
        uploaded = serializer.validated_data["file"]
        mime_type, size, checksum = _file_metadata(uploaded)
        document = serializer.save(
            uploaded_by=self.request.user,
            mime_type=mime_type,
            size=size,
            checksum=checksum,
        )
        _record_document_audit(
            self.request.user,
            document,
            "DOCUMENT_CREATED",
            None,
            {
                "title": document.title,
                "category": document.category,
                "mime_type": mime_type,
                "size": size,
                "checksum": checksum,
            },
        )

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        document = self.get_object()
        try:
            document.file.open("rb")
        except FileNotFoundError as error:
            raise NotFound("The stored document file is unavailable.") from error
        return FileResponse(
            document.file,
            as_attachment=True,
            filename=Path(document.file.name).name,
            content_type=document.mime_type or "application/octet-stream",
        )

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        document = self.get_object()
        versions = document.versions.select_related("uploaded_by").order_by("version")
        return Response(DocumentVersionSerializer(versions, many=True).data)

    @action(
        detail=True,
        methods=["get"],
        url_path=r"versions/(?P<version_id>[^/.]+)/download",
    )
    def download_version(self, request, pk=None, version_id=None):
        document = self.get_object()
        try:
            version = document.versions.get(pk=version_id)
        except DocumentVersion.DoesNotExist as error:
            raise NotFound("Document version not found.") from error
        try:
            version.file.open("rb")
        except FileNotFoundError as error:
            raise NotFound("The stored document version is unavailable.") from error
        return FileResponse(
            version.file,
            as_attachment=True,
            filename=Path(version.file.name).name,
            content_type=version.mime_type or "application/octet-stream",
        )

    @action(
        detail=True,
        methods=["post"],
        parser_classes=[MultiPartParser, FormParser],
    )
    @transaction.atomic
    def replace(self, request, pk=None):
        document = Document.objects.select_for_update().get(pk=self.get_object().pk)
        if request.user.role != "ADMINISTRATOR" and document.uploaded_by_id != request.user.pk:
            raise serializers.ValidationError("You may only replace your own documents.")
        serializer = DocumentReplaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = serializer.validated_data["file"]
        reason = serializer.validated_data["reason"]
        mime_type, size, checksum = _file_metadata(uploaded)

        document.file.open("rb")
        previous_file = File(document.file, name=Path(document.file.name).name)
        version = DocumentVersion(
            document=document,
            version=(document.versions.order_by("-version").values_list("version", flat=True).first() or 0) + 1,
            uploaded_by=request.user,
            reason=reason,
            mime_type=document.mime_type,
            size=document.size,
            checksum=document.checksum,
        )
        version.file.save(previous_file.name, previous_file, save=False)
        document.file.close()
        version.save()

        before = {
            "file_name": Path(document.file.name).name,
            "mime_type": document.mime_type,
            "size": document.size,
            "checksum": document.checksum,
        }
        document.file = uploaded
        document.mime_type = mime_type
        document.size = size
        document.checksum = checksum
        document.save(
            update_fields=["file", "mime_type", "size", "checksum", "updated_at"]
        )
        _record_document_audit(
            request.user,
            document,
            "DOCUMENT_REPLACED",
            before,
            {
                "file_name": Path(document.file.name).name,
                "mime_type": mime_type,
                "size": size,
                "checksum": checksum,
                "version": version.version,
            },
            reason,
        )
        return Response(DocumentSerializer(document, context={"request": request}).data)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAdministrator],
    )
    @transaction.atomic
    def delete_controlled(self, request, pk=None):
        document = self.get_object()
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise serializers.ValidationError({"reason": "A deletion reason is required."})
        before = {"is_deleted": document.is_deleted}
        document.is_deleted = True
        document.save(update_fields=["is_deleted", "updated_at"])
        _record_document_audit(
            request.user,
            document,
            "DOCUMENT_DELETED",
            before,
            {"is_deleted": True},
            reason,
        )
        return Response({"detail": "Document deleted."})


router = DefaultRouter()
router.register("", DocumentViewSet, basename="document")
urlpatterns = router.urls
