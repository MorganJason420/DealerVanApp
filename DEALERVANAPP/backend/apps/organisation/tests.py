from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.fleet.models import Vehicle

from .models import County, Outlet


class OrganisationManagementApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            phone="+254700000101",
            password="SecurePassword123!",
            full_name="Organisation Admin",
            role=User.Role.ADMINISTRATOR,
            status=User.Status.ACTIVE,
        )
        self.ambassador = User.objects.create_user(
            phone="+254700000102",
            password="SecurePassword123!",
            full_name="Active Ambassador",
            role=User.Role.BRAND_AMBASSADOR,
            status=User.Status.ACTIVE,
        )
        self.driver = User.objects.create_user(
            phone="+254700000103",
            password="SecurePassword123!",
            full_name="Active Driver",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        self.other_driver = User.objects.create_user(
            phone="+254700000104",
            password="SecurePassword123!",
            full_name="Other Driver",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        self.county = County.objects.create(name="Nairobi", code="NBI")
        self.outlet = Outlet.objects.create(
            county=self.county,
            name="Central Outlet",
            code="CENTRAL",
        )
        self.vehicle = Vehicle.objects.create(
            registration_number="KDA 101A",
            make="Toyota",
            model="Hiace",
            year=2024,
            vehicle_type="Van",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_counties_and_outlets_are_manageable_and_audited(self):
        county = self.client.post(
            "/api/v1/organisation/counties/",
            {"name": "Mombasa", "code": "MSA"},
            format="json",
        )
        self.assertEqual(county.status_code, 201)

        outlet = self.client.post(
            "/api/v1/organisation/outlets/",
            {
                "county": county.data["id"],
                "name": "Port Outlet",
                "code": "PORT",
                "address": "Mombasa",
            },
            format="json",
        )
        self.assertEqual(outlet.status_code, 201)
        self.assertEqual(outlet.data["county_name"], "Mombasa")

        deactivated = self.client.patch(
            f"/api/v1/organisation/counties/{county.data['id']}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(deactivated.status_code, 200)
        county_update = self.client.patch(
            f"/api/v1/organisation/counties/{county.data['id']}/",
            {"name": "Mombasa County"},
            format="json",
        )
        self.assertEqual(county_update.status_code, 200)
        inactive_counties = self.client.get(
            "/api/v1/organisation/counties/?is_active=false"
        )
        self.assertEqual(inactive_counties.data["count"], 1)

        inactive_county_assignment = self.client.post(
            "/api/v1/organisation/driver-assignments/",
            {
                "driver": self.driver.pk,
                "outlet": outlet.data["id"],
                "effective_from": "2026-01-01",
            },
            format="json",
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/organisation/outlets/",
                {
                    "county": county.data["id"],
                    "name": "New Outlet",
                    "code": "NEW",
                },
                format="json",
            ).status_code,
            400,
        )
        self.assertEqual(inactive_county_assignment.status_code, 400)
        outlet_detail = self.client.get(
            f"/api/v1/organisation/outlets/{outlet.data['id']}/"
        )
        self.assertEqual(outlet_detail.status_code, 200)
        self.assertEqual(outlet_detail.data["county_name"], "Mombasa County")
        self.assertEqual(
            self.client.delete(
                f"/api/v1/organisation/outlets/{outlet.data['id']}/"
            ).status_code,
            405,
        )
        self.assertEqual(
            AuditEvent.objects.filter(
                target_table="organisation.county",
                target_id=str(county.data["id"]),
            ).count(),
            3,
        )

    def test_non_administrators_cannot_manage_organisation(self):
        self.client.force_authenticate(user=self.driver)
        response = self.client.post(
            "/api/v1/organisation/counties/",
            {"name": "Nakuru", "code": "NKR"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(County.objects.filter(code="NKR").exists())

    def test_search_and_filter_include_inactive_records_for_administrators(self):
        self.outlet.is_active = False
        self.outlet.save(update_fields=["is_active"])

        counties = self.client.get("/api/v1/organisation/counties/?search=Nai")
        outlets = self.client.get(
            "/api/v1/organisation/outlets/?search=Central&is_active=false&county="
            + str(self.county.pk)
        )

        self.assertEqual(counties.data["count"], 1)
        self.assertEqual(outlets.data["count"], 1)
        self.assertEqual(outlets.data["results"][0]["id"], self.outlet.pk)
        detail = self.client.get(
            f"/api/v1/organisation/counties/{self.county.pk}/"
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["code"], "NBI")

    def test_assignment_lifecycle_rejects_overlaps_and_allows_transfer(self):
        create_url = "/api/v1/organisation/ambassador-assignments/"
        first = self.client.post(
            create_url,
            {
                "ambassador": self.ambassador.pk,
                "outlet": self.outlet.pk,
                "effective_from": "2026-01-01",
                "reason": "Initial assignment",
            },
            format="json",
        )
        self.assertEqual(first.status_code, 201)

        overlap = self.client.post(
            create_url,
            {
                "ambassador": self.ambassador.pk,
                "outlet": self.outlet.pk,
                "effective_from": "2026-02-01",
            },
            format="json",
        )
        self.assertEqual(overlap.status_code, 400)

        closed = self.client.patch(
            f"{create_url}{first.data['id']}/",
            {"effective_to": "2026-02-28"},
            format="json",
        )
        self.assertEqual(closed.status_code, 200)
        transferred = self.client.post(
            create_url,
            {
                "ambassador": self.ambassador.pk,
                "outlet": self.outlet.pk,
                "effective_from": "2026-03-01",
            },
            format="json",
        )
        self.assertEqual(transferred.status_code, 201)

        invalid_dates = self.client.patch(
            f"{create_url}{transferred.data['id']}/",
            {"effective_to": "2026-02-28"},
            format="json",
        )
        self.assertEqual(invalid_dates.status_code, 400)
        self.assertGreaterEqual(
            AuditEvent.objects.filter(
                target_table="organisation.brandambassadorassignment"
            ).count(),
            3,
        )

    def test_assignments_require_active_role_and_active_outlet(self):
        inactive_outlet = Outlet.objects.create(
            county=self.county,
            name="Closed Outlet",
            code="CLOSED",
            is_active=False,
        )
        inactive_outlet_response = self.client.post(
            "/api/v1/organisation/driver-assignments/",
            {
                "driver": self.driver.pk,
                "outlet": inactive_outlet.pk,
                "effective_from": "2026-01-01",
            },
            format="json",
        )
        wrong_role_response = self.client.post(
            "/api/v1/organisation/driver-assignments/",
            {
                "driver": self.ambassador.pk,
                "outlet": self.outlet.pk,
                "effective_from": "2026-01-01",
            },
            format="json",
        )

        self.assertEqual(inactive_outlet_response.status_code, 400)
        self.assertEqual(wrong_role_response.status_code, 400)

    def test_vehicle_assignments_validate_dates_and_conflicts(self):
        url = "/api/v1/organisation/vehicle-driver-assignments/"
        first = self.client.post(
            url,
            {
                "vehicle": self.vehicle.pk,
                "driver": self.driver.pk,
                "effective_from": "2026-01-01",
            },
            format="json",
        )
        self.assertEqual(first.status_code, 201)

        conflicting_driver = self.client.post(
            url,
            {
                "vehicle": self.vehicle.pk,
                "driver": self.other_driver.pk,
                "effective_from": "2026-02-01",
            },
            format="json",
        )
        self.assertEqual(conflicting_driver.status_code, 400)

        invalid_dates = self.client.post(
            "/api/v1/organisation/vehicle-outlet-assignments/",
            {
                "vehicle": self.vehicle.pk,
                "outlet": self.outlet.pk,
                "effective_from": "2026-03-01",
                "effective_to": "2026-02-28",
            },
            format="json",
        )
        self.assertEqual(invalid_dates.status_code, 400)

    def test_assignment_options_are_administrator_scoped(self):
        options = self.client.get("/api/v1/organisation/assignment-options/")
        self.assertEqual(options.status_code, 200)
        self.assertEqual(options.data["outlets"][0]["id"], self.outlet.pk)

        self.client.force_authenticate(user=self.driver)
        forbidden = self.client.get("/api/v1/organisation/assignment-options/")
        self.assertEqual(forbidden.status_code, 403)
