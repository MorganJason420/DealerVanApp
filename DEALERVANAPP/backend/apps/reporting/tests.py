from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.db import connection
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
from apps.notifications.services import create_notification
from apps.organisation.models import (
    BrandAmbassadorAssignment,
    County,
    DriverAssignment,
    Outlet,
)
from apps.trips.models import Trip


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


class DashboardApiTests(TestCase):
    """The dashboard endpoint returns exact, role-scoped figures."""

    def setUp(self):
        if connection.vendor == "postgresql":
            # Trips are protected by row-level security: create fixtures as an administrator.
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('dealervan.actor_role', 'ADMINISTRATOR', false)")
        self.admin = self._user("700000191", User.Role.ADMINISTRATOR)
        self.ambassador = self._user("700000192", User.Role.BRAND_AMBASSADOR)
        self.driver = self._user("700000193", User.Role.DRIVER)
        self._user("700000194", User.Role.BRAND_AMBASSADOR, User.Status.PENDING)
        self._user("700000195", User.Role.BRAND_AMBASSADOR, User.Status.REJECTED)
        self._user("700000196", User.Role.DRIVER, User.Status.DEACTIVATED)
        county = County.objects.create(name="Dash County", code="DASH-COUNTY")
        self.outlet = Outlet.objects.create(county=county, name="Dash Outlet", code="DASH-OUTLET")
        batch = LineBatch.objects.create(name="Dash Batch", reference="DASH-BATCH", imported_by=self.admin)
        Line.objects.create(serial_number="DASH-1", batch=batch)
        Line.objects.create(serial_number="DASH-2", batch=batch)
        Line.objects.create(
            serial_number="DASH-3", batch=batch, status=Line.Status.ALLOCATED, allocated_to=self.ambassador
        )
        registered = Line.objects.create(
            serial_number="DASH-4", batch=batch, status=Line.Status.REGISTERED, allocated_to=self.ambassador
        )
        LineRegistration.objects.create(line=registered, registered_by=self.ambassador)
        vehicle = Vehicle.objects.create(
            registration_number="KDD 001A", make="Toyota", model="Hiace", year=2024, vehicle_type="Van"
        )
        Vehicle.objects.create(
            registration_number="KDD 002A",
            make="Toyota",
            model="Hiace",
            year=2015,
            vehicle_type="Van",
            status=Vehicle.Status.RETIRED,
        )
        today = timezone.localdate()
        for reference, status in (
            ("DASH-T1", "IN_PROGRESS"),
            ("DASH-T2", "ASSIGNED"),
            ("DASH-T3", "COMPLETED"),
        ):
            Trip.objects.create(
                reference=reference,
                driver=self.driver,
                vehicle=vehicle,
                origin="A",
                destination="B",
                purpose="Dashboard test",
                scheduled_date=today,
                status=status,
                created_by=self.admin,
            )
        for status in ("REPORTED", "RESOLVED"):
            VehicleIncident.objects.create(
                vehicle=vehicle,
                reported_by=self.driver,
                incident_type=VehicleIncident.Type.choices[0][0],
                description="Dashboard test",
                occurred_at=timezone.now(),
                location="Nairobi",
                status=status,
            )
        Expense.objects.create(
            amount=Decimal("100.50"), date=today, category="FUEL", description="a", created_by=self.admin
        )
        Expense.objects.create(
            amount=Decimal("999.00"),
            date=today,
            category="FUEL",
            description="void",
            created_by=self.admin,
            is_void=True,
        )
        Expense.objects.create(
            amount=Decimal("40.00"),
            date=today.replace(day=1) - timedelta(days=1),
            category="FUEL",
            description="last month",
            created_by=self.admin,
        )
        create_notification(self.admin, "Hello", "Unread message")
        self.client = APIClient()

    @staticmethod
    def _user(suffix, role, status=User.Status.ACTIVE):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="DashboardTestPassword123!",
            full_name=f"Dash {role}",
            role=role,
            status=status,
        )

    def _metrics(self, user):
        self.client.force_login(user)
        response = self.client.get("/api/v1/reports/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], user.role)
        return response.data["metrics"]

    def test_administrator_metrics_are_exact(self):
        metrics = self._metrics(self.admin)
        self.assertEqual(metrics["ambassadors_active"], 1)
        self.assertEqual(metrics["drivers_active"], 1)
        self.assertEqual(metrics["pending_approvals"], 1)
        self.assertEqual(metrics["lines_in_stock"], 2)
        self.assertEqual(metrics["lines_allocated"], 1)
        self.assertEqual(metrics["lines_registered"], 1)
        self.assertEqual(metrics["lines_registered_month"], 1)
        self.assertEqual(metrics["vehicles_active"], 1)
        self.assertEqual(metrics["vehicles_available"], 1)
        self.assertEqual(metrics["trips_in_progress"], 1)
        self.assertEqual(metrics["trips_upcoming"], 1)
        self.assertEqual(metrics["incidents_open"], 1)
        self.assertEqual(metrics["lines_deactivated"], 0)
        self.assertEqual(metrics["vehicles_out_of_service"], 0)
        self.assertEqual(metrics["trips_today"], 3)
        self.assertEqual(metrics["expenses_month"], "100.50")
        self.assertEqual(metrics["expenses_total"], "140.50")
        self.assertEqual(metrics["notifications_unread"], 1)

    def test_ambassador_metrics_are_scoped(self):
        metrics = self._metrics(self.ambassador)
        self.assertEqual(metrics["lines_allocated"], 1)
        self.assertEqual(metrics["lines_registered"], 1)
        self.assertEqual(metrics["registrations_month"], 1)
        self.assertEqual(metrics["notifications_unread"], 0)
        self.assertNotIn("expenses_total", metrics)

    def test_driver_metrics_are_scoped(self):
        metrics = self._metrics(self.driver)
        self.assertEqual(metrics["trips_upcoming"], 1)
        self.assertEqual(metrics["trips_in_progress"], 1)
        self.assertEqual(metrics["trips_completed"], 1)
        self.assertEqual(metrics["incidents_open"], 1)
        self.assertEqual(metrics["incidents_total"], 2)
        self.assertEqual(metrics["vehicle_registration"], "")
        self.assertEqual(metrics["next_trip_reference"], "DASH-T2")
        self.assertEqual(metrics["next_trip_route"], "A → B")
        self.assertEqual(metrics["active_trip_reference"], "DASH-T1")
        self.assertNotIn("pending_approvals", metrics)

        vehicle = Vehicle.objects.get(registration_number="KDD 001A")
        VehicleDriverAssignment.objects.create(
            vehicle=vehicle, driver=self.driver, effective_from=timezone.localdate()
        )
        metrics = self._metrics(self.driver)
        self.assertEqual(metrics["vehicle_registration"], "KDD 001A")
        self.assertEqual(metrics["vehicle_status"], "Available")

    def test_anonymous_and_inactive_users_are_rejected(self):
        self.assertIn(self.client.get("/api/v1/reports/dashboard/").status_code, (401, 403))
        pending = User.objects.get(phone="+254700000194")
        self.client.force_login(pending)
        self.assertEqual(self.client.get("/api/v1/reports/dashboard/").status_code, 403)
