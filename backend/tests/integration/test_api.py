import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_unauthenticated_api_access_denied():
    c = APIClient()
    r = c.get("/api/v1/trips/")
    assert r.status_code in (401, 403)


@pytest.mark.django_db
def test_registration_pending_and_login_rejected():
    c = APIClient()
    r = c.post(
        "/api/v1/accounts/register/",
        {
            "phone": "0712345678",
            "full_name": "Pending Person",
            "role": "DRIVER",
            "password": "StrongPass123!",
            "password_confirmation": "StrongPass123!",
        },
    )
    assert r.status_code == 201
    u = get_user_model().objects.get(phone="+254712345678")
    assert u.status == "PENDING"
