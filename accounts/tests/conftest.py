"""Shared pytest fixtures for the accounts test suite."""

import pytest
from uuid import uuid4

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from airlines.models import Airline
from cities.models import City
from countries.models import Country
from hotels.models import Hotel

User = get_user_model()

# ---------------------------------------------------------------------------
# URL constants
# ---------------------------------------------------------------------------
REGISTER_URL = "/api/accounts/register/"
PROFILE_URL = "/api/accounts/profile/"
LOGIN_URL = "/api/accounts/login/"
REFRESH_URL = "/api/accounts/refresh-token/"
LOGOUT_URL = "/api/accounts/logout/"
USER_LIST_URL = "/api/accounts/users/"
USER_CREATE_URL = "/api/accounts/users/create/"


def user_detail_url(user_id):
    return f"/api/accounts/users/{user_id}/"


def user_update_url(user_id):
    return f"/api/accounts/users/{user_id}/update/"


def user_delete_url(user_id):
    return f"/api/accounts/users/{user_id}/delete/"


# ---------------------------------------------------------------------------
# Unique value helper
# ---------------------------------------------------------------------------
def unique(prefix="val"):
    return f"{prefix}_{uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Payload builders (plain functions, not fixtures)
# ---------------------------------------------------------------------------
def build_register_payload(**overrides):
    username = overrides.pop("username", unique("reg"))
    payload = {
        "username": username,
        "email": overrides.pop("email", f"{username}@example.com"),
        "first_name": overrides.pop("first_name", "Register"),
        "last_name": overrides.pop("last_name", "User"),
        "password": overrides.pop("password", "StrongPass@123"),
        "birthday": overrides.pop("birthday", "1999-01-01"),
        "phone_number": overrides.pop("phone_number", "0900000001"),
        "gender": overrides.pop("gender", "male"),
        "role": overrides.pop("role", "customer"),
    }
    payload.update(overrides)
    return payload


def build_create_user_payload(**overrides):
    username = overrides.pop("username", unique("staff"))
    payload = {
        "username": username,
        "email": overrides.pop("email", f"{username}@example.com"),
        "first_name": overrides.pop("first_name", "Staff"),
        "last_name": overrides.pop("last_name", "Member"),
        "password": overrides.pop("password", "StaffPass@123"),
        "phone_number": overrides.pop("phone_number", "0900000002"),
        "gender": overrides.pop("gender", "female"),
        "role": overrides.pop("role", "admin"),
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# Factory fixtures
# ---------------------------------------------------------------------------
DEFAULT_PASSWORD = "Pass@1234"


@pytest.fixture()
def make_user(db):
    """Factory fixture: call ``make_user(username=..., **kw)`` to create users."""
    def _factory(username=None, password=None, **overrides):
        resolved_username = username or unique("user")
        resolved_password = password or DEFAULT_PASSWORD
        defaults = {
            "email": f"{resolved_username}@example.com",
            "first_name": "Test",
            "last_name": "User",
            "phone_number": "0900000003",
            "gender": "male",
            "role": "customer",
        }
        defaults.update(overrides)
        return User.objects.create_user(
            username=resolved_username,
            password=resolved_password,
            **defaults,
        )
    return _factory


@pytest.fixture()
def make_country(db):
    def _factory(name=None, **overrides):
        return Country.objects.create(name=name or unique("Country"), **overrides)
    return _factory


@pytest.fixture()
def make_city(make_country):
    def _factory(name=None, country=None, **overrides):
        resolved_country = country or make_country()
        return City.objects.create(
            name=name or unique("City"),
            country=resolved_country,
            **overrides,
        )
    return _factory


@pytest.fixture()
def make_hotel(db):
    def _factory(name=None, **overrides):
        return Hotel.objects.create(name=name or unique("Hotel"), **overrides)
    return _factory


@pytest.fixture()
def make_airline(db):
    def _factory(name=None, code=None, **overrides):
        return Airline.objects.create(
            name=name or unique("Airline"),
            code=code or unique("AL")[:10],
            **overrides,
        )
    return _factory


@pytest.fixture()
def api_client():
    """Unauthenticated DRF APIClient."""
    return APIClient()


def authenticate(client, user):
    """Attach a JWT access token to the given APIClient."""
    token = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(token.access_token)}")
    return token


@pytest.fixture()
def auth_client(api_client, make_user):
    """Authenticated APIClient + the user. Returns ``(client, user)``."""
    user = make_user(username="auth_default_user")
    authenticate(api_client, user)
    return api_client, user


def create_city_with_id_not_used_by_any_user(make_city_fn):
    """Create a city whose pk doesn't collide with any user pk."""
    user_ids = set(User.objects.values_list("id", flat=True))
    city = make_city_fn()
    while city.id in user_ids:
        city = make_city_fn()
    return city
