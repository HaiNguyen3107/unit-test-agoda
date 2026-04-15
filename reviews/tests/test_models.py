"""Model tests for Review — Section 1 of test-cases-reviews.md (pytest).

Covers TC_RV_001 → TC_RV_034 (34 test cases).
"""

import pytest
from django.db import IntegrityError
from django.core.exceptions import ValidationError

from accounts.models import CustomUser
from bookings.constants.service_type import ServiceType
from reviews.models import Review


# ===================================================================
# 1.1 Review.__str__  — TC_RV_001 → TC_RV_008
# ===================================================================
@pytest.mark.parametrize(
    "tc_id, username, stype, ref_id, expected",
    [
        ("TC_RV_001", "john", ServiceType.HOTEL, 5, "Review(john) - Hotel #5"),
        ("TC_RV_002", "anna", ServiceType.ACTIVITY, 10, "Review(anna) - Activity #10"),
        ("TC_RV_003", "bob", ServiceType.HANDBOOK, 3, "Review(bob) - Handbook #3"),
        ("TC_RV_004", "lisa", ServiceType.CAR, 7, "Review(lisa) - Car #7"),
        ("TC_RV_005", "mike", ServiceType.FLIGHT, 1, "Review(mike) - Flight #1"),
    ],
    ids=["TC_RV_001", "TC_RV_002", "TC_RV_003", "TC_RV_004", "TC_RV_005"],
)
def test_str_returns_correct_format(tc_id, username, stype, ref_id, expected):
    user = CustomUser(username=username)
    review = Review(user=user, service_type=stype, service_ref_id=ref_id)
    assert str(review) == expected


def test_str_with_user_none():
    # TC_RV_006
    review = Review(user=None, service_type=ServiceType.HOTEL, service_ref_id=1)
    assert str(review) == "Review(None) - Hotel #1"


def test_str_raises_value_error_when_service_type_is_none():
    # TC_RV_007
    review = Review(user=CustomUser(username="test"), service_type=None, service_ref_id=1)
    with pytest.raises(ValueError):
        str(review)


def test_str_raises_value_error_when_service_type_is_invalid():
    # TC_RV_008
    review = Review(user=CustomUser(username="test"), service_type=99, service_ref_id=1)
    with pytest.raises(ValueError):
        str(review)


# ===================================================================
# 1.2 Review.service_type_name  — TC_RV_009 → TC_RV_016
# ===================================================================
@pytest.mark.parametrize(
    "tc_id, stype, expected",
    [
        ("TC_RV_009", ServiceType.HOTEL, "Hotel"),
        ("TC_RV_010", ServiceType.CAR, "Car"),
        ("TC_RV_011", ServiceType.FLIGHT, "Flight"),
        ("TC_RV_012", ServiceType.ACTIVITY, "Activity"),
        ("TC_RV_013", ServiceType.HANDBOOK, "Handbook"),
    ],
    ids=["TC_RV_009", "TC_RV_010", "TC_RV_011", "TC_RV_012", "TC_RV_013"],
)
def test_service_type_name_valid(tc_id, stype, expected):
    review = Review(service_type=stype)
    assert review.service_type_name == expected


@pytest.mark.parametrize(
    "tc_id, stype",
    [
        ("TC_RV_014", None),
        ("TC_RV_015", 0),
        ("TC_RV_016", 6),
    ],
    ids=["TC_RV_014", "TC_RV_015", "TC_RV_016"],
)
def test_service_type_name_invalid(tc_id, stype):
    review = Review(service_type=stype)
    with pytest.raises(ValueError):
        _ = review.service_type_name


# ===================================================================
# 1.3 Review.get_service_instance  — TC_RV_017 → TC_RV_025
# ===================================================================
@pytest.mark.django_db
def test_get_service_instance_hotel_exists(make_hotel):
    # TC_RV_017
    hotel = make_hotel(name="Instance Hotel")
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=hotel.id)
    assert review.get_service_instance() == hotel


@pytest.mark.django_db
def test_get_service_instance_hotel_not_found():
    # TC_RV_018
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=99999)
    assert review.get_service_instance() is None


@pytest.mark.django_db
def test_get_service_instance_activity_exists(make_activity):
    # TC_RV_019
    activity = make_activity(name="Instance Activity")
    review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=activity.id)
    assert review.get_service_instance() == activity


