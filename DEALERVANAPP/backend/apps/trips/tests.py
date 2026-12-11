from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.fleet.models import Vehicle, VehicleDriverAssignment, VehicleOutletAssignment
from apps.organisation.models import County, DriverAssignment, Outlet

from .models import Trip, TripStop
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
        trip = Trip(
            driver=driver,
            vehicle=vehicle,
            outlet=outlet,
            scheduled_date=today,
        )

        TripViewSet().validate_assignment(trip)


class TripOperationsApiTests(APITestCase):
    def setUp(self):
        self.admin = self._create_user("700000211", User.Role.ADMINISTRATOR)
        self.driver = self._create_user("700000212", User.Role.DRIVER)
        self.other_driver = self._create_user("700000213", User.Role.DRIVER)
        county = County.objects.create(name="Trip County", code="TRIP-COUNTY")
        self.outlet = Outlet.objects.create(
            county=county,
            name="Trip Outlet",
            code="TRIP-OUTLET",
        )
        self.vehicle = Vehicle.objects.create(
            registration_number="KDT 211A",
            make="Toyota",
            model="Hiace",
            year=2024,
            vehicle_type="Van",
        )
        today = timezone.localdate()
        start = today - timedelta(days=30)
        end = today + timedelta(days=30)
        for driver in (self.driver, self.other_driver):
            DriverAssignment.objects.create(
                driver=driver,
                outlet=self.outlet,
                effective_from=start,
                effective_to=end,
            )
        VehicleOutletAssignment.objects.create(
            vehicle=self.vehicle,
            outlet=self.outlet,
            effective_from=start,
            effective_to=end,
        )
        VehicleDriverAssignment.objects.create(
            vehicle=self.vehicle,
            driver=self.driver,
            effective_from=start,
            effective_to=end,
        )
        self.client = APIClient()

    def _create_user(self, suffix, role):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="TripTestPassword123!",
            full_name=f"Trip {role}",
            role=role,
            status=User.Status.ACTIVE,
        )

    def _create_trip(self, reference="TRIP-API-001"):
        self.client.force_login(self.admin)
        response = self.client.post(
            "/api/v1/trips/",
            {
                "reference": reference,
                "driver": self.driver.pk,
                "vehicle": self.vehicle.pk,
                "outlet": self.outlet.pk,
                "origin": "Nairobi",
                "destination": "Nakuru",
                "purpose": "Field visit",
                "scheduled_date": timezone.localdate().isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def test_create_validates_assignment_and_records_history(self):
        self.client.force_login(self.admin)
        payload = {
            "reference": "TRIP-ASSIGN-001",
            "driver": self.driver.pk,
            "vehicle": self.vehicle.pk,
            "outlet": self.outlet.pk,
            "origin": "Nairobi",
            "destination": "Nakuru",
            "purpose": "Field visit",
            "scheduled_date": timezone.localdate().isoformat(),
        }
        response = self.client.post("/api/v1/trips/", payload, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        trip_id = response.data["id"]
        detail = self.client.get(f"/api/v1/trips/{trip_id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["outlet"], self.outlet.pk)
        self.assertEqual(detail.data["status"], Trip.Status.ASSIGNED)
        self.assertEqual(detail.data["status_history"][0]["action"], "TRIP_CREATED")

        duplicate = self.client.post(
            "/api/v1/trips/",
            {**payload, "reference": "TRIP-ASSIGN-002"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_driver_start_and_complete_validate_odometer_and_vehicle_status(self):
        trip_id = self._create_trip()
        self.client.force_login(self.driver)
        self.vehicle.current_odometer = 100
        self.vehicle.save(update_fields=["current_odometer"])

        invalid_start = self.client.post(
            f"/api/v1/trips/{trip_id}/start/",
            {"start_odometer": 99},
            format="json",
        )
        self.assertEqual(invalid_start.status_code, 400)
        start = self.client.post(
            f"/api/v1/trips/{trip_id}/start/",
            {"start_odometer": 101},
            format="json",
        )
        self.assertEqual(start.status_code, 200, start.data)

        invalid_complete = self.client.post(
            f"/api/v1/trips/{trip_id}/complete/",
            {"end_odometer": 99},
            format="json",
        )
        self.assertEqual(invalid_complete.status_code, 400)

        complete = self.client.post(
            f"/api/v1/trips/{trip_id}/complete/",
            {"end_odometer": 140},
            format="json",
        )
        self.assertEqual(complete.status_code, 200, complete.data)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.current_odometer, 140)
        self.assertEqual(self.vehicle.status, Vehicle.Status.ASSIGNED)
        self.assertEqual(complete.data["status"], Trip.Status.COMPLETED)
        self.assertEqual(len(complete.data["status_history"]), 3)

    def test_driver_cannot_view_or_change_another_drivers_trip(self):
        trip_id = self._create_trip()
        self.client.force_login(self.other_driver)

        response = self.client.get(f"/api/v1/trips/{trip_id}/")
        self.assertEqual(response.status_code, 404)
        response = self.client.post(
            f"/api/v1/trips/{trip_id}/start/",
            {"start_odometer": 100},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_driver_cannot_create_trips_and_admin_can_cancel_with_reason(self):
        self.client.force_login(self.driver)
        denied = self.client.post(
            "/api/v1/trips/",
            {
                "reference": "TRIP-DENIED-001",
                "driver": self.driver.pk,
                "vehicle": self.vehicle.pk,
                "outlet": self.outlet.pk,
                "origin": "Nairobi",
                "destination": "Nakuru",
                "purpose": "Field visit",
                "scheduled_date": timezone.localdate().isoformat(),
            },
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        trip_id = self._create_trip("TRIP-CANCEL-001")
        cancelled = self.client.post(
            f"/api/v1/trips/{trip_id}/cancel/",
            {"reason": "Operations changed"},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(cancelled.data["status"], Trip.Status.CANCELLED)
        self.assertEqual(cancelled.data["status_history"][-1]["action"], "TRIP_CANCELLED")

    def test_driver_records_stop_arrival_and_departure_for_assigned_trip(self):
        trip_id = self._create_trip("TRIP-STOPS-001")
        self.client.force_login(self.admin)
        created_stop = self.client.post(
            "/api/v1/trips/stops/",
            {
                "trip": trip_id,
                "sequence": 1,
                "location": "Naivasha",
                "notes": "Customer visit",
            },
            format="json",
        )
        self.assertEqual(created_stop.status_code, 201, created_stop.data)
        stop_id = created_stop.data["id"]

        self.client.force_login(self.driver)
        started = self.client.post(
            f"/api/v1/trips/{trip_id}/start/",
            {"start_odometer": 200},
            format="json",
        )
        self.assertEqual(started.status_code, 200, started.data)
        arrived = self.client.post(f"/api/v1/trips/stops/{stop_id}/arrive/", {}, format="json")
        self.assertEqual(arrived.status_code, 200, arrived.data)
        departed = self.client.post(f"/api/v1/trips/stops/{stop_id}/depart/", {}, format="json")
        self.assertEqual(departed.status_code, 200, departed.data)
        self.assertTrue(departed.data["actual_arrival"])
        self.assertTrue(departed.data["actual_departure"])
        self.assertEqual(TripStop.objects.filter(pk=stop_id).count(), 1)

    def test_driver_abort_and_administrator_intervention_preserve_history(self):
        driver_trip_id = self._create_trip("TRIP-ABORT-001")
        self.client.force_login(self.driver)
        started = self.client.post(
            f"/api/v1/trips/{driver_trip_id}/start/",
            {"start_odometer": 300},
            format="json",
        )
        self.assertEqual(started.status_code, 200, started.data)
        aborted = self.client.post(
            f"/api/v1/trips/{driver_trip_id}/abort/",
            {"reason": "Unsafe road conditions", "end_odometer": 320},
            format="json",
        )
        self.assertEqual(aborted.status_code, 200, aborted.data)
        self.assertEqual(aborted.data["status"], Trip.Status.ABORTED)
        self.assertEqual(aborted.data["status_history"][-1]["action"], "TRIP_ABORTED")

        admin_trip_id = self._create_trip("TRIP-INTERVENTION-001")
        self.client.force_login(self.driver)
        started = self.client.post(
            f"/api/v1/trips/{admin_trip_id}/start/",
            {"start_odometer": 321},
            format="json",
        )
        self.assertEqual(started.status_code, 200, started.data)
        self.client.force_login(self.admin)
        intervention = self.client.post(
            f"/api/v1/trips/{admin_trip_id}/intervene/",
            {"reason": "Safety escalation", "end_odometer": 330},
            format="json",
        )
        self.assertEqual(intervention.status_code, 200, intervention.data)
        self.assertEqual(intervention.data["status"], Trip.Status.ABORTED)
        self.assertEqual(
            intervention.data["status_history"][-1]["action"],
            "ADMIN_TRIP_INTERVENTION",
        )
