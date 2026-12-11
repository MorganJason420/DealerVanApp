from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User

from .models import Line, LineAllocation, LineBatch, LineRegistration


class LineLifecycleApiTests(APITestCase):
    def setUp(self):
        self.admin = self._create_user("700000011", User.Role.ADMINISTRATOR)
        self.ambassador = self._create_user("700000012", User.Role.BRAND_AMBASSADOR)
        self.other_ambassador = self._create_user("700000013", User.Role.BRAND_AMBASSADOR)
        self.driver = self._create_user("700000014", User.Role.DRIVER)
        self.api_client = APIClient()
        self.batch = LineBatch.objects.create(
            name="Lifecycle test batch",
            reference="LINE-TEST-BATCH",
            imported_by=self.admin,
        )

    def test_bulk_create_normalizes_and_rejects_duplicate_serials_atomically(self):
        self.api_client.force_authenticate(user=self.admin)
        response = self.api_client.post(
            "/api/v1/lines/bulk-create/",
            {"batch": self.batch.pk, "serial_numbers": [" sim-001 ", "sim-002"]},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            set(Line.objects.values_list("serial_number", flat=True)),
            {"SIM-001", "SIM-002"},
        )

        duplicate_response = self.api_client.post(
            "/api/v1/lines/bulk-create/",
            {"batch": self.batch.pk, "serial_numbers": ["sim-003", " SIM-003 "]},
            format="json",
        )
        self.assertEqual(duplicate_response.status_code, 400)
        self.assertFalse(Line.objects.filter(serial_number="SIM-003").exists())

    def test_bulk_allocation_is_atomic_and_creates_history(self):
        lines = [self._create_line("SIM-101"), self._create_line("SIM-102")]
        self.api_client.force_authenticate(user=self.admin)
        response = self.api_client.post(
            "/api/v1/lines/bulk-allocate/",
            {
                "line_ids": [line.pk for line in lines],
                "ambassador": self.ambassador.pk,
                "reason": "Initial allocation",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(LineAllocation.objects.filter(effective_to__isnull=True).count(), 2)
        self.assertEqual(
            set(
                Line.objects.filter(pk__in=[line.pk for line in lines]).values_list(
                    "allocated_to_id", flat=True
                )
            ),
            {self.ambassador.pk},
        )

        available = self._create_line("SIM-103")
        unavailable = self._create_line(
            "SIM-104",
            status=Line.Status.ALLOCATED,
            allocated_to=self.ambassador,
        )
        failed_response = self.api_client.post(
            "/api/v1/lines/bulk-allocate/",
            {
                "line_ids": [available.pk, unavailable.pk],
                "ambassador": self.other_ambassador.pk,
            },
            format="json",
        )
        self.assertEqual(failed_response.status_code, 400)
        available.refresh_from_db()
        self.assertEqual(available.status, Line.Status.IN_STOCK)
        self.assertFalse(LineAllocation.objects.filter(line=available).exists())

    def test_registration_is_owner_only_and_transfer_preserves_history(self):
        line = self._create_line("SIM-201")
        self.api_client.force_authenticate(user=self.admin)
        allocation_response = self.api_client.post(
            f"/api/v1/lines/{line.pk}/allocate/",
            {"ambassador": self.ambassador.pk},
            format="json",
        )
        self.assertEqual(allocation_response.status_code, 200)

        registration_data = {
            "serial_number": line.serial_number,
            "customer_name": "Test Customer",
            "customer_phone": "+254700000099",
            "activation_confirmed": True,
        }
        self.api_client.force_authenticate(user=self.other_ambassador)
        unauthorized_response = self.api_client.post(
            "/api/v1/lines/register/", registration_data, format="json"
        )
        self.assertEqual(unauthorized_response.status_code, 404)
        self.assertFalse(LineRegistration.objects.filter(line=line).exists())

        self.api_client.force_authenticate(user=self.ambassador)
        registration_response = self.api_client.post(
            "/api/v1/lines/register/", registration_data, format="json"
        )
        self.assertEqual(registration_response.status_code, 201)
        line.refresh_from_db()
        self.assertEqual(line.status, Line.Status.REGISTERED)

        self.api_client.force_authenticate(user=self.admin)
        transfer_response = self.api_client.post(
            f"/api/v1/lines/{line.pk}/transfer/",
            {"ambassador": self.other_ambassador.pk, "reason": "Outlet transfer"},
            format="json",
        )
        self.assertEqual(transfer_response.status_code, 200)
        line.refresh_from_db()
        self.assertEqual(line.status, Line.Status.REGISTERED)
        self.assertEqual(line.allocated_to.pk, self.other_ambassador.pk)
        self.assertEqual(LineRegistration.objects.get(line=line).registered_by.pk, self.ambassador.pk)
        allocations = list(LineAllocation.objects.filter(line=line).order_by("effective_from", "pk"))
        self.assertEqual(len(allocations), 2)
        self.assertIsNotNone(allocations[0].effective_to)
        self.assertIsNone(allocations[1].effective_to)

        self.api_client.force_authenticate(user=self.other_ambassador)
        repeat_response = self.api_client.post(
            "/api/v1/lines/register/", registration_data, format="json"
        )
        self.assertEqual(repeat_response.status_code, 400)
        self.assertEqual(LineRegistration.objects.filter(line=line).count(), 1)

    def test_deactivated_lines_cannot_be_registered_again(self):
        line = self._create_line("SIM-301")
        self.api_client.force_authenticate(user=self.admin)
        self.api_client.post(
            f"/api/v1/lines/{line.pk}/allocate/",
            {"ambassador": self.ambassador.pk},
            format="json",
        )
        deactivate_response = self.api_client.post(
            f"/api/v1/lines/{line.pk}/deactivate/",
            {"reason": "Damaged SIM"},
            format="json",
        )
        self.assertEqual(deactivate_response.status_code, 200)

        self.api_client.force_authenticate(user=self.ambassador)
        registration_response = self.api_client.post(
            "/api/v1/lines/register/",
            {"serial_number": line.serial_number, "activation_confirmed": True},
            format="json",
        )
        self.assertEqual(registration_response.status_code, 400)
        self.assertFalse(LineRegistration.objects.filter(line=line).exists())

    def test_driver_cannot_allocate_or_register_lines(self):
        line = self._create_line("SIM-401")
        self.api_client.force_authenticate(user=self.driver)

        allocation_response = self.api_client.post(
            f"/api/v1/lines/{line.pk}/allocate/",
            {"ambassador": self.ambassador.pk},
            format="json",
        )
        registration_response = self.api_client.post(
            "/api/v1/lines/register/",
            {"serial_number": line.serial_number, "activation_confirmed": True},
            format="json",
        )
        self.assertEqual(allocation_response.status_code, 403)
        self.assertEqual(registration_response.status_code, 403)
        line.refresh_from_db()
        self.assertEqual(line.status, Line.Status.IN_STOCK)

    def _create_user(self, suffix, role):
        user = User(
            phone=f"+254{suffix}",
            full_name=f"Line test {role}",
            role=role,
            status=User.Status.ACTIVE,
        )
        user.set_password("LineTestPassword123!")
        user.save()
        return user

    def _create_line(self, serial_number, **values):
        return Line.objects.create(
            serial_number=serial_number,
            batch=self.batch,
            **values,
        )
