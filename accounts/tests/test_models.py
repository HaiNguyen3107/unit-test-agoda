"""Model tests for CustomUser — Section 1 of test-cases-accounts.md (pytest)."""

import pytest
from django.core.exceptions import ValidationError

from accounts.models import CustomUser

pytestmark = pytest.mark.django_db


# TC_CU_001, TC_CU_002, TC_CU_003
@pytest.mark.parametrize(
    "username",
    [
        pytest.param("alice123", id="TC_CU_001-normal"),
        pytest.param("user@example.com", id="TC_CU_002-email-like"),
        pytest.param("", id="TC_CU_003-empty"),
    ],
)
def test_str_returns_username(username):
    assert str(CustomUser(username=username)) == username


# TC_CU_004, TC_CU_005, TC_CU_025
def test_defaults_and_nullable_fields(make_user):
    user = make_user(username="minimal_user", gender=None)
    assert user.role == "customer"
    assert user.driver_status == "idle"
    assert user.gender is None
    assert user.birthday is None
    assert user.avatar is None
    assert user.chat_id is None


# TC_CU_006, TC_CU_007, TC_CU_008
@pytest.mark.parametrize(
    "gender",
    [
        pytest.param("male", id="TC_CU_006"),
        pytest.param("female", id="TC_CU_007"),
        pytest.param("other", id="TC_CU_008"),
    ],
)
def test_valid_gender_choices(make_user, gender):
    user = make_user(gender=gender)
    user.refresh_from_db()
    assert user.gender == gender


# TC_CU_010
def test_valid_role_hotel_staff(make_user):
    user = make_user(username="hotel_staff_user", role="hotel_staff")
    assert user.role == "hotel_staff"


# TC_CU_012
def test_valid_driver_status_busy(make_user):
    user = make_user(username="busy_driver_user", driver_status="busy")
    assert user.driver_status == "busy"


# TC_CU_009, TC_CU_011, TC_CU_013
@pytest.mark.parametrize(
    "field,value",
    [
        pytest.param("gender", "unknown", id="TC_CU_009"),
        pytest.param("role", "super_admin", id="TC_CU_011"),
        pytest.param("driver_status", "offline", id="TC_CU_013"),
    ],
)
def test_invalid_choice_raises_validation_error(field, value):
    with pytest.raises(ValidationError):
        CustomUser(username="invalid_user", **{field: value}).full_clean()


# TC_CU_014
def test_manager_self_fk(make_user):
    manager = make_user(username="manager_for_staff")
    staff = make_user(username="staff_member", manager=manager)
    staff.refresh_from_db()
    assert staff.manager == manager


# TC_CU_015
def test_manager_set_null_on_delete(make_user):
    manager = make_user(username="manager_to_delete")
    managed = make_user(username="managed_user", manager=manager)
    manager.delete()
    managed.refresh_from_db()
    assert managed.manager is None


# TC_CU_016
def test_hotel_set_null_on_delete(make_user, make_hotel):
    hotel = make_hotel(name="hotel_to_delete")
    user = make_user(username="hotel_user", hotel=hotel)
    hotel.delete()
    user.refresh_from_db()
    assert user.hotel is None


# TC_CU_017
def test_flight_operation_manager_set_null_on_delete(make_user):
    fm = make_user(username="flight_manager_to_delete")
    user = make_user(username="flight_user", flight_operation_manager=fm)
    fm.delete()
    user.refresh_from_db()
    assert user.flight_operation_manager is None


# TC_CU_018
def test_airline_set_null_on_delete(make_user, make_airline):
    airline = make_airline(name="AirlineToDelete", code="ATD")
    user = make_user(username="airline_user", airline=airline)
    airline.delete()
    user.refresh_from_db()
    assert user.airline is None


# TC_CU_019
def test_driver_area_set_null_on_delete(make_user, make_city):
    city = make_city(name="CityToDelete")
    user = make_user(username="driver_user", driver_area=city)
    city.delete()
    user.refresh_from_db()
    assert user.driver_area is None


# TC_CU_020
def test_phone_number_max_length_accepted(make_user):
    user = make_user(username="boundary_phone", phone_number="123456789012345")
    user.refresh_from_db()
    assert user.phone_number == "123456789012345"


# TC_CU_021
def test_phone_number_over_max_rejected():
    with pytest.raises(ValidationError):
        CustomUser(username="phone_long", phone_number="1234567890123456").full_clean()


# TC_CU_022
def test_avatar_max_length_accepted(make_user):
    user = make_user(username="boundary_avatar", avatar="a" * 255)
    user.refresh_from_db()
    assert user.avatar == "a" * 255


# TC_CU_023
def test_avatar_over_max_rejected():
    with pytest.raises(ValidationError):
        CustomUser(username="avatar_long", avatar="a" * 256).full_clean()


# TC_CU_024
def test_chat_id_zero_accepted(make_user):
    user = make_user(username="chat_id_zero", chat_id=0)
    user.refresh_from_db()
    assert user.chat_id == 0
