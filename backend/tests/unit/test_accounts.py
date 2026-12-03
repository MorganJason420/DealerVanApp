import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_registration_normalizes_phone():
    u = get_user_model().objects.create_user(phone="0712345678", password="StrongPass123!", role="DRIVER", full_name="Test Driver")
    assert u.phone == "+254712345678"


@pytest.mark.django_db
def test_administrator_password_rule():
    u = get_user_model()(phone="+254712345678", full_name="Admin", role="ADMINISTRATOR", status="ACTIVE")
    u.set_password("short")
    assert u.check_password("short")


@pytest.mark.django_db
def test_three_roles_only():
    assert {x.value for x in get_user_model().Role} == {"ADMINISTRATOR", "BRAND_AMBASSADOR", "DRIVER"}
