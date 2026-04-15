"""Serializer tests for ReviewSerializer — Section 2 of test-cases-reviews.md (pytest).

Covers TC_RS_001 → TC_RS_027 (27 test cases).
"""

import pytest

from bookings.constants.service_type import ServiceType
from reviews.models import Review
from reviews.serializers import ReviewSerializer


# ===================================================================
# 2.1 get_service_type_name  — TC_RS_001 → TC_RS_005
# ===================================================================
@pytest.mark.parametrize(
    "tc_id, stype, expected",
    [
        ("TC_RS_001", ServiceType.HOTEL, "Hotel"),
        ("TC_RS_002", ServiceType.ACTIVITY, "Activity"),
        ("TC_RS_003", ServiceType.HANDBOOK, "Handbook"),
    ],
    ids=["TC_RS_001", "TC_RS_002", "TC_RS_003"],
)
def test_get_service_type_name_valid(tc_id, stype, expected):
    review = Review(service_type=stype)
    serializer = ReviewSerializer()
    assert serializer.get_service_type_name(review) == expected


def test_get_service_type_name_none():
    # TC_RS_004
    review = Review(service_type=None)
    serializer = ReviewSerializer()
    assert serializer.get_service_type_name(review) is None


def test_get_service_type_name_invalid():
    # TC_RS_005
    review = Review(service_type=99)
    serializer = ReviewSerializer()
    assert serializer.get_service_type_name(review) is None


# ===================================================================
# 2.2 get_hotel_detail  — TC_RS_006 → TC_RS_009
# ===================================================================
@pytest.mark.django_db
def test_get_hotel_detail_exists(make_hotel):
    # TC_RS_006
    hotel = make_hotel(name="Detail Hotel")
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=hotel.id)
    serializer = ReviewSerializer()
    serializer._context = {}
    result = serializer.get_hotel_detail(review)
    assert isinstance(result, dict)


@pytest.mark.django_db
def test_get_hotel_detail_not_found():
    # TC_RS_007
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=99999)
    serializer = ReviewSerializer()
    serializer._context = {}
    assert serializer.get_hotel_detail(review) is None


def test_get_hotel_detail_non_hotel_type():
    # TC_RS_008
    review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=1)
    serializer = ReviewSerializer()
    assert serializer.get_hotel_detail(review) is None


def test_get_hotel_detail_ref_id_none():
    # TC_RS_009
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=None)
    serializer = ReviewSerializer()
    assert serializer.get_hotel_detail(review) is None


# ===================================================================
# 2.3 get_activity_detail  — TC_RS_010 → TC_RS_013
# ===================================================================
@pytest.mark.django_db
def test_get_activity_detail_exists(make_activity):
    # TC_RS_010
    activity = make_activity(name="Detail Activity")
    review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=activity.id)
    serializer = ReviewSerializer()
    serializer._context = {}
    result = serializer.get_activity_detail(review)
    assert isinstance(result, dict)


@pytest.mark.django_db
def test_get_activity_detail_not_found():
    # TC_RS_011
    review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=99999)
    serializer = ReviewSerializer()
    serializer._context = {}
    assert serializer.get_activity_detail(review) is None


def test_get_activity_detail_non_activity_type():
    # TC_RS_012
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=1)
    serializer = ReviewSerializer()
    assert serializer.get_activity_detail(review) is None


def test_get_activity_detail_ref_id_none():
    # TC_RS_013
    review = Review(service_type=ServiceType.ACTIVITY, service_ref_id=None)
    serializer = ReviewSerializer()
    assert serializer.get_activity_detail(review) is None


# ===================================================================
# 2.4 get_handbook_detail  — TC_RS_014 → TC_RS_016, TC_RS_027
# ===================================================================
@pytest.mark.django_db
def test_get_handbook_detail_exists(make_handbook):
    # TC_RS_014
    handbook = make_handbook(title="Detail Handbook")
    review = Review(service_type=ServiceType.HANDBOOK, service_ref_id=handbook.id)
    serializer = ReviewSerializer()
    serializer._context = {}
    result = serializer.get_handbook_detail(review)
    assert isinstance(result, dict)


@pytest.mark.django_db
def test_get_handbook_detail_not_found():
    # TC_RS_015
    review = Review(service_type=ServiceType.HANDBOOK, service_ref_id=99999)
    serializer = ReviewSerializer()
    serializer._context = {}
    assert serializer.get_handbook_detail(review) is None


