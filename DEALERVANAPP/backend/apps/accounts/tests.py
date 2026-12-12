from django.test import TestCase
from rest_framework.test import APIClient

from apps.audit.models import AuditEvent
from apps.organisation.models import (
    BrandAmbassadorAssignment,
    County,
    Outlet,
)

from .models import User


class ActiveAccountPermissionTests(TestCase):
    def test_suspended_existing_session_cannot_read_profile(self):
        user = User.objects.create_user(
            phone="+254700000001",
            password="SecurePassword123!",
            full_name="Test Driver",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        client = APIClient()
        client.force_authenticate(user=user)

        self.assertEqual(client.get("/api/v1/accounts/me/").status_code, 200)

        user.status = User.Status.SUSPENDED
        user.save(update_fields=["status"])
        self.assertEqual(client.get("/api/v1/accounts/me/").status_code, 403)


class AdministratorAccountApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            phone="+254700000010",
            password="SecurePassword123!",
            full_name="Admin One",
            role=User.Role.ADMINISTRATOR,
            status=User.Status.ACTIVE,
        )
        self.ambassador = User.objects.create_user(
            phone="+254700000011",
            password="SecurePassword123!",
            full_name="Ambassador One",
            role=User.Role.BRAND_AMBASSADOR,
            status=User.Status.ACTIVE,
        )
        self.driver = User.objects.create_user(
            phone="+254700000012",
            password="SecurePassword123!",
            full_name="Driver One",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)

    def _create_payload(self, **overrides):
        payload = {
            "phone": "+254700000020",
            "full_name": "New Account",
            "role": User.Role.DRIVER,
            "password": "OtherSecurePassword456!",
            "password_confirmation": "OtherSecurePassword456!",
        }
        payload.update(overrides)
        return payload

    def test_existing_session_login_flow_remains_intact(self):
        client = APIClient()
        response = client.post(
            "/api/v1/accounts/login/",
            {"phone": self.admin.phone, "password": "SecurePassword123!"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], User.Role.ADMINISTRATOR)
        self.assertNotIn("password", response.data)
        self.assertEqual(client.get("/api/v1/accounts/me/").status_code, 200)

    def test_public_registration_creates_pending_non_administrator_account(self):
        response = APIClient().post(
            "/api/v1/accounts/register/",
            {
                "phone": "+254700000099",
                "full_name": "New Ambassador",
                "role": User.Role.BRAND_AMBASSADOR,
                "password": "RegistrationPassword789!",
                "password_confirmation": "RegistrationPassword789!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        registered = User.objects.get(phone="+254700000099")
        self.assertEqual(registered.status, User.Status.PENDING)
        self.assertTrue(registered.check_password("RegistrationPassword789!"))
        self.assertNotIn("password", response.content.decode().lower())

        administrator_registration = APIClient().post(
            "/api/v1/accounts/register/",
            {
                "phone": "+254700000098",
                "full_name": "Public Administrator",
                "role": User.Role.ADMINISTRATOR,
                "password": "RegistrationPassword789!",
                "password_confirmation": "RegistrationPassword789!",
            },
            format="json",
        )
        self.assertEqual(administrator_registration.status_code, 400)
        self.assertFalse(User.objects.filter(phone="+254700000098").exists())

    def test_administrator_can_list_filter_and_retrieve_user_profile(self):
        county = County.objects.create(name="Nairobi", code="NBI")
        outlet = Outlet.objects.create(
            county=county,
            name="Central Outlet",
            code="CENTRAL",
        )
        BrandAmbassadorAssignment.objects.create(
            ambassador=self.ambassador,
            outlet=outlet,
            effective_from="2026-01-01",
        )

        response = self.admin_client.get(
            "/api/v1/accounts/users/",
            {"search": "Ambassador", "role": "BRAND_AMBASSADOR", "status": "ACTIVE"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        account = response.data["results"][0]
        self.assertEqual(account["id"], self.ambassador.pk)
        self.assertEqual(account["organization"]["county"], "Nairobi")
        self.assertEqual(account["organization"]["outlet"], "Central Outlet")
        self.assertNotIn("password", account)

        profile = self.admin_client.get(
            f"/api/v1/accounts/users/{self.ambassador.pk}/"
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data["phone"], self.ambassador.phone)
        self.assertEqual(profile.data["role"], User.Role.BRAND_AMBASSADOR)

        local_phone_search = self.admin_client.get(
            "/api/v1/accounts/users/", {"search": "0700000011"}
        )
        self.assertEqual(local_phone_search.data["count"], 1)
        self.assertEqual(
            local_phone_search.data["results"][0]["id"],
            self.ambassador.pk,
        )

        paginated = self.admin_client.get(
            "/api/v1/accounts/users/", {"page_size": 1}
        )
        self.assertEqual(paginated.data["count"], 3)
        self.assertEqual(len(paginated.data["results"]), 1)
        self.assertIsNotNone(paginated.data["next"])

    def test_administrator_can_retrieve_approval_history_with_actor_and_reason(self):
        pending = User.objects.create_user(
            phone="+254700000013",
            password="SecurePassword123!",
            full_name="Pending Driver",
            role=User.Role.DRIVER,
            status=User.Status.PENDING,
        )

        approval = self.admin_client.post(
            f"/api/v1/accounts/approvals/{pending.pk}/",
            {"action": "approve", "reason": "Identity documents verified."},
            format="json",
        )
        self.assertEqual(approval.status_code, 200)

        history = self.admin_client.get(
            f"/api/v1/accounts/users/{pending.pk}/history/"
        )
        self.assertEqual(history.status_code, 200)
        event = history.data["results"][0]
        self.assertEqual(event["action"], "ACCOUNT_APPROVE")
        self.assertEqual(event["actor"]["id"], self.admin.pk)
        self.assertEqual(event["reason"], "Identity documents verified.")
        self.assertEqual(event["previous_status"], User.Status.PENDING)
        self.assertEqual(event["new_status"], User.Status.ACTIVE)
        self.assertNotIn("password", event)

    def test_administrator_can_create_pending_user_without_exposing_password(self):
        password = "OtherSecurePassword456!"
        response = self.admin_client.post(
            "/api/v1/accounts/users/",
            self._create_payload(password=password, password_confirmation=password),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], User.Status.PENDING)
        account = User.objects.get(pk=response.data["id"])
        self.assertTrue(account.check_password(password))
        self.assertNotIn("password", response.data)
        self.assertNotIn("password", response.content.decode().lower())
        pending_login = APIClient().post(
            "/api/v1/accounts/login/",
            {"phone": account.phone, "password": password},
            format="json",
        )
        self.assertEqual(pending_login.status_code, 400)

        history = self.admin_client.get(
            f"/api/v1/accounts/users/{account.pk}/history/"
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(
            history.data["results"][0]["action"],
            "ACCOUNT_CREATED_BY_ADMIN",
        )
        directory = self.admin_client.get("/api/v1/accounts/users/")
        profile = self.admin_client.get(f"/api/v1/accounts/users/{account.pk}/")
        for result in (response, history, directory, profile):
            payload = result.content.decode().lower()
            for sensitive_field in (
                "password",
                "last_login",
                "is_superuser",
                "session",
                "token",
            ):
                with self.subTest(sensitive_field=sensitive_field):
                    self.assertNotIn(sensitive_field, payload)

    def test_duplicate_normalized_phone_is_rejected(self):
        response = self.admin_client.post(
            "/api/v1/accounts/users/",
            self._create_payload(phone="0700000011"),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone", response.data.get("detail", response.data))

    def test_invalid_role_phone_password_and_filters_are_rejected(self):
        cases = [
            ({"role": "SUPERUSER"}, "role"),
            ({"phone": "not-a-phone"}, "phone"),
            ({"password_confirmation": "DifferentPassword789!"}, "password_confirmation"),
            ({"password": "short", "password_confirmation": "short"}, "password"),
        ]
        for overrides, field in cases:
            with self.subTest(field=field):
                response = self.admin_client.post(
                    "/api/v1/accounts/users/",
                    self._create_payload(**overrides),
                    format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data.get("detail", response.data))

        invalid_filter = self.admin_client.get(
            "/api/v1/accounts/users/", {"role": "SUPERUSER"}
        )
        self.assertEqual(invalid_filter.status_code, 400)

    def test_non_administrators_cannot_access_administrative_endpoints(self):
        endpoints = [
            ("get", "/api/v1/accounts/users/"),
            ("get", f"/api/v1/accounts/users/{self.driver.pk}/"),
            ("get", f"/api/v1/accounts/users/{self.driver.pk}/history/"),
            ("post", "/api/v1/accounts/users/"),
            ("post", f"/api/v1/accounts/approvals/{self.driver.pk}/"),
            ("post", f"/api/v1/accounts/users/{self.driver.pk}/password-reset/"),
        ]
        for user in (self.ambassador, self.driver):
            client = APIClient()
            client.force_authenticate(user=user)
            for method, url in endpoints:
                with self.subTest(role=user.role, method=method, url=url):
                    if method == "get":
                        response = client.get(url)
                    else:
                        response = client.post(
                            url,
                            self._create_payload(),
                            format="json",
                        )
                    self.assertEqual(response.status_code, 403)

    def test_unauthenticated_and_pending_administrator_cannot_use_directory(self):
        anonymous_response = APIClient().get("/api/v1/accounts/users/")
        self.assertIn(anonymous_response.status_code, (401, 403))
        anonymous_create = APIClient().post(
            "/api/v1/accounts/users/",
            self._create_payload(role=User.Role.ADMINISTRATOR),
            format="json",
        )
        self.assertIn(anonymous_create.status_code, (401, 403))

        pending_admin = User.objects.create_user(
            phone="+254700000015",
            password="SecurePassword123!",
            full_name="Pending Administrator",
            role=User.Role.ADMINISTRATOR,
            status=User.Status.PENDING,
        )
        client = APIClient()
        client.force_authenticate(user=pending_admin)
        self.assertEqual(client.get("/api/v1/accounts/users/").status_code, 403)

    def test_pending_user_cannot_access_operational_data(self):
        pending = User.objects.create_user(
            phone="+254700000014",
            password="SecurePassword123!",
            full_name="Pending Account",
            role=User.Role.DRIVER,
            status=User.Status.PENDING,
        )
        client = APIClient()
        client.force_authenticate(user=pending)

        self.assertEqual(client.get("/api/v1/trips/").status_code, 403)

    def test_administrator_cannot_change_own_account_status(self):
        response = self.admin_client.post(
            f"/api/v1/accounts/approvals/{self.admin.pk}/",
            {"action": "deactivate"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.status, User.Status.ACTIVE)

    def test_administrator_can_set_an_audited_temporary_password(self):
        response = self.admin_client.post(
            f"/api/v1/accounts/users/{self.driver.pk}/password-reset/",
            {
                "password": "TemporaryRecovery789!",
                "password_confirmation": "TemporaryRecovery789!",
                "reason": "Identity verified in person.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.driver.refresh_from_db()
        self.assertTrue(self.driver.check_password("TemporaryRecovery789!"))
        self.assertNotIn("TemporaryRecovery789!", response.content.decode())
        event = AuditEvent.objects.get(
            action="ACCOUNT_PASSWORD_RESET_BY_ADMIN",
            target_id=str(self.driver.pk),
        )
        self.assertEqual(event.actor_id, self.admin.pk)
        self.assertEqual(event.reason, "Identity verified in person.")
        self.assertNotIn("password", str(event.before).lower())
        self.assertNotIn("password", str(event.after).lower())

        invalid = self.admin_client.post(
            f"/api/v1/accounts/users/{self.driver.pk}/password-reset/",
            {
                "password": "short",
                "password_confirmation": "different",
                "reason": "Invalid reset attempt.",
            },
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(AuditEvent.objects.filter(action="ACCOUNT_PASSWORD_RESET_BY_ADMIN").count(), 1)

        self_reset = self.admin_client.post(
            f"/api/v1/accounts/users/{self.admin.pk}/password-reset/",
            {
                "password": "AnotherTemporaryPassword789!",
                "password_confirmation": "AnotherTemporaryPassword789!",
                "reason": "Must use the account password change flow.",
            },
            format="json",
        )
        self.assertEqual(self_reset.status_code, 400)

    def test_password_change_keeps_current_session_and_records_no_secret(self):
        client = APIClient()
        login = client.post(
            "/api/v1/accounts/login/",
            {"phone": self.driver.phone, "password": "SecurePassword123!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)

        response = client.post(
            "/api/v1/accounts/password/change/",
            {
                "current_password": "SecurePassword123!",
                "new_password": "UpdatedPassword789!",
                "confirmation": "UpdatedPassword789!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(client.get("/api/v1/accounts/me/").status_code, 200)
        self.driver.refresh_from_db()
        self.assertTrue(self.driver.check_password("UpdatedPassword789!"))
        event = AuditEvent.objects.get(
            action="ACCOUNT_PASSWORD_CHANGED",
            target_id=str(self.driver.pk),
        )
        self.assertNotIn("password", str(event.before).lower())
        self.assertNotIn("password", str(event.after).lower())



class LogoutTests(TestCase):
    """Logout must always end the session, even from the cross-origin frontend."""

    FRONTEND = "https://dealervan-frontend.example.com"

    def setUp(self):
        User.objects.create_user(
            phone="+254700000501",
            password="SecurePassword123!",
            full_name="Logout Tester",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        self.client = APIClient(enforce_csrf_checks=True)
        self.headers = {"HTTP_ORIGIN": self.FRONTEND, "secure": True}

    def _login(self):
        token = self.client.get("/api/v1/accounts/csrf-token/", secure=True).data["csrfToken"]
        response = self.client.post(
            "/api/v1/accounts/login/",
            {"phone": "+254700000501", "password": "SecurePassword123!"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
            **self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/accounts/me/", secure=True).status_code, 200)

    def test_logout_with_csrf_token_ends_session(self):
        with self.settings(CSRF_TRUSTED_ORIGINS=[self.FRONTEND]):
            self._login()
            token = self.client.get("/api/v1/accounts/csrf-token/", secure=True).data["csrfToken"]
            response = self.client.post("/api/v1/accounts/logout/", HTTP_X_CSRFTOKEN=token, **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/accounts/me/", secure=True).status_code, 403)

    def test_logout_succeeds_even_when_csrf_check_would_fail(self):
        with self.settings(CSRF_TRUSTED_ORIGINS=[self.FRONTEND]):
            self._login()
        with self.settings(CSRF_TRUSTED_ORIGINS=[]):
            response = self.client.post("/api/v1/accounts/logout/", HTTP_X_CSRFTOKEN="stale", **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/accounts/me/", secure=True).status_code, 403)

    def test_logout_with_expired_session_succeeds(self):
        response = self.client.post("/api/v1/accounts/logout/", **self.headers)
        self.assertEqual(response.status_code, 200)


class AdministratorUserToolsTests(TestCase):
    """Reset links, signing in as a user, and deleting users."""

    def setUp(self):
        self.admin = User.objects.create_user(
            phone="+254700000100",
            password="AdminPassword123!",
            full_name="Ada Admin",
            role=User.Role.ADMINISTRATOR,
            status=User.Status.ACTIVE,
        )
        self.driver = User.objects.create_user(
            phone="+254700000101",
            password="DriverPassword123!",
            full_name="Dan Driver",
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
        )
        self.client = APIClient()
        self.assertTrue(self.client.login(phone=self.admin.phone, password="AdminPassword123!"))

    # ----- Reset links ---------------------------------------------------------

    def _reset_link(self, user):
        response = self.client.post(f"/api/v1/accounts/users/{user.pk}/reset-link/")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_reset_link_lets_the_user_choose_a_new_password_once(self):
        link = self._reset_link(self.driver)
        self.assertEqual(link["expires_in_hours"], 24)
        anonymous = APIClient()

        verify = anonymous.post(
            "/api/v1/accounts/password/reset/verify/",
            {"uid": link["uid"], "token": link["token"]},
            format="json",
        )
        self.assertEqual(verify.status_code, 200)
        self.assertEqual(verify.json()["first_name"], "Dan")

        payload = {
            "uid": link["uid"],
            "token": link["token"],
            "password": "BrandNewPass456!",
            "password_confirmation": "BrandNewPass456!",
        }
        confirm = anonymous.post("/api/v1/accounts/password/reset/confirm/", payload, format="json")
        self.assertEqual(confirm.status_code, 200)
        self.driver.refresh_from_db()
        self.assertTrue(self.driver.check_password("BrandNewPass456!"))

        reused = anonymous.post("/api/v1/accounts/password/reset/confirm/", payload, format="json")
        self.assertEqual(reused.status_code, 400)
        self.assertTrue(
            AuditEvent.objects.filter(
                action="ACCOUNT_PASSWORD_RESET_LINK_CREATED", target_id=str(self.driver.pk)
            ).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                action="ACCOUNT_PASSWORD_RESET_BY_LINK", target_id=str(self.driver.pk)
            ).exists()
        )

    def test_reset_link_rejects_a_bad_token_and_mismatched_passwords(self):
        link = self._reset_link(self.driver)
        anonymous = APIClient()
        bad = anonymous.post(
            "/api/v1/accounts/password/reset/verify/",
            {"uid": link["uid"], "token": "nope"},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)
        mismatch = anonymous.post(
            "/api/v1/accounts/password/reset/confirm/",
            {
                "uid": link["uid"],
                "token": link["token"],
                "password": "BrandNewPass456!",
                "password_confirmation": "Different456!",
            },
            format="json",
        )
        self.assertEqual(mismatch.status_code, 400)
        self.driver.refresh_from_db()
        self.assertTrue(self.driver.check_password("DriverPassword123!"))

    def test_reset_link_is_for_administrators_only_and_not_for_self(self):
        self.assertEqual(
            self.client.post(f"/api/v1/accounts/users/{self.admin.pk}/reset-link/").status_code,
            400,
        )
        driver_client = APIClient()
        driver_client.login(phone=self.driver.phone, password="DriverPassword123!")
        self.assertEqual(
            driver_client.post(f"/api/v1/accounts/users/{self.admin.pk}/reset-link/").status_code,
            403,
        )

    # ----- Sign in as ----------------------------------------------------------

    def test_administrator_can_sign_in_as_a_user_and_return(self):
        response = self.client.post(f"/api/v1/accounts/users/{self.driver.pk}/impersonate/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["impersonator"]["id"], self.admin.pk)

        me = self.client.get("/api/v1/accounts/me/").json()
        self.assertEqual(me["id"], self.driver.pk)
        self.assertEqual(me["impersonator"]["full_name"], "Ada Admin")
        self.driver.refresh_from_db()
        self.assertIsNone(self.driver.last_login)

        # Admin-only endpoints are closed while acting as the driver.
        self.assertEqual(self.client.get("/api/v1/accounts/users/").status_code, 403)
        # The driver's password can't be changed by the Administrator from here.
        change = self.client.post(
            "/api/v1/accounts/password/change/",
            {
                "current_password": "DriverPassword123!",
                "new_password": "Whatever12345!",
                "confirmation": "Whatever12345!",
            },
            format="json",
        )
        self.assertEqual(change.status_code, 403)

        back = self.client.post("/api/v1/accounts/impersonate/stop/")
        self.assertEqual(back.status_code, 200)
        me = self.client.get("/api/v1/accounts/me/").json()
        self.assertEqual(me["id"], self.admin.pk)
        self.assertIsNone(me["impersonator"])
        actions = set(
            AuditEvent.objects.filter(target_id=str(self.driver.pk)).values_list("action", flat=True)
        )
        self.assertIn("ACCOUNT_IMPERSONATION_STARTED", actions)
        self.assertIn("ACCOUNT_IMPERSONATION_ENDED", actions)

    def test_cannot_sign_in_as_administrators_or_inactive_accounts(self):
        other_admin = User.objects.create_user(
            phone="+254700000102",
            password="AdminPassword123!",
            full_name="Other Admin",
            role=User.Role.ADMINISTRATOR,
            status=User.Status.ACTIVE,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/accounts/users/{other_admin.pk}/impersonate/").status_code,
            400,
        )
        self.driver.status = User.Status.SUSPENDED
        self.driver.save(update_fields=["status"])
        self.assertEqual(
            self.client.post(f"/api/v1/accounts/users/{self.driver.pk}/impersonate/").status_code,
            400,
        )

    def test_stop_without_impersonating_is_rejected(self):
        self.assertEqual(self.client.post("/api/v1/accounts/impersonate/stop/").status_code, 400)

    # ----- Delete --------------------------------------------------------------

    def test_administrator_can_delete_a_user_without_records(self):
        response = self.client.delete(f"/api/v1/accounts/users/{self.driver.pk}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(User.objects.filter(pk=self.driver.pk).exists())
        event = AuditEvent.objects.get(action="ACCOUNT_DELETED", target_id=str(self.driver.pk))
        self.assertEqual(event.before["full_name"], "Dan Driver")

    def test_delete_is_refused_when_the_user_has_records(self):
        ambassador = User.objects.create_user(
            phone="+254700000103",
            password="AmbPassword123!",
            full_name="Amy Ambassador",
            role=User.Role.BRAND_AMBASSADOR,
            status=User.Status.ACTIVE,
        )
        county = County.objects.create(name="Nairobi", code="NBI")
        outlet = Outlet.objects.create(county=county, name="Central", code="CEN")
        BrandAmbassadorAssignment.objects.create(
            ambassador=ambassador, outlet=outlet, effective_from="2026-01-01"
        )
        response = self.client.delete(f"/api/v1/accounts/users/{ambassador.pk}/")
        self.assertEqual(response.status_code, 409)
        self.assertIn("Deactivate", response.json()["detail"])
        self.assertTrue(User.objects.filter(pk=ambassador.pk).exists())

    def test_cannot_delete_yourself(self):
        self.assertEqual(self.client.delete(f"/api/v1/accounts/users/{self.admin.pk}/").status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
