from datetime import timedelta

from apps.accounts.models import User
from apps.fleet.models import Vehicle, VehicleDriverAssignment, VehicleOutletAssignment
from apps.organisation.models import County, DriverAssignment, Outlet
from django.test import TestCase
from django.utils import timezone

from .models import Trip
from .views import TripViewSet


class TripAssignmentEligibilityTests(TestCase):
    def test_assignments_with_future_end_dates_are_current(self):
        driver = User.objects.create_user(
            phone="+254700000201",
            password="SecurePassword123!",
            full_name="Assigned Driver",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        county = County.objects.create(name="Kiambu", code="KBU")
        outlet = Outlet.objects.create(
            county=county,
            name="Ruiru Outlet",
            code="RUIRU",
        )
        vehicle = Vehicle.objects.create(
            registration_number="KDB 202B",
            make="Toyota",
            model="Hiace",
            year=2024,
            vehicle_type="Van",
        )
        today = timezone.localdate()
        start = today - timedelta(days=30)
        end = today + timedelta(days=30)
        DriverAssignment.objects.create(
            driver=driver,
            outlet=outlet,
            effective_from=start,
            effective_to=end,
        )
        VehicleOutletAssignment.objects.create(
            vehicle=vehicle,
            outlet=outlet,
            effective_from=start,
            effective_to=end,
        )
        VehicleDriverAssignment.objects.create(
            vehicle=vehicle,
            driver=driver,
            effective_from=start,
            effective_to=end,
        )
        trip = Trip(driver=driver, vehicle=vehicle)

        TripViewSet().validate_assignment(trip)
