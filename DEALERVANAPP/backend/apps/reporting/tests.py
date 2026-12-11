from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.expenses.models import Expense
from apps.fleet.models import (
    ComplianceRecord,
    MaintenanceRecord,
    Vehicle,
    VehicleDriverAssignment,
    VehicleIncident,
    VehicleOutletAssignment,
)
from apps.lines.models import Line, LineBatch, LineRegistration
from apps.organisation.models import (
    BrandAmbassadorAssignment,
    County,
    DriverAssignment,
    Outlet,
)


class ReportingApiTests(TestCase):
    def setUp(self):
        self.admin = self._create_user("700000091", User.Role.ADMINISTRATOR)
        self.driver = self._create_user("700000092", User.Role.DRIVER)
        self.ambassador = self._create_user("700000093", User.Role.BRAND_AMBASSADOR)
        self.county = County.objects.create(name="Report County", code="REPORT-COUNTY")
        self.outlet = Outlet.objects.create(
            county=self.county,
            name="Report Outlet",
            code="REPORT-OUTLET",
        )
        self.vehicle = Vehicle.objects.create(
            registration_number="KDR 091A",
            make="Toyota",
            model="Hiace",
            year=2024,
            vehicle_type="Van",
        )
        today = timezone.localdate()
        VehicleOutletAssignment.objects.create(
            vehicle=self.vehicle,
            outlet=self.outlet,
            effective_from=today - timedelta(days=30),
        )
        VehicleDriverAssignment.objects.create(
            vehicle=self.vehicle,
            driver=self.driver,
            effective_from=today - timedelta(days=30),
        )
        BrandAmbassadorAssignment.objects.create(
            ambassador=self.ambassador,
            outlet=self.outlet,
            effective_from=today - timedelta(days=30),
        )
        DriverAssignment.objects.create(
            driver=self.driver,
            outlet=self.outlet,
            effective_from=today - timedelta(days=30),
        )
        self.batch = LineBatch.objects.create(
            name="Report Batch",
            reference="REPORT-BATCH",
            imported_by=self.admin,
        )
        self.line = Line.objects.create(
            serial_number="REPORT-SIM-001",
            batch=self.batch,
            status=Line.Status.ALLOCATED,
            allocated_to=self.ambassador,
        )
        self.trip_payload = {
            "reference": "REPORT-TRIP-001",
            "driver": self.driver.pk,
            "vehicle": self.vehicle.pk,
            "outlet": self.outlet.pk,
            "origin": "Nairobi",
            "destination": "Nakuru",
            "purpose": "Reporting test",
            "scheduled_date": today.isoformat(),
        }
        self.client = APIClient()
        self.client.force_login(self.admin)

    @staticmethod
    def _create_user(suffix, role):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="ReportTestPassword123!",
            full_name=f"Report {role}",
            role=role,
            status=User.Status.ACTIVE,
        )

    def test_detailed_reports_apply_date_and_relationship_filters(self):
        trip_response = self.client.post(
            "/api/v1/trips/",
            self.trip_payload,
            format="json",
        )
        self.assertEqual(trip_response.status_code, 201, trip_response.data)

        trip_report = self.client.get(
            "/api/v1/reports/",
            {
                "report": "trips",
                "detail": "true",
                "county": self.county.pk,
                "outlet": self.outlet.pk,
                "user": self.driver.pk,
                "vehicle": self.vehicle.pk,
                "date_from": timezone.localdate().isoformat(),
                "date_to": timezone.localdate().isoformat(),
            },
        )
        self.assertEqual(trip_report.status_code, 200, trip_report.data)
        self.assertEqual(trip_report.data["count"], 1)
        self.assertEqual(trip_report.data["results"][0]["reference"], "REPORT-TRIP-001")
        self.assertEqual(trip_report.data["results"][0]["county"], self.county.name)

        line_report = self.client.get(
            "/api/v1/reports/",
            {
                "report": "lines",
                "detail": "true",
                "county": self.county.pk,
                "outlet": self.outlet.pk,
                "batch": self.batch.pk,
            },
        )
        self.assertEqual(line_report.status_code, 200, line_report.data)
        self.assertEqual(
            [row["serial_number"] for row in line_report.data["results"]],
            [self.line.serial_number],
        )

    def test_filtered_expense_detail_and_all_export_formats(self):
        expense = Expense.objects.create(
            amount=Decimal("1250.00"),
            date=timezone.localdate(),
            category=Expense.Category.FUEL,
            description="Report fuel expense",
            vehicle=self.vehicle,
            outlet=self.outlet,
            created_by=self.admin,
        )
        response = self.client.get(
            "/api/v1/reports/",
            {
                "report": "expenses",
                "detail": "true",
                "county": self.county.pk,
                "outlet": self.outlet.pk,
                "vehicle": self.vehicle.pk,
                "user": self.admin.pk,
                "date_from": timezone.localdate().isoformat(),
                "date_to": timezone.localdate().isoformat(),
            },
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["description"], expense.description)
        self.assertEqual(response.data["results"][0]["amount"], Decimal("1250.00"))

        for export, content_type in (
            ("csv", "text/csv"),
            ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("pdf", "application/pdf"),
        ):
            with self.subTest(export=export):
                export_response = self.client.get(
                    "/api/v1/reports/",
                    {"report": "expenses", "detail": "true", "export": export},
                )
                self.assertEqual(export_response.status_code, 200)
                self.assertTrue(export_response["Content-Type"].startswith(content_type))
                self.assertIn(f"dealervan-expenses.{export}", export_response["Content-Disposition"])
                self.assertTrue(export_response.content)

    def test_fleet_registration_maintenance_compliance_incident_and_org_reports(self):
        today = timezone.localdate()
        LineRegistration.objects.create(
            line=self.line,
            registered_by=self.ambassador,
            activation_confirmed=True,
        )
        MaintenanceRecord.objects.create(
            vehicle=self.vehicle,
            record_type="SERVICE",
            description="Scheduled service",
            odometer=1000,
            service_date=today,
            next_service_date=today + timedelta(days=90),
            cost=Decimal("2500.00"),
        )
        ComplianceRecord.objects.create(
            vehicle=self.vehicle,
            category=ComplianceRecord.Category.INSURANCE,
            reference="POLICY-001",
            issue_date=today - timedelta(days=10),
            expiry_date=today + timedelta(days=355),
        )
        VehicleIncident.objects.create(
            vehicle=self.vehicle,
            reported_by=self.driver,
            incident_type=VehicleIncident.Type.BREAKDOWN,
            description="Test breakdown",
            occurred_at=timezone.now(),
            location="Nairobi",
        )

        for report in (
            "users",
            "registrations",
            "fleet",
            "maintenance",
            "compliance",
            "incidents",
            "organisation",
        ):
            with self.subTest(report=report):
                response = self.client.get(
                    "/api/v1/reports/",
                    {
                        "report": report,
                        "detail": "true",
                        "county": self.county.pk,
                        "date_from": (today - timedelta(days=365)).isoformat(),
                        "date_to": today.isoformat(),
                    },
                )
                self.assertEqual(response.status_code, 200, response.data)
                self.assertGreater(response.data["count"], 0)

    def test_summary_contract_validation_and_administrator_permission(self):
        summary = self.client.get("/api/v1/reports/", {"report": "trips"})
        self.assertEqual(summary.status_code, 200, summary.data)
        self.assertEqual(summary.data["detail"], False)
        self.assertIn("status", summary.data["fields"])

        invalid_dates = self.client.get(
            "/api/v1/reports/",
            {
                "report": "trips",
                "date_from": "2025-02-02",
                "date_to": "2025-02-01",
            },
        )
        self.assertEqual(invalid_dates.status_code, 400)

        self.client.force_login(self.driver)
        forbidden = self.client.get("/api/v1/reports/", {"report": "trips"})
        self.assertEqual(forbidden.status_code, 403)

        self.client.logout()
        anonymous = self.client.get("/api/v1/reports/", {"report": "trips"})
        self.assertEqual(anonymous.status_code, 403)

    def test_unsupported_and_summary_filters_are_rejected(self):
        for params, field in (
            ({"report": "expenses", "detail": "true", "batch": self.batch.pk}, "batch"),
            ({"report": "trips", "county": self.county.pk}, "county"),
        ):
            with self.subTest(params=params):
                response = self.client.get("/api/v1/reports/", params)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data.get("detail", response.data))

    def test_organisation_user_and_vehicle_filters_exclude_unrelated_activity(self):
        response = self.client.get(
            "/api/v1/reports/",
            {"report": "organisation", "detail": "true", "user": self.driver.pk},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["results"])
        self.assertTrue(all(row["user"] == self.driver.full_name for row in response.data["results"]))

        response = self.client.get(
            "/api/v1/reports/",
            {"report": "organisation", "detail": "true", "vehicle": self.vehicle.pk},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["results"])
        self.assertTrue(
            all(row["vehicle"] == self.vehicle.registration_number for row in response.data["results"])
        )

    def test_xlsx_export_supports_timezone_aware_report_timestamps(self):
        response = self.client.get(
            "/api/v1/reports/",
            {"report": "users", "detail": "true", "export": "xlsx"},
        )
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content), read_only=True).active
        rows = list(sheet.values)
        self.assertGreater(len(rows), 1)
        created_at = rows[1][rows[0].index("created_at")]
        self.assertIsInstance(created_at, str)
        self.assertIn("+", created_at)

    def test_user_county_and_outlet_filters_apply_to_the_same_assignment(self):
        other_county = County.objects.create(name="Other County", code="REPORT-OTHER")
        other_outlet = Outlet.objects.create(
            county=other_county, name="Other Outlet", code="REPORT-OTHER-OUTLET"
        )
        DriverAssignment.objects.create(
            driver=self.driver,
            outlet=other_outlet,
            effective_from=timezone.localdate() - timedelta(days=90),
            effective_to=timezone.localdate() - timedelta(days=60),
        )
        response = self.client.get(
            "/api/v1/reports/",
            {
                "report": "users",
                "detail": "true",
                "user": self.driver.pk,
                "county": self.county.pk,
                "outlet": other_outlet.pk,
            },
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 0)
