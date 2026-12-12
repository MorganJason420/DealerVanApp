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
            set(Line.objects.filter(pk__in=[line.pk for line in lines]).values_list("allocated_to_id", flat=True)),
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
        unauthorized_response = self.api_client.post("/api/v1/lines/register/", registration_data, format="json")
        self.assertEqual(unauthorized_response.status_code, 404)
        self.assertFalse(LineRegistration.objects.filter(line=line).exists())

        self.api_client.force_authenticate(user=self.ambassador)
        registration_response = self.api_client.post("/api/v1/lines/register/", registration_data, format="json")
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
        repeat_response = self.api_client.post("/api/v1/lines/register/", registration_data, format="json")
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


LABEL_START = "89254021474272037002"
LABEL_END = "89254021474272037994"


class SimBoxApiTests(APITestCase):
    """Boxes of SIM cards: add from the label, hand out, deliver, sell, track."""

    def setUp(self):
        self.admin = self._user("700000051", User.Role.ADMINISTRATOR)
        self.ambassador = self._user("700000052", User.Role.BRAND_AMBASSADOR)
        self.other_ambassador = self._user("700000053", User.Role.BRAND_AMBASSADOR)
        self.driver = self._user("700000054", User.Role.DRIVER)
        self.client_api = APIClient()

    @staticmethod
    def _user(phone, role):
        return User.objects.create_user(
            phone=f"+254{phone}",
            password="SecurePassword123!",
            full_name=f"{role.title()} {phone[-2:]}",
            role=role,
            status=User.Status.ACTIVE,
        )

    def _as(self, user):
        self.client_api.force_authenticate(user=user)
        return self.client_api

    def _add_label_box(self, **extra):
        payload = {
            "reference": "787561_GD0072137",
            "box_number": "38",
            "start_serial": LABEL_START,
            "end_serial": LABEL_END,
            "quantity": 100,
            "activate_by": "2029-01-03",
        }
        payload.update(extra)
        return self._as(self.admin).post("/api/v1/lines/batches/", payload, format="json")

    def test_iccid_range_matches_the_box_label(self):
        from .models import iccid_range

        serials = iccid_range(LABEL_START, LABEL_END)
        self.assertEqual(len(serials), 100)
        self.assertEqual(serials[0], LABEL_START)
        self.assertEqual(serials[-1], LABEL_END)
        with self.assertRaises(ValueError):
            iccid_range("89254021474272037003", LABEL_END)  # bad check digit
        with self.assertRaises(ValueError):
            iccid_range(LABEL_END, LABEL_START)

    def test_adding_a_box_creates_every_sim_card(self):
        response = self._add_label_box()
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["name"], "Box 38 · 787561_GD0072137")
        self.assertEqual(body["counts"]["total"], 100)
        self.assertEqual(body["counts"]["remaining"], 100)
        self.assertIsNone(body["holder"])
        self.assertEqual(Line.objects.filter(status=Line.Status.IN_STOCK).count(), 100)

        again = self._add_label_box()
        self.assertEqual(again.status_code, 400)

    def test_quantity_must_match_the_serial_range(self):
        response = self._add_label_box(quantity=50)
        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity", str(response.json()))
        self.assertFalse(LineBatch.objects.exists())

    def _box(self):
        return LineBatch.objects.get(pk=self._add_label_box().json()["id"])

    def test_box_given_to_an_ambassador_can_be_sold_and_counts_update(self):
        box = self._box()
        response = self._as(self.admin).post(f"/api/v1/lines/batches/{box.pk}/assign/", {"holder": self.ambassador.pk}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["holder"]["id"], self.ambassador.pk)
        self.assertEqual(Line.objects.filter(allocated_to=self.ambassador, status=Line.Status.ALLOCATED).count(), 100)

        sale = self._as(self.ambassador).post(
            "/api/v1/lines/register/",
            {
                "serial_number": LABEL_START,
                "customer_name": "Wanjiru Kamau",
                "customer_phone": "0711 222 333",
                "activation_confirmed": True,
            },
            format="json",
        )
        self.assertEqual(sale.status_code, 201, sale.content)
        self.assertEqual(LineRegistration.objects.get().customer_phone, "+254711222333")
        self.assertEqual(sale.json()["box"]["remaining"], 99)

        mine = self._as(self.ambassador).get("/api/v1/lines/batches/").json()
        results = mine["results"] if isinstance(mine, dict) else mine
        self.assertEqual(results[0]["counts"]["sold"], 1)
        self.assertEqual(results[0]["counts"]["remaining"], 99)

    def test_sale_needs_customer_name_and_phone(self):
        box = self._box()
        self._as(self.admin).post(f"/api/v1/lines/batches/{box.pk}/assign/", {"holder": self.ambassador.pk})
        response = self._as(self.ambassador).post(
            "/api/v1/lines/register/",
            {"serial_number": LABEL_START, "activation_confirmed": True},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        errors = str(response.json())
        self.assertIn("customer_name", errors)
        self.assertIn("customer_phone", errors)

    def test_driver_delivers_box_to_the_ambassador(self):
        box = self._box()
        missing_target = self._as(self.admin).post(f"/api/v1/lines/batches/{box.pk}/assign/", {"holder": self.driver.pk}, format="json")
        self.assertEqual(missing_target.status_code, 400)

        response = self._as(self.admin).post(
            f"/api/v1/lines/batches/{box.pk}/assign/",
            {"holder": self.driver.pk, "deliver_to": self.ambassador.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Line.objects.filter(status=Line.Status.IN_STOCK).count(), 100)

        driver_view = self._as(self.driver).get("/api/v1/lines/batches/").json()
        driver_rows = driver_view["results"] if isinstance(driver_view, dict) else driver_view
        self.assertEqual(len(driver_rows), 1)
        self.assertEqual(driver_rows[0]["deliver_to"]["id"], self.ambassador.pk)

        # SIMs in a box out for delivery can't be handed out one by one.
        line = Line.objects.filter(batch=box).first()
        blocked = self._as(self.admin).post(f"/api/v1/lines/{line.pk}/allocate/", {"ambassador": self.other_ambassador.pk}, format="json")
        self.assertEqual(blocked.status_code, 400)

        not_theirs = self._as(self.other_ambassador).post(f"/api/v1/lines/batches/{box.pk}/deliver/")
        self.assertEqual(not_theirs.status_code, 403)

        delivered = self._as(self.driver).post(f"/api/v1/lines/batches/{box.pk}/deliver/")
        self.assertEqual(delivered.status_code, 200, delivered.content)
        box.refresh_from_db()
        self.assertEqual(box.holder_id, self.ambassador.pk)
        self.assertIsNone(box.deliver_to_id)
        self.assertEqual(Line.objects.filter(allocated_to=self.ambassador).count(), 100)

        history = self._as(self.admin).get(f"/api/v1/lines/batches/{box.pk}/history/").json()
        self.assertEqual([row["purpose"] for row in history], ["SELL", "DELIVER"])
        self.assertEqual(history[1]["end_reason"], "Delivered")

    def test_reassign_moves_only_unsold_cards_and_return_to_warehouse(self):
        box = self._box()
        self._as(self.admin).post(f"/api/v1/lines/batches/{box.pk}/assign/", {"holder": self.ambassador.pk})
        self._as(self.ambassador).post(
            "/api/v1/lines/register/",
            {
                "serial_number": LABEL_START,
                "customer_name": "Otieno",
                "customer_phone": "0722000111",
                "activation_confirmed": True,
            },
            format="json",
        )
        moved = self._as(self.admin).post(f"/api/v1/lines/batches/{box.pk}/assign/", {"holder": self.other_ambassador.pk}, format="json")
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(Line.objects.filter(allocated_to=self.other_ambassador, status="ALLOCATED").count(), 99)
        self.assertEqual(Line.objects.get(serial_number=LABEL_START).allocated_to_id, self.ambassador.pk)

        holders = self._as(self.admin).get("/api/v1/lines/batches/holders/").json()
        by_id = {row["id"]: row for row in holders["holders"]}
        self.assertEqual(by_id[self.other_ambassador.pk]["remaining"], 99)
        self.assertEqual(by_id[self.ambassador.pk]["sold"], 1)

        returned = self._as(self.admin).post(f"/api/v1/lines/batches/{box.pk}/return/")
        self.assertEqual(returned.status_code, 200)
        self.assertEqual(Line.objects.filter(batch=box, status="IN_STOCK").count(), 99)
        holders = self._as(self.admin).get("/api/v1/lines/batches/holders/").json()
        self.assertEqual(holders["warehouse"], {"boxes": 1, "remaining": 99})
        self.assertEqual(
            holders["totals"], {"boxes": 1, "cards": 100, "sold": 1, "remaining": 99, "in_transit": 0}
        )

    def test_only_administrators_assign_and_people_see_only_their_boxes(self):
        box = self._box()
        denied = self._as(self.ambassador).post(f"/api/v1/lines/batches/{box.pk}/assign/", {"holder": self.ambassador.pk}, format="json")
        self.assertEqual(denied.status_code, 403)
        listing = self._as(self.other_ambassador).get("/api/v1/lines/batches/").json()
        rows = listing["results"] if isinstance(listing, dict) else listing
        self.assertEqual(rows, [])