@pytest.mark.django_db
def test_get_service_instance_activity_not_found():
    # TC_RV_020
    review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=99999)
    assert review.get_service_instance() is None


@pytest.mark.parametrize(
    "tc_id, stype",
    [
        ("TC_RV_021", ServiceType.CAR),
        ("TC_RV_022", ServiceType.FLIGHT),
        ("TC_RV_023", ServiceType.HANDBOOK),
    ],
    ids=["TC_RV_021", "TC_RV_022", "TC_RV_023"],
)
def test_get_service_instance_unhandled_types(tc_id, stype):
    review = Review(service_type=stype, service_ref_id=1)
    assert review.get_service_instance() is None


def test_get_service_instance_service_type_none():
    # TC_RV_024
    review = Review(service_type=None, service_ref_id=1)
    assert review.get_service_instance() is None


@pytest.mark.django_db
def test_get_service_instance_service_ref_id_none():
    # TC_RV_025
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=None)
    assert review.get_service_instance() is None


# ===================================================================
# 1.4 Model field constraints  — TC_RV_026 → TC_RV_034
# ===================================================================
@pytest.mark.django_db
def test_create_review_all_valid_fields(make_user, make_review):
    # TC_RV_026
    user = make_user(username="review_fields_user")
    review = make_review(
        user=user,
        service_type=ServiceType.HOTEL,
        service_ref_id=1,
        rating=5,
        comment="Great",
        sentiment="positive",
        confidence=0.95,
    )
    review.refresh_from_db()
    assert review.user == user
    assert review.service_type == ServiceType.HOTEL
    assert review.rating == 5
    assert review.comment == "Great"
    assert review.sentiment == "positive"
    assert review.confidence == pytest.approx(0.95)
    assert review.created_at is not None


@pytest.mark.django_db
def test_create_review_all_nullable_fields_none():
    # TC_RV_027
    review = Review.objects.create(
        user=None, service_type=None, service_ref_id=None,
        rating=None, comment=None, sentiment=None,
    )
    review.refresh_from_db()
    assert review.user is None
    assert review.service_type is None
    assert review.service_ref_id is None
    assert review.rating is None
    assert review.comment is None
    assert review.sentiment is None
    assert review.confidence == pytest.approx(0.0)


@pytest.mark.django_db
def test_rating_zero_accepted(make_user, make_review):
    # TC_RV_028
    user = make_user(username="rating_zero_user")
    review = make_review(user=user, rating=0)
    review.refresh_from_db()
    assert review.rating == 0


@pytest.mark.django_db
def test_rating_max_value_32767(make_user, make_review):
    # TC_RV_029
    user = make_user(username="rating_max_user")
    review = make_review(user=user, rating=32767)
    review.refresh_from_db()
    assert review.rating == 32767


@pytest.mark.django_db
def test_rating_negative_rejected(make_user):
    # TC_RV_030
    user = make_user(username="rating_neg_user")
    with pytest.raises((IntegrityError, ValidationError)):
        review = Review(
            user=user, service_type=ServiceType.HOTEL,
            service_ref_id=1, rating=-1,
        )
        review.full_clean()
        review.save()


@pytest.mark.django_db
def test_confidence_defaults_to_zero():
    # TC_RV_031
    review = Review.objects.create(service_type=ServiceType.HOTEL, service_ref_id=1)
    review.refresh_from_db()
    assert review.confidence == pytest.approx(0.0)


@pytest.mark.django_db
def test_cascade_delete_user_deletes_reviews(make_user, make_review):
    # TC_RV_032
    user = make_user(username="cascade_user")
    review = make_review(user=user)
    review_id = review.id
    user.delete()
    assert not Review.objects.filter(id=review_id).exists()


@pytest.mark.django_db
def test_sentiment_max_length_255(make_user, make_review):
    # TC_RV_033
    user = make_user(username="sentiment_max_user")
    review = make_review(user=user, sentiment="a" * 255)
    review.refresh_from_db()
    assert review.sentiment == "a" * 255


@pytest.mark.django_db
def test_sentiment_exceeding_max_length_rejected(make_user):
    # TC_RV_034
    user = make_user(username="sentiment_over_user")
    review = Review(
        user=user, service_type=ServiceType.HOTEL,
        service_ref_id=1, sentiment="a" * 256,
    )
    with pytest.raises(ValidationError):
        review.full_clean()
