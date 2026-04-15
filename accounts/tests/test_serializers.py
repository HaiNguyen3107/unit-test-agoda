"""Serializer tests for accounts app — Section 2 of test-cases-accounts.md (pytest)."""

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import CustomUser
from accounts.serializers import (
    AvatarImageSerializer,
    CreateUserSerializer,
    RegisterSerializer,
    UserAndPasswordSerializer,
    UserSerializer,
    UserSimpleSerializer,
    UserStaffSimpleSerializer,
)

from .conftest import (
    build_register_payload,
    build_create_user_payload,
    create_city_with_id_not_used_by_any_user,
)

User = get_user_model()
pytestmark = pytest.mark.django_db


# ===== 2.1 RegisterSerializer =====

# TC_AS_001, TC_AS_007
def test_register_creates_user_and_hashes_password():
    payload = build_register_payload(username="register_serializer_user")
    serializer = RegisterSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    user = serializer.save()

    assert User.objects.filter(username="register_serializer_user").exists()
    assert user.check_password(payload["password"])
    assert user.password != payload["password"]


# TC_AS_002
def test_register_birthday_optional(make_user):
    payload = build_register_payload(username="without_birthday")
    payload.pop("birthday")
    serializer = RegisterSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    user = serializer.save()
    assert user.birthday is None


# TC_AS_003
def test_register_missing_phone_passes_validation_but_save_crashes():
    payload = build_register_payload(username="without_phone")
    payload.pop("phone_number")
    serializer = RegisterSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    with pytest.raises(KeyError):
        serializer.save()


# TC_AS_004
def test_register_invalid_email():
    payload = build_register_payload(username="bad_email", email="not-an-email")
    serializer = RegisterSerializer(data=payload)
    assert not serializer.is_valid()
    assert "email" in serializer.errors


# TC_AS_005
def test_register_duplicate_username(make_user):
    make_user(username="duplicate_username")
    payload = build_register_payload(username="duplicate_username")
    serializer = RegisterSerializer(data=payload)
    assert not serializer.is_valid()
    assert "username" in serializer.errors


# TC_AS_006
def test_register_password_hidden_in_output(make_user):
    user = make_user(username="serialized_register_user")
    data = RegisterSerializer(instance=user).data
    assert "password" not in data


# ===== 2.2 CreateUserSerializer =====

# TC_AS_008, TC_AS_014
def test_create_user_serializer_hashes_password_and_hides_in_output():
    payload = build_create_user_payload(username="created_by_serializer")
    serializer = CreateUserSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    user = serializer.save()

    assert user.check_password(payload["password"])
    assert user.password != payload["password"]
    assert "password" not in CreateUserSerializer(instance=user).data


# TC_AS_009, TC_AS_010
def test_create_user_serializer_accepts_manager_and_flight_manager_pks(make_user):
    manager = make_user(username="hotel_manager")
    fm = make_user(username="flight_manager")
    payload = build_create_user_payload(
        username="managed_staff",
        manager=manager.id,
        flight_operation_manager=fm.id,
    )
    serializer = CreateUserSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    user = serializer.save()
    assert user.manager == manager
    assert user.flight_operation_manager == fm


# TC_AS_011
def test_create_user_serializer_optional_avatar_birthday():
    payload = build_create_user_payload(username="optional_fields_user")
    payload.pop("avatar", None)
    payload.pop("birthday", None)
    serializer = CreateUserSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors


# TC_AS_012
def test_create_user_serializer_rejects_city_id_for_driver_area(make_user, make_city):
    make_user(username="authored_user")
    city = create_city_with_id_not_used_by_any_user(make_city)
    payload = build_create_user_payload(username="city_driver_area", driver_area=city.id)
    serializer = CreateUserSerializer(data=payload)
    assert not serializer.is_valid()
    assert "driver_area" in serializer.errors


# TC_AS_013
def test_create_user_serializer_user_id_for_driver_area_save_raises(make_user):
    target = make_user(username="wrong_driver_area_target")
    payload = build_create_user_payload(
        username="wrong_driver_area_src",
        driver_area=target.id,
    )
    serializer = CreateUserSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    with pytest.raises(ValueError):
        serializer.save()


# ===== 2.3 UserStaffSimpleSerializer / UserSimpleSerializer =====

# TC_AS_015
def test_user_staff_simple_serializer_fields(make_user):
    user = make_user(username="simple_staff_user")
    data = UserStaffSimpleSerializer(instance=user).data
    assert set(data.keys()) == {
        "id", "username", "first_name", "last_name", "email",
        "avatar", "role", "gender", "phone_number", "birthday",
    }


# TC_AS_016
def test_user_simple_serializer_excludes_nested(make_user):
    user = make_user(username="simple_user")
    data = UserSimpleSerializer(instance=user).data
    assert set(data.keys()) == {
        "id", "username", "first_name", "last_name", "email",
        "avatar", "role", "gender", "phone_number", "birthday",
    }
    for field in ("hotel", "manager", "airline", "driver_area"):
        assert field not in data


