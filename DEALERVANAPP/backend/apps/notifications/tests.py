from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User


class NotificationOperationsApiTests(TestCase):
    def setUp(self):
        self.admin = self._create_user("700000051", User.Role.ADMINISTRATOR)
        self.driver = self._create_user("700000052", User.Role.DRIVER)
        self.ambassador = self._create_user("700000053", User.Role.BRAND_AMBASSADOR)
        self.client = APIClient()
        self.client.force_login(self.admin)

    @staticmethod
    def _create_user(suffix, role):
        return User.objects.create_user(
            phone=f"+254{suffix}",
            password="NotificationTestPassword123!",
            full_name=f"Notification {role}",
            role=role,
            status=User.Status.ACTIVE,
        )

    def _create_notification(self, recipient=None, dedupe_key=""):
        return self.client.post(
            "/api/v1/notifications/create/",
            {
                "recipient": (recipient or self.driver).pk,
                "title": "Trip assignment updated",
                "body": "Your assigned trip has changed.",
                "data": {"trip_id": 25},
                "dedupe_key": dedupe_key,
            },
            format="json",
        )

    def test_administrator_can_create_persistent_notification_and_dedupe_retries(self):
        first = self._create_notification(dedupe_key="trip-25-update")
        self.assertEqual(first.status_code, 201, first.data)
        self.client.force_login(self.driver)
        listing = self.client.get("/api/v1/notifications/")
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(len(listing.data["results"][0]["deliveries"]), 1)
        self.assertEqual(first.data["deliveries"][0]["channel"], "IN_APP")
        self.assertIsNotNone(first.data["deliveries"][0]["delivered_at"])

        self.client.force_login(self.admin)
        duplicate = self._create_notification(dedupe_key="trip-25-update")
        self.assertEqual(duplicate.status_code, 200, duplicate.data)
        self.assertEqual(duplicate.data["id"], first.data["id"])
        self.client.force_login(self.driver)
        self.assertEqual(self.client.get("/api/v1/notifications/").data["count"], 1)

    def test_users_only_see_their_own_notifications_and_can_read_all(self):
        first = self._create_notification()
        self.assertEqual(first.status_code, 201, first.data)
        second = self._create_notification(recipient=self.driver, dedupe_key="another")
        self.assertEqual(second.status_code, 201, second.data)

        self.client.force_login(self.ambassador)
        self.assertEqual(self.client.get("/api/v1/notifications/").data["count"], 0)
        self.assertEqual(
            self.client.post(
                f"/api/v1/notifications/{first.data['id']}/read/",
                {},
                format="json",
            ).status_code,
            404,
        )

        self.client.force_login(self.driver)
        listing = self.client.get("/api/v1/notifications/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 2)
        first_id = listing.data["results"][0]["id"]
        read = self.client.post(
            f"/api/v1/notifications/{first_id}/read/",
            {},
            format="json",
        )
        self.assertEqual(read.status_code, 200, read.data)
        self.assertTrue(read.data["is_read"])
        first_read_at = read.data["read_at"]

        repeated_read = self.client.post(
            f"/api/v1/notifications/{first_id}/read/",
            {},
            format="json",
        )
        self.assertEqual(repeated_read.data["read_at"], first_read_at)

        read_all = self.client.post("/api/v1/notifications/read_all/", {}, format="json")
        self.assertEqual(read_all.status_code, 200)
        self.assertEqual(read_all.data["updated"], 1)
        unread = self.client.get("/api/v1/notifications/?is_read=false")
        self.assertEqual(unread.status_code, 200)
        self.assertEqual(unread.data["count"], 0)

        history = self.client.get(
            f"/api/v1/notifications/{first_id}/delivery_history/"
        )
        self.assertEqual(history.status_code, 200, history.data)
        self.assertEqual(len(history.data), 1)

    def test_non_administrator_cannot_create_notifications(self):
        self.client.force_login(self.driver)
        response = self._create_notification()

        self.assertEqual(response.status_code, 403)
        self.client.force_login(self.driver)
        self.assertEqual(self.client.get("/api/v1/notifications/").data["count"], 0)

    def test_recipient_must_be_an_active_account_and_data_must_be_an_object(self):
        self.driver.status = User.Status.SUSPENDED
        self.driver.save(update_fields=["status"])
        response = self._create_notification()
        self.assertEqual(response.status_code, 400)

        self.driver.status = User.Status.ACTIVE
        self.driver.save(update_fields=["status"])
        invalid_data = self.client.post(
            "/api/v1/notifications/create/",
            {
                "recipient": self.driver.pk,
                "title": "Invalid payload",
                "body": "Data must be an object.",
                "data": ["not", "an", "object"],
            },
            format="json",
        )
        self.assertEqual(invalid_data.status_code, 400)
        self.client.force_login(self.driver)
        self.assertEqual(self.client.get("/api/v1/notifications/").data["count"], 0)