def test_get_handbook_detail_non_handbook_type():
    # TC_RS_016
    review = Review(service_type=ServiceType.HOTEL, service_ref_id=1)
    serializer = ReviewSerializer()
    assert serializer.get_handbook_detail(review) is None


def test_get_handbook_detail_ref_id_none():
    # TC_RS_027
    review = Review(service_type=ServiceType.HANDBOOK, service_ref_id=None)
    serializer = ReviewSerializer()
    assert serializer.get_handbook_detail(review) is None


# ===================================================================
# 2.5 to_representation  — TC_RS_017 → TC_RS_021
# ===================================================================
def _serialize(review):
    return ReviewSerializer(review, context={}).data


@pytest.mark.django_db
def test_to_representation_hotel(make_user, make_hotel, make_review):
    # TC_RS_017
    hotel = make_hotel(name="Repr Hotel")
    user = make_user(username="repr_hotel_user")
    review = make_review(user=user, service_type=ServiceType.HOTEL, service_ref_id=hotel.id)
    data = _serialize(review)
    assert "hotel_detail" in data
    assert "activity_detail" not in data
    assert "handbook_detail" not in data


@pytest.mark.django_db
def test_to_representation_activity(make_user, make_activity, make_review):
    # TC_RS_018
    activity = make_activity(name="Repr Activity")
    user = make_user(username="repr_activity_user")
    review = make_review(user=user, service_type=ServiceType.ACTIVITY, service_ref_id=activity.id)
    data = _serialize(review)
    assert "activity_detail" in data
    assert "hotel_detail" not in data
    assert "handbook_detail" not in data


@pytest.mark.django_db
def test_to_representation_handbook(make_user, make_handbook, make_review):
    # TC_RS_019
    handbook = make_handbook(title="Repr Handbook")
    user = make_user(username="repr_handbook_user")
    review = make_review(user=user, service_type=ServiceType.HANDBOOK, service_ref_id=handbook.id)
    data = _serialize(review)
    assert "handbook_detail" in data
    assert "hotel_detail" not in data
    assert "activity_detail" not in data


@pytest.mark.django_db
@pytest.mark.parametrize(
    "tc_id, stype",
    [
        ("TC_RS_020", ServiceType.CAR),
        ("TC_RS_021", ServiceType.FLIGHT),
    ],
    ids=["TC_RS_020", "TC_RS_021"],
)
def test_to_representation_other_types(make_user, make_review, tc_id, stype):
    user = make_user(username=f"repr_{tc_id}_user")
    review = make_review(user=user, service_type=stype, service_ref_id=1)
    data = _serialize(review)
    assert "hotel_detail" not in data
    assert "activity_detail" not in data
    assert "handbook_detail" not in data


# ===================================================================
# 2.6 Read-only fields & serialization  — TC_RS_022 → TC_RS_026
# ===================================================================
def test_read_only_fields_ignored_in_input():
    # TC_RS_022, TC_RS_023, TC_RS_024
    data = {
        "service_type": ServiceType.HOTEL,
        "service_ref_id": 1,
        "rating": 5,
        "comment": "Test",
        "sentiment": "positive",
        "confidence": 0.99,
        "id": 999,
    }
    serializer = ReviewSerializer(data=data)
    assert serializer.is_valid(), serializer.errors
    assert "sentiment" not in serializer.validated_data
    assert "confidence" not in serializer.validated_data
    assert "id" not in serializer.validated_data


@pytest.mark.django_db
def test_serialize_complete_review_contains_all_fields(make_user, make_hotel, make_review):
    # TC_RS_025
    user = make_user(username="complete_review_user")
    hotel = make_hotel(name="Complete Hotel")
    review = make_review(
        user=user, service_type=ServiceType.HOTEL,
        service_ref_id=hotel.id, sentiment="positive", confidence=0.9,
    )
    data = ReviewSerializer(review, context={}).data
    expected_fields = {
        "id", "user", "service_type", "service_type_name",
        "service_ref_id", "rating", "comment", "sentiment",
        "confidence", "created_at", "hotel_detail",
    }
    assert expected_fields.issubset(set(data.keys()))


def test_service_ref_id_is_optional():
    # TC_RS_026
    data = {"service_type": ServiceType.HOTEL, "rating": 5}
    serializer = ReviewSerializer(data=data)
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data.get("service_ref_id") is None
