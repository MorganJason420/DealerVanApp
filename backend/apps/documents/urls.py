from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from .models import Document, DocumentVersion


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = "__all__"
        read_only_fields = ["uploaded_by", "mime_type", "size", "checksum", "is_deleted", "created_at", "updated_at"]


class DocumentViewSet(viewsets.ModelViewSet):
    queryset = Document.objects.filter(is_deleted=False)
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == "ADMINISTRATOR":
            return super().get_queryset()
        return super().get_queryset().filter(uploaded_by=user)

    def perform_create(self, serializer):
        uploaded = serializer.validated_data["file"]
        import hashlib

        uploaded.seek(0)
        digest = hashlib.sha256(uploaded.read()).hexdigest()
        uploaded.seek(0)
        mime = getattr(uploaded, "content_type", "")
        serializer.save(uploaded_by=self.request.user, mime_type=mime, size=uploaded.size, checksum=digest)

    @action(detail=True, methods=["post"])
    def replace(self, request, pk=None):
        document = self.get_object()
        if request.user.role != "ADMINISTRATOR" and document.uploaded_by_id != request.user.pk:
            return Response({"detail": "Not authorised."}, status=403)
        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"detail": "file is required."}, status=400)
        reason = str(request.data.get("reason", "Replacement")).strip()
        next_version = document.versions.count() + 1
        version = DocumentVersion.objects.create(
            document=document, file=uploaded, version=next_version, uploaded_by=request.user, reason=reason
        )
        document.file = version.file
        document.save(update_fields=["file", "updated_at"])
        return Response(DocumentSerializer(document).data)

    @action(detail=True, methods=["post"])
    def delete_controlled(self, request, pk=None):
        document = self.get_object()
        if request.user.role != "ADMINISTRATOR":
            return Response({"detail": "Only Administrators may delete documents."}, status=403)
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            return Response({"detail": "A deletion reason is required."}, status=400)
        document.is_deleted = True
        document.save(update_fields=["is_deleted", "updated_at"])
        return Response({"detail": "Document deleted.", "deleted_at": timezone.now()})


router = DefaultRouter()
router.register("", DocumentViewSet, basename="document")
urlpatterns = router.urls
