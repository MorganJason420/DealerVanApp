from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.fleet.models import Vehicle, VehicleOutletAssignment
from apps.organisation.models import County, Outlet

from .models import AirtimeTransaction, Expense, FuelTransaction


class ExpenseOperationsApiTests(TestCase):
    def setUp(self):
        self.admin = self._create_user("700000031", User.Role.ADMINISTRATOR)
        self.driver = self._create_user("700000032", User.Role.DRIVER)
        county = County.objects.create(name="Expense County", code="EXPENSE-COUNTY")
        self.outlet = Outlet.objects.create(
            county=county,
            name="Expense Outlet",
            code="EXPENSE-OUTLET",
        )
        self.vehicle = Vehicle.objects.create(
            registration_number="KDE 031A",
            make="Toyota",
            model="Hiace",
            year=2024,
            vehicle_type="Van",
        )
        VehicleOutletAssignment.objects.create(
            vehicle=self.vehicle,
            outlet=self.outlet,
            effective_from=timezone.localdate() - timedelta(days=30),
        )
        self.client = APIClient()
        self.client.force_login(self.admin)

    @staticmethod
    def _create_user(suffix, role):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="ExpenseTestPassword123!",
            full_name=f"Expense {role}",
            role=role,
            status=User.Status.ACTIVE,
        )

    def test_fuel_expense_requires_consistent_amount_and_creates_detail(self):
        payload = {
            "amount": "500.00",
            "date": timezone.localdate().isoformat(),
            "category": Expense.Category.FUEL,
            "description": "Fuel for delivery route",
            "vehicle": self.vehicle.pk,
            "outlet": self.outlet.pk,
            "fuel_liters": "10.000",
            "fuel_price_per_liter": "50.00",
            "fuel_odometer": 10200,
        }
        response = self.client.post("/api/v1/expenses/", payload, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        expense = Expense.objects.get(pk=response.data["id"])
        self.assertEqual(expense.created_by_id, self.admin.pk)
        self.assertEqual(expense.fuel_details.liters, 10)
        self.assertEqual(expense.fuel_details.odometer, 10200)
        self.assertTrue(
            AuditEvent.objects.filter(
                action="EXPENSE_CREATED",
                target_id=str(expense.pk),
            ).exists()
        )

        invalid = self.client.post(
            "/api/v1/expenses/",
            {**payload, "amount": "501.00"},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(FuelTransaction.objects.count(), 1)

    def test_airtime_requires_recipient_and_network(self):
        payload = {
            "amount": "100.00",
            "date": timezone.localdate().isoformat(),
            "category": Expense.Category.AIRTIME,
            "description": "Field communications",
            "airtime_recipient_phone": "+254700000033",
            "airtime_network": "Safaricom",
        }
        response = self.client.post("/api/v1/expenses/", payload, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        expense = Expense.objects.get(pk=response.data["id"])
        self.assertEqual(expense.airtime_details.recipient_phone, "+254700000033")
        self.assertEqual(expense.airtime_details.network, "Safaricom")

        invalid = self.client.post(
            "/api/v1/expenses/",
            {**payload, "airtime_recipient_phone": "bad"},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(AirtimeTransaction.objects.count(), 1)

    def test_expense_correction_is_void_and_replace_with_audited_history(self):
        original_response = self.client.post(
            "/api/v1/expenses/",
            {
                "amount": "250.00",
                "date": timezone.localdate().isoformat(),
                "category": Expense.Category.OTHER,
                "description": "Original operational expense",
            },
            format="json",
        )
        self.assertEqual(original_response.status_code, 201, original_response.data)
        original_id = original_response.data["id"]
        response = self.client.post(
            f"/api/v1/expenses/{original_id}/void-replace/",
            {
                "reason": "Corrected receipt total",
                "replacement": {
                    "amount": "275.00",
                    "date": timezone.localdate().isoformat(),
                    "category": Expense.Category.OTHER,
                    "description": "Corrected operational expense",
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        original = Expense.objects.get(pk=original_id)
        replacement = Expense.objects.get(pk=original.replaced_by_id)
        self.assertTrue(original.is_void)
        self.assertEqual(original.void_reason, "Corrected receipt total")
        self.assertEqual(replacement.description, "Corrected operational expense")
        self.assertEqual(
            AuditEvent.objects.filter(
                action__in=("EXPENSE_VOIDED_AND_REPLACED", "EXPENSE_REPLACEMENT_CREATED")
            ).count(),
            2,
        )
        report = self.client.get("/api/v1/reports/?report=expenses")
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.data["results"], [{"category": "OTHER", "total": "275.00"}])

        second_replace = self.client.post(
            f"/api/v1/expenses/{original_id}/void-replace/",
            {
                "reason": "Attempt duplicate replacement",
                "replacement": {
                    "amount": "300.00",
                    "date": timezone.localdate().isoformat(),
                    "category": Expense.Category.OTHER,
                    "description": "Another replacement",
                },
            },
            format="json",
        )
        self.assertEqual(second_replace.status_code, 400)

    def test_non_administrators_cannot_create_or_edit_expenses(self):
        self.client.force_login(self.driver)
        payload = {
            "amount": "10.00",
            "date": timezone.localdate().isoformat(),
            "category": Expense.Category.OTHER,
            "description": "Unauthorized attempt",
        }
        self.assertEqual(
            self.client.post("/api/v1/expenses/", payload, format="json").status_code,
            403,
        )
        self.client.force_login(self.admin)
        created = self.client.post("/api/v1/expenses/", payload, format="json")
        self.assertEqual(created.status_code, 201)
        expense_id = created.data["id"]
        self.assertEqual(
            self.client.patch(
                f"/api/v1/expenses/{expense_id}/",
                {"description": "Destructive edit"},
                format="json",
            ).status_code,
            405,
        )
        self.assertEqual(self.client.delete(f"/api/v1/expenses/{expense_id}/").status_code, 405)