# ===== 2.4 UserSerializer =====

# TC_AS_017, TC_AS_019, TC_AS_021
def test_user_serializer_nested_relations_present(make_user, make_hotel, make_airline, make_city):
    hotel = make_hotel(name="Serialized Hotel")
    airline = make_airline(name="Serialized Airline", code="SERIAL001")
    city = make_city(name="Serialized City")
    user = make_user(
        username="nested_user",
        hotel=hotel, airline=airline, driver_area=city,
    )
    data = UserSerializer(instance=user).data
    assert isinstance(data["hotel"], dict)
    assert isinstance(data["airline"], dict)
    assert isinstance(data["driver_area"], dict)


# TC_AS_018, TC_AS_020, TC_AS_022
def test_user_serializer_nested_relations_none(make_user):
    user = make_user(username="no_nested_user")
    data = UserSerializer(instance=user).data
    assert data["hotel"] is None
    assert data["airline"] is None
    assert data["driver_area"] is None


# TC_AS_023, TC_AS_024
def test_user_serializer_manager_and_hotel_staffs(make_user):
    manager = make_user(username="hotel_manager_root")
    main = make_user(username="main_nested_user", manager=manager)
    make_user(username="hotel_staff_one", manager=manager)
    make_user(username="hotel_staff_two", manager=manager)

    main_data = UserSerializer(instance=main).data
    manager_data = UserSerializer(instance=manager).data

    assert main_data["manager"]["id"] == manager.id
    # manager has 3 hotel_staffs: main + staff_one + staff_two
    assert len(manager_data["hotel_staffs"]) == 3


# TC_AS_025, TC_AS_026
def test_user_serializer_flight_manager_and_flight_staffs(make_user):
    fm = make_user(username="flight_manager_root")
    main = make_user(username="main_flight_user", flight_operation_manager=fm)
    make_user(username="flight_staff_one", flight_operation_manager=fm)
    make_user(username="flight_staff_two", flight_operation_manager=fm)

    main_data = UserSerializer(instance=main).data
    fm_data = UserSerializer(instance=fm).data

    assert main_data["flight_operation_manager"]["id"] == fm.id
    assert len(fm_data["flight_staffs"]) == 3


# TC_AS_027
def test_user_serializer_metadata_fields(make_user):
    user = make_user(username="metadata_user", driver_status="busy", chat_id=7, is_active=True)
    data = UserSerializer(instance=user).data
    assert data["driver_status"] == "busy"
    assert data["chat_id"] == 7
    assert data["is_active"] is True
    assert "date_joined" in data


# ===== 2.5 UserAndPasswordSerializer =====

# TC_AS_028
def test_user_and_password_update_plain_field(make_user):
    user = make_user(username="updatable_user")
    serializer = UserAndPasswordSerializer(
        instance=user, data={"first_name": "Updated"}, partial=True,
    )
    assert serializer.is_valid(), serializer.errors
    updated = serializer.save()
    assert updated.first_name == "Updated"


# TC_AS_029
def test_user_and_password_update_hashes_password(make_user):
    user = make_user(username="password_update_user")
    serializer = UserAndPasswordSerializer(
        instance=user, data={"password": "NewPass@999"}, partial=True,
    )
    assert serializer.is_valid(), serializer.errors
    updated = serializer.save()
    assert updated.check_password("NewPass@999")
    assert updated.password != "NewPass@999"


# TC_AS_030
def test_user_and_password_clear_nullable_relations(
    make_user, make_hotel, make_airline, make_city,
):
    manager = make_user(username="clearable_manager")
    hotel = make_hotel(name="clearable_hotel")
    fm = make_user(username="clearable_fm")
    airline = make_airline(name="Clearable Airline", code="CLEAR001")
    city = make_city(name="Clearable City")
    user = make_user(
        username="clearable_user",
        manager=manager, hotel=hotel,
        flight_operation_manager=fm, airline=airline, driver_area=city,
    )
    serializer = UserAndPasswordSerializer(
        instance=user,
        data={
            "manager": None, "hotel": None,
            "flight_operation_manager": None, "airline": None, "driver_area": None,
        },
        partial=True,
    )
    assert serializer.is_valid(), serializer.errors
    cleared = serializer.save()
    cleared.refresh_from_db()
    assert cleared.manager is None
    assert cleared.hotel is None
    assert cleared.flight_operation_manager is None
    assert cleared.airline is None
    assert cleared.driver_area is None


# TC_AS_031
def test_user_and_password_hides_password_in_output(make_user):
    user = make_user(username="output_user")
    assert "password" not in UserAndPasswordSerializer(instance=user).data


# ===== 2.6 AvatarImageSerializer =====

# TC_AS_032
def test_avatar_image_serializer_exposes_only_avatar():
    uploaded = SimpleUploadedFile("avatar.png", b"binary-content", content_type="image/png")
    user = CustomUser(username="avatar_user")
    user.avatar = uploaded
    data = AvatarImageSerializer(instance=user).data
    assert set(data.keys()) == {"avatar"}
