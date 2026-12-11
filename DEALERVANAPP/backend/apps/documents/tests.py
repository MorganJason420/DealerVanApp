import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent

from .models import Document, DocumentVersion

PDF_CONTENT = b"%PDF-1.4\nDealerVan private document test\n%%EOF"


class DocumentOperationsApiTests(TestCase):
    def setUp(self):
        self.admin = self._create_user("700000041", User.Role.ADMINISTRATOR)
        self.driver = self._create_user("700000042", User.Role.DRIVER)
        self.client = APIClient()
        self.client.force_login(self.admin)
        self.private_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.private_directory.cleanup)
        self.private_settings = override_settings(
            PRIVATE_MEDIA_ROOT=Path(self.private_directory.name)
        )
        self.private_settings.enable()
        self.addCleanup(self.private_settings.disable)

    @staticmethod
    def _create_user(suffix, role):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="DocumentTestPassword123!",
            full_name=f"Document {role}",
            role=role,
            status=User.Status.ACTIVE,
        )

    @staticmethod
    def _upload(name="policy.pdf", content=PDF_CONTENT):
        return SimpleUploadedFile(name, content, content_type="application/pdf")

    def _create_document(self):
        response = self.client.post(
            "/api/v1/documents/",
            {
                "title": "Vehicle insurance policy",
                "category": "INSURANCE",
                "file": self._upload(),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, getattr(response, "data", response.content))
        return response

    def test_upload_is_stored_outside_public_media_and_requires_authorized_download(self):
        response = self._create_document()
        document = Document.objects.get(pk=response.data["id"])
        stored_path = Path(document.file.path)

        self.assertTrue(stored_path.is_relative_to(Path(self.private_directory.name)))
        self.assertFalse(stored_path.is_relative_to(Path(document.file.storage.legacy_storage.location)))
        self.assertNotIn("file", response.data)
        self.assertNotIn("/media/", response.data["download_url"])
        self.assertEqual(response.data["mime_type"], "application/pdf")
        self.assertEqual(response.data["checksum"], document.checksum)

        download = self.client.get(response.data["download_url"])
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), PDF_CONTENT)

        self.client.force_login(self.driver)
        self.assertEqual(self.client.get(response.data["download_url"]).status_code, 404)

    def test_owner_can_download_own_file_but_cannot_associate_or_replace_another_users_file(self):
        document_response = self._create_document()
        document_id = document_response.data["id"]

        self.client.force_login(self.driver)
        own_upload = self.client.post(
            "/api/v1/documents/",
            {
                "title": "Driver note",
                "category": "OTHER",
                "file": self._upload("driver.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(own_upload.status_code, 201, own_upload.data)
        own_download = self.client.get(own_upload.data["download_url"])
        self.assertEqual(own_download.status_code, 200)
        self.assertEqual(b"".join(own_download.streaming_content), PDF_CONTENT)
        self.assertEqual(
            self.client.post(
                "/api/v1/documents/",
                {
                    "title": "Unowned trip record",
                    "category": "TRIP",
                    "trip": 1,
                    "file": self._upload("trip.pdf"),
                },
                format="multipart",
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/documents/{document_id}/replace/",
                {"reason": "Unauthorized", "file": self._upload("replacement.pdf")},
                format="multipart",
            ).status_code,
            404,
        )

    def test_replacement_preserves_old_file_version_and_audits_change(self):
        created = self._create_document()
        response = self.client.post(
            f"/api/v1/documents/{created.data['id']}/replace/",
            {
                "reason": "Renewed policy",
                "file": self._upload("renewed.pdf", b"%PDF-1.7\nRenewed policy\n%%EOF"),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        document = Document.objects.get(pk=created.data["id"])
        version = DocumentVersion.objects.get(document=document)
        self.assertEqual(version.version, 1)
        self.assertEqual(version.reason, "Renewed policy")
        self.assertEqual(version.mime_type, created.data["mime_type"])
        self.assertEqual(version.size, created.data["size"])
        self.assertEqual(version.checksum, created.data["checksum"])
        with document.file.open("rb") as current_file:
            self.assertEqual(current_file.read(), b"%PDF-1.7\nRenewed policy\n%%EOF")
        version_download = self.client.get(
            f"/api/v1/documents/{document.pk}/versions/{version.pk}/download/"
        )
        self.assertEqual(version_download.status_code, 200)
        self.assertEqual(b"".join(version_download.streaming_content), PDF_CONTENT)
        self.assertTrue(
            AuditEvent.objects.filter(
                action="DOCUMENT_REPLACED",
                target_id=str(document.pk),
            ).exists()
        )

    def test_invalid_upload_and_unreasoned_delete_are_rejected(self):
        invalid = self.client.post(
            "/api/v1/documents/",
            {
                "title": "Invalid file",
                "category": "OTHER",
                "file": self._upload("invalid.pdf", b"not a PDF"),
            },
            format="multipart",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(Document.objects.count(), 0)

        too_large = self.client.post(
            "/api/v1/documents/",
            {
                "title": "Oversized file",
                "category": "OTHER",
                "file": self._upload("oversized.pdf", b"%PDF-1.4\n" + b"x" * (10 * 1024 * 1024)),
            },
            format="multipart",
        )
        self.assertEqual(too_large.status_code, 400)
        self.assertEqual(Document.objects.count(), 0)

        created = self._create_document()
        self.assertEqual(
            self.client.post(
                f"/api/v1/documents/{created.data['id']}/delete_controlled/",
                {"reason": ""},
                format="json",
            ).status_code,
            400,
        )
        deleted = self.client.post(
            f"/api/v1/documents/{created.data['id']}/delete_controlled/",
            {"reason": "Superseded by current policy"},
            format="json",
        )
        self.assertEqual(deleted.status_code, 200, deleted.data)
        self.assertTrue(Document.objects.get(pk=created.data["id"]).is_deleted)
        self.assertTrue(
            AuditEvent.objects.filter(
                action="DOCUMENT_DELETED",
                target_id=str(created.data["id"]),
            ).exists()
        )

    def test_existing_media_file_remains_downloadable_only_through_authorized_endpoint(self):
        legacy_directory = tempfile.TemporaryDirectory()
        self.addCleanup(legacy_directory.cleanup)
        legacy_settings = override_settings(MEDIA_ROOT=Path(legacy_directory.name))
        legacy_settings.enable()
        self.addCleanup(legacy_settings.disable)
        storage = Document._meta.get_field("file").storage
        storage.legacy_storage.save(
            "documents/legacy.pdf",
            ContentFile(PDF_CONTENT),
        )
        document = Document.objects.create(
            title="Legacy policy",
            category="INSURANCE",
            file="documents/legacy.pdf",
            mime_type="application/pdf",
            size=len(PDF_CONTENT),
            checksum="legacy",
            uploaded_by=self.admin,
        )

        response = self.client.get(f"/api/v1/documents/{document.pk}/download/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), PDF_CONTENT)
