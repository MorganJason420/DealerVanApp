from datetime import date
from types import SimpleNamespace
from unittest import skipUnless

from common.middleware import ActorContextMiddleware
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.http import HttpResponse
from django.test import TransactionTestCase

from apps.accounts.models import User
from apps.fleet.models import Vehicle
from apps.notifications.models import Notification
from apps.trips.models import Trip


@skipUnless(connection.vendor == "postgresql", "PostgreSQL RLS integration tests")
class ActorContextRlsTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.admin = self._create_user("700000001", User.Role.ADMINISTRATOR)
        self.ambassador = self._create_user("700000002", User.Role.BRAND_AMBASSADOR)
        self.driver = self._create_user("700000003", User.Role.DRIVER)
        self.other_driver = self._create_user("700000004", User.Role.DRIVER)
        self._set_actor(str(self.admin.pk), User.Role.ADMINISTRATOR)
        try:
            vehicle = Vehicle.objects.create(
                registration_number="RLS-TEST-1",
                make="Test",
                model="Van",
                year=2025,
                vehicle_type="Van",
            )
            for index, driver in enumerate((self.driver, self.other_driver), start=1):
                Trip.objects.create(
                    reference=f"RLS-TEST-{index}",
                    driver=driver,
                    vehicle=vehicle,
                    origin="Test origin",
                    destination="Test destination",
                    purpose="RLS integration test",
                    scheduled_date=date(2025, 1, index),
                    created_by=self.admin,
                )
            for user in (self.admin, self.ambassador, self.driver, self.other_driver):
                Notification.objects.create(
                    recipient=user,
                    title="RLS test",
                    body="RLS integration test",
                )
        finally:
            self._set_actor("0", "")

    def test_request_actor_scopes_trip_and_notification_queries(self):
        self._assert_forced_rls("trips_trip")
        self._assert_forced_rls("notifications_notification")

        cases = (
            (
                self.admin,
                User.Role.ADMINISTRATOR,
                {self.driver.pk, self.other_driver.pk},
                {self.admin.pk, self.ambassador.pk, self.driver.pk, self.other_driver.pk},
            ),
            (self.ambassador, User.Role.BRAND_AMBASSADOR, set(), {self.ambassador.pk}),
            (self.driver, User.Role.DRIVER, {self.driver.pk}, {self.driver.pk}),
            (AnonymousUser(), "", set(), set()),
        )
        for user, role, expected_drivers, expected_recipients in cases:
            with self.subTest(role=role or "anonymous"):
                request = SimpleNamespace(user=user, method="GET")
                response = ActorContextMiddleware(self._query_rls_tables)(request)

                self.assertEqual(response.status_code, 200)
                expected_actor_id = str(user.pk) if user.is_authenticated else "0"
                self.assertEqual(self.observed["actor"], (expected_actor_id, role))
                self.assertEqual(self.observed["drivers"], expected_drivers)
                self.assertEqual(self.observed["recipients"], expected_recipients)
                self.assertEqual(self._current_actor(), ("0", ""))

    def test_actor_context_is_reset_when_request_raises(self):
        request = SimpleNamespace(user=self.driver, method="GET")

        def fail_request(request):
            self.assertEqual(request.method, "GET")
            raise RuntimeError("request failed")

        with self.assertRaisesRegex(RuntimeError, "request failed"):
            ActorContextMiddleware(fail_request)(request)

        self.assertEqual(self._current_actor(), ("0", ""))

    def _query_rls_tables(self, request):
        self.assertEqual(request.method, "GET")
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_setting('dealervan.actor_id', true), "
                "current_setting('dealervan.actor_role', true)"
            )
            actor = cursor.fetchone()
        self.observed = {
            "actor": actor,
            "drivers": set(Trip.objects.values_list("driver_id", flat=True)),
            "recipients": set(Notification.objects.values_list("recipient_id", flat=True)),
        }
        return HttpResponse(status=200)

    def _create_user(self, suffix, role):
        user = User(
            phone=f"+254{suffix}",
            full_name=f"RLS {role}",
            role=role,
            status=User.Status.ACTIVE,
        )
        user.set_password("RlsTestPassword123!")
        user.save()
        return user

    @staticmethod
    def _set_actor(actor_id, role):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('dealervan.actor_id', %s, false), "
                "set_config('dealervan.actor_role', %s, false)",
                [actor_id, role],
            )

    @staticmethod
    def _current_actor():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_setting('dealervan.actor_id', true), "
                "current_setting('dealervan.actor_role', true)"
            )
            return cursor.fetchone()

    def _assert_forced_rls(self, table_name):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT relrowsecurity, relforcerowsecurity "
                "FROM pg_class WHERE oid = to_regclass(%s)",
                [table_name],
            )
            self.assertEqual(cursor.fetchone(), (True, True))
