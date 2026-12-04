from datetime import timedelta

from apps.accounts.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Vehicle, VehicleDriverAssignment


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
