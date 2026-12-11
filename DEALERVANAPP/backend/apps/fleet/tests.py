from datetime import timedelta

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.documents.models import Document
from apps.organisation.models import County, DriverAssignment, Outlet

from .models import (
    ComplianceRecord,
    IncidentHistory,
    MaintenanceRecord,
    Vehicle,
    VehicleDriverAssignment,
    VehicleIncident,
    VehicleOutletAssignment,
)


class DriverVehicleScopeTests(TestCase):
    def test_driver_only_sees_vehicles_with_active_assignments(self):
        driver = User.objects.create_user(
            phone="+254700000002",
            password="SecurePassword123!",
            full_name="Assigned Driver",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        assigned_vehicle = Vehicle.objects.create(
            registration_number="KDA 001A",
            make="Toyota",
            model="Hilux",
            year=2024,
            vehicle_type="Pickup",
        )
        Vehicle.objects.create(
            registration_number="KDB 002B",
            make="Nissan",
            model="Navara",
            year=2024,
            vehicle_type="Pickup",
        )
        VehicleDriverAssignment.objects.create(
            vehicle=assigned_vehicle,
            driver=driver,
            effective_from=timezone.localdate() - timedelta(days=1),
        )

        client = APIClient()
        client.force_authenticate(user=driver)
        response = client.get("/api/v1/fleet/vehicles/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], assigned_vehicle.id)


class FleetOperationsApiTests(APITestCase):
    def setUp(self):
        self.admin = self._create_user("700000021", User.Role.ADMINISTRATOR)
        self.driver = self._create_user("700000022", User.Role.DRIVER)
        self.vehicle = self._create_vehicle("KDA 021A")
        self.client = APIClient()
        self.client.force_login(self.admin)

    def test_vehicle_creation_normalizes_registration_and_records_initial_status(self):
        response = self.client.post(
            "/api/v1/fleet/vehicles/",
            {
                "registration_number": " kdx 023b ",
                "make": "Toyota",
                "model": "Hilux",
                "year": 2024,
                "vehicle_type": "Pickup",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        vehicle = Vehicle.objects.get(pk=response.data["id"])
        self.assertEqual(vehicle.registration_number, "KDX 023B")
        self.assertEqual(
            list(vehicle.status_history.values_list("status", flat=True)),
            [Vehicle.Status.AVAILABLE],
        )

        duplicate_response = self.client.post(
            "/api/v1/fleet/vehicles/",
            {
                "registration_number": " kda 021a ",
                "make": "Toyota",
                "model": "Hilux",
                "year": 2024,
                "vehicle_type": "Pickup",
            },
            format="json",
        )
        self.assertEqual(duplicate_response.status_code, 400)

    def test_vehicle_status_transitions_are_validated_audited_and_historic(self):
        response = self.client.post(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/set-status/",
            {"status": Vehicle.Status.UNDER_MAINTENANCE, "reason": "Scheduled servicing"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.status, Vehicle.Status.UNDER_MAINTENANCE)
        self.assertEqual(
            list(self.vehicle.status_history.values_list("status", flat=True)),
            [Vehicle.Status.UNDER_MAINTENANCE],
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                action="VEHICLE_STATUS_CHANGED",
                target_id=str(self.vehicle.pk),
            ).exists()
        )

        invalid_transition = self.client.post(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/set-status/",
            {"status": Vehicle.Status.ON_TRIP, "reason": "Manual trip status"},
            format="json",
        )
        self.assertEqual(invalid_transition.status_code, 400)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.status, Vehicle.Status.UNDER_MAINTENANCE)

    def test_status_change_rejects_active_trips_and_inconsistent_assignments(self):
        county = self._create_county()
        outlet = Outlet.objects.create(
            name="Fleet Test Outlet",
            code="FLEET-TEST",
            county=county,
        )
        today = timezone.localdate()
        VehicleOutletAssignment.objects.create(
            vehicle=self.vehicle,
            outlet=outlet,
            effective_from=today,
        )
        VehicleDriverAssignment.objects.create(
            vehicle=self.vehicle,
            driver=self.driver,
            effective_from=today,
        )
        DriverAssignment.objects.create(
            driver=self.driver,
            outlet=outlet,
            effective_from=today,
        )
        assignment_response = self.client.post(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/set-status/",
            {"status": Vehicle.Status.ASSIGNED, "reason": "Assign to outlet"},
            format="json",
        )
        self.assertEqual(assignment_response.status_code, 200)
        available_response = self.client.post(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/set-status/",
            {"status": Vehicle.Status.AVAILABLE, "reason": "Return to pool"},
            format="json",
        )
        self.assertEqual(available_response.status_code, 400)

        trip_response = self.client.post(
            "/api/v1/trips/",
            {
                "reference": "FLEET-ACTIVE-TRIP",
                "driver": self.driver.pk,
                "vehicle": self.vehicle.pk,
                "outlet": outlet.pk,
                "origin": "Nairobi",
                "destination": "Nakuru",
                "purpose": "Fleet status validation",
                "scheduled_date": today.isoformat(),
            },
            format="json",
        )
        self.assertEqual(trip_response.status_code, 201)
        response = self.client.post(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/set-status/",
            {"status": Vehicle.Status.UNDER_MAINTENANCE, "reason": "Workshop"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.status, Vehicle.Status.ASSIGNED)

    def test_maintenance_records_are_validated_append_only_and_audited(self):
        payload = {
            "vehicle": self.vehicle.pk,
            "record_type": "SERVICE",
            "description": "Routine service",
            "odometer": 10200,
            "service_date": timezone.localdate().isoformat(),
            "next_service_date": (timezone.localdate() + timedelta(days=90)).isoformat(),
            "cost": "18500.00",
        }
        response = self.client.post("/api/v1/fleet/maintenance/", payload, format="json")

        self.assertEqual(response.status_code, 201)
        record = MaintenanceRecord.objects.get(pk=response.data["id"])
        self.assertTrue(
            AuditEvent.objects.filter(
                action="VEHICLE_MAINTENANCE_RECORDED",
                target_id=str(record.pk),
            ).exists()
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/fleet/maintenance/{record.pk}/",
                {"description": "Overwritten"},
                format="json",
            ).status_code,
            405,
        )
        self.assertEqual(self.client.delete(f"/api/v1/fleet/maintenance/{record.pk}/").status_code, 405)

        invalid_response = self.client.post(
            "/api/v1/fleet/maintenance/",
            {
                **payload,
                "next_service_date": (timezone.localdate() - timedelta(days=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(invalid_response.status_code, 400)

    def test_compliance_records_validate_dates_and_expiry_alerts_include_expired(self):
        today = timezone.localdate()
        for offset, reference in [(-1, "EXPIRED"), (10, "DUE"), (40, "LATER")]:
            expiry_date = today + timedelta(days=offset)
            ComplianceRecord.objects.create(
                vehicle=self.vehicle,
                category=ComplianceRecord.Category.INSURANCE,
                reference=reference,
                issue_date=expiry_date - timedelta(days=365),
                expiry_date=expiry_date,
            )

        alerts = self.client.get("/api/v1/fleet/compliance/expiring/?days=30")
        self.assertEqual(alerts.status_code, 200)
        self.assertEqual(
            {row["reference"] for row in alerts.data},
            {"EXPIRED", "DUE"},
        )
        self.assertEqual(
            self.client.get("/api/v1/fleet/compliance/expiring/?days=366").status_code,
            400,
        )

        invalid_response = self.client.post(
            "/api/v1/fleet/compliance/",
            {
                "vehicle": self.vehicle.pk,
                "category": ComplianceRecord.Category.INSPECTION,
                "issue_date": (today + timedelta(days=1)).isoformat(),
                "expiry_date": today.isoformat(),
            },
            format="json",
        )
        self.assertEqual(invalid_response.status_code, 400)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/fleet/compliance/{ComplianceRecord.objects.first().pk}/",
                {"reference": "overwrite"},
                format="json",
            ).status_code,
            405,
        )

    def test_new_vehicle_assignments_are_rejected_while_under_maintenance(self):
        self.vehicle.status = Vehicle.Status.UNDER_MAINTENANCE
        self.vehicle.save(update_fields=["status"])
        from apps.organisation.models import County

        county = County.objects.create(name="Fleet County", code="FLEET-COUNTY")
        outlet = Outlet.objects.create(
            name="Fleet Outlet",
            code="FLEET-OUTLET",
            county=county,
        )
        response = self.client.post(
            "/api/v1/organisation/vehicle-outlet-assignments/",
            {
                "vehicle": self.vehicle.pk,
                "outlet": outlet.pk,
                "effective_from": timezone.localdate().isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(VehicleOutletAssignment.objects.filter(vehicle=self.vehicle).exists())

    def test_vehicle_history_includes_assignments_maintenance_and_compliance(self):
        county = County.objects.create(name="History County", code="HISTORY-COUNTY")
        outlet = Outlet.objects.create(
            name="History Outlet",
            code="HISTORY-OUTLET",
            county=county,
        )
        VehicleOutletAssignment.objects.create(
            vehicle=self.vehicle,
            outlet=outlet,
            effective_from=timezone.localdate() - timedelta(days=1),
        )
        VehicleDriverAssignment.objects.create(
            vehicle=self.vehicle,
            driver=self.driver,
            effective_from=timezone.localdate() - timedelta(days=1),
        )
        MaintenanceRecord.objects.create(
            vehicle=self.vehicle,
            record_type="SERVICE",
            description="History service",
            service_date=timezone.localdate(),
        )
        ComplianceRecord.objects.create(
            vehicle=self.vehicle,
            category=ComplianceRecord.Category.INSURANCE,
            issue_date=timezone.localdate(),
            expiry_date=timezone.localdate() + timedelta(days=365),
        )

        response = self.client.get(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/history/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["outlet_assignments"][0]["outlet"], outlet.name)
        self.assertEqual(response.data["driver_assignments"][0]["driver"], self.driver.full_name)
        self.assertEqual(response.data["maintenance_records"][0]["description"], "History service")
        self.assertEqual(response.data["compliance_records"][0]["category"], "INSURANCE")

    def test_driver_incident_reporting_and_admin_status_history_are_scoped(self):
        other_driver = self._create_user("700000023", User.Role.DRIVER)
        VehicleDriverAssignment.objects.create(
            vehicle=self.vehicle,
            driver=self.driver,
            effective_from=timezone.localdate(),
        )
        self.client.force_login(self.driver)
        reported = self.client.post(
            "/api/v1/fleet/incidents/",
            {
                "vehicle": self.vehicle.pk,
                "incident_type": VehicleIncident.Type.BREAKDOWN,
                "description": "Engine warning light appeared.",
                "occurred_at": timezone.now().isoformat(),
                "location": "Nairobi",
                "is_serious": True,
            },
            format="json",
        )
        self.assertEqual(reported.status_code, 201, reported.data)
        incident_id = reported.data["id"]
        incident = VehicleIncident.objects.get(pk=incident_id)
        self.assertEqual(incident.reported_by_id, self.driver.pk)
        self.assertEqual(incident.history.count(), 1)
        self.assertTrue(
            AuditEvent.objects.filter(
                action="VEHICLE_INCIDENT_REPORTED",
                target_id=str(incident_id),
            ).exists()
        )

        self.client.force_login(self.admin)
        status_response = self.client.post(
            f"/api/v1/fleet/incidents/{incident_id}/set-status/",
            {
                "status": VehicleIncident.Status.UNDER_REVIEW,
                "action": "Review assigned to the fleet team.",
            },
            format="json",
        )
        self.assertEqual(status_response.status_code, 200, status_response.data)
        self.assertEqual(incident.history.count(), 2)

        self.client.force_login(self.driver)
        history = self.client.get(f"/api/v1/fleet/incidents/{incident_id}/history/")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.data), 2)
        denied_status_update = self.client.post(
            f"/api/v1/fleet/incidents/{incident_id}/set-status/",
            {"status": VehicleIncident.Status.RESOLVED, "action": "Unauthorized"},
            format="json",
        )
        self.assertEqual(denied_status_update.status_code, 403)

        self.client.force_login(other_driver)
        self.assertEqual(
            self.client.get(f"/api/v1/fleet/incidents/{incident_id}/").status_code,
            404,
        )
        self.assertEqual(IncidentHistory.objects.filter(incident=incident).count(), 2)

    def test_incident_attachments_are_validated_and_accessible_only_through_scoped_endpoint(self):
        self.attachment_file_name = None
        VehicleDriverAssignment.objects.create(
            vehicle=self.vehicle,
            driver=self.driver,
            effective_from=timezone.localdate(),
        )
        self.client.force_login(self.driver)
        reported = self.client.post(
            "/api/v1/fleet/incidents/",
            {
                "vehicle": self.vehicle.pk,
                "incident_type": VehicleIncident.Type.DAMAGE,
                "description": "Side mirror damaged.",
                "occurred_at": timezone.now().isoformat(),
                "location": "Nairobi",
            },
            format="json",
        )
        self.assertEqual(reported.status_code, 201, reported.data)
        incident_id = reported.data["id"]
        pdf_contents = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
        uploaded = SimpleUploadedFile(
            "incident-report.pdf",
            pdf_contents,
            content_type="application/pdf",
        )
        attachment = self.client.post(
            f"/api/v1/fleet/incidents/{incident_id}/attachments/upload/",
            {"file": uploaded, "title": "Incident report"},
            format="multipart",
        )
        self.assertEqual(attachment.status_code, 201, attachment.data)
        document = Document.objects.get(pk=attachment.data["id"])
        self.attachment_file_name = document.file.name
        self.assertEqual(document.incident_id, incident_id)
        self.assertEqual(document.category, "INCIDENT_ATTACHMENT")
        invalid_attachment = self.client.post(
            f"/api/v1/fleet/incidents/{incident_id}/attachments/upload/",
            {
                "file": SimpleUploadedFile(
                    "not-a-pdf.pdf",
                    b"not a valid PDF",
                    content_type="application/pdf",
                ),
                "title": "Invalid file",
            },
            format="multipart",
        )
        self.assertEqual(invalid_attachment.status_code, 400)

        listing = self.client.get(f"/api/v1/fleet/incidents/{incident_id}/attachments/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data[0]["title"], "Incident report")
        self.assertNotIn("file", listing.data[0])

        download = self.client.get(
            f"/api/v1/fleet/incidents/{incident_id}/attachments/{document.pk}/download/"
        )
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), pdf_contents)

        other_driver = self._create_user("700000024", User.Role.DRIVER)
        self.client.force_login(other_driver)
        self.assertEqual(
            self.client.get(
                f"/api/v1/fleet/incidents/{incident_id}/attachments/"
            ).status_code,
            404,
        )

    def tearDown(self):
        attachment_file_name = getattr(self, "attachment_file_name", None)
        if attachment_file_name:
            default_storage.delete(attachment_file_name)
        super().tearDown()

    def test_vehicle_writes_are_administrator_only(self):
        self.client.force_login(self.driver)
        response = self.client.post(
            "/api/v1/fleet/vehicles/",
            {
                "registration_number": "KDX 022B",
                "make": "Toyota",
                "model": "Hilux",
                "year": 2024,
                "vehicle_type": "Pickup",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        status_response = self.client.post(
            f"/api/v1/fleet/vehicles/{self.vehicle.pk}/set-status/",
            {"status": Vehicle.Status.RETIRED, "reason": "Unauthorized"},
            format="json",
        )
        self.assertEqual(status_response.status_code, 403)

    def _create_user(self, suffix, role):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="FleetTestPassword123!",
            full_name=f"Fleet {role}",
            role=role,
            status=User.Status.ACTIVE,
        )

    def _create_vehicle(self, registration):
        return Vehicle.objects.create(
            registration_number=registration,
            make="Toyota",
            model="Hilux",
            year=2024,
            vehicle_type="Pickup",
        )

    def _create_county(self):
        return County.objects.create(name="Driver Fleet County", code="DRIVER-FLEET")
