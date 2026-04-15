"""Shared pytest fixtures for the reviews test suite."""

import pytest
from uuid import uuid4

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from bookings.constants.service_type import ServiceType
from cities.models import City
from countries.models import Country
from hotels.models import Hotel
from activities.models import Activity
from handbooks.models import Handbook
from reviews.models import Review

User = get_user_model()

# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------
REVIEW_LIST_URL = "/api/reviews/reviews/"
REVIEW_CREATE_URL = "/api/reviews/reviews/create/"


def review_detail_url(pk):
    return f"/api/reviews/reviews/{pk}/"


def review_update_url(pk):
    return f"/api/reviews/reviews/{pk}/update/"


def review_delete_url(pk):
    return f"/api/reviews/reviews/{pk}/delete/"


# ---------------------------------------------------------------------------
# Sentiment mock helpers
# ---------------------------------------------------------------------------
MOCK_POSITIVE = {"label": "POS", "score": 0.95}
MOCK_NEGATIVE = {"label": "NEG", "score": 0.92}
MOCK_NEUTRAL = {"label": "NEU", "score": 0.80}

SENTIMENT_ANALYZER_PATH = "reviews.views._sentiment_analyzer"


def mock_sentiment_positive(text):
    return [MOCK_POSITIVE]


def mock_sentiment_negative(text):
    return [MOCK_NEGATIVE]


def mock_sentiment_neutral(text):
    return [MOCK_NEUTRAL]


# ---------------------------------------------------------------------------
# Unique-value helper
# ---------------------------------------------------------------------------
def _unique(prefix="val"):
    return f"{prefix}_{uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Factory fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_user(db):
    """Factory fixture — call with optional kwargs to create a user."""
    def _make(username=None, password="Pass@1234", **kw):
        uname = username or _unique("user")
        return User.objects.create_user(
            username=uname,
            password=password,
            email=kw.pop("email", f"{uname}@example.com"),
            **kw,
        )
    return _make


@pytest.fixture
def make_country(db):
    def _make(name=None):
        return Country.objects.create(name=name or _unique("Country"))
    return _make


@pytest.fixture
def make_city(db, make_country):
    def _make(name=None, country=None):
        return City.objects.create(
            name=name or _unique("City"),
            country=country or make_country(),
        )
    return _make


@pytest.fixture
def make_hotel(db):
    def _make(name=None, **kw):
        return Hotel.objects.create(name=name or _unique("Hotel"), **kw)
    return _make


@pytest.fixture
def make_activity(db, make_city):
    def _make(name=None, city=None, **kw):
        return Activity.objects.create(
            city=city or make_city(),
            total_time=kw.pop("total_time", 2),
            name=name or _unique("Activity"),
            **kw,
        )
    return _make


@pytest.fixture
def make_handbook(db, make_city):
    def _make(title=None, city=None, **kw):
        return Handbook.objects.create(
            city=city or make_city(),
            title=title or _unique("Handbook"),
            **kw,
        )
    return _make


@pytest.fixture
def make_review(db):
    def _make(user=None, service_type=ServiceType.HOTEL, service_ref_id=1,
              rating=5, comment="Great", **kw):
        return Review.objects.create(
            user=user,
            service_type=service_type,
            service_ref_id=service_ref_id,
            rating=rating,
            comment=comment,
            **kw,
        )
    return _make


@pytest.fixture
def auth_client(api_client, make_user):
    """Returns (client, user) with JWT authentication set."""
    user = make_user(username="auth_user")
    token = RefreshToken.for_user(user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(token.access_token)}")
    return api_client, user


def authenticate(client, user):
    """Helper to set JWT credentials on an APIClient."""
    token = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(token.access_token)}")
