"""View / API tests for accounts app — Section 3 of test-cases-accounts.md (pytest)."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .conftest import (
    REGISTER_URL,
    PROFILE_URL,
    LOGIN_URL,
    REFRESH_URL,
    LOGOUT_URL,
    USER_LIST_URL,
    USER_CREATE_URL,
    user_detail_url,
    user_update_url,
    user_delete_url,
    authenticate,
    build_register_payload,
    build_create_user_payload,
    create_city_with_id_not_used_by_any_user,
)

User = get_user_model()
pytestmark = pytest.mark.django_db


# ===========================================================================
# 3.1 RegisterView
# ===========================================================================
class TestRegisterView:
    # TC_AVW_001, TC_AVW_005, TC_AVW_006, TC_AVW_007
    def test_register_success_public_no_password_optional_birthday(self, api_client):
        payload = build_register_payload(username="register_view_user")
        payload.pop("birthday")
        resp = api_client.post(REGISTER_URL, payload, format="json")

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "User registered successfully"
        assert "password" not in resp.data["data"]
        assert User.objects.filter(username="register_view_user").exists()
        assert User.objects.get(username="register_view_user").birthday is None

    # TC_AVW_002
    def test_register_missing_email_causes_500(self, api_client):
        payload = build_register_payload(username="missing_email_user")
        payload.pop("email")
        count_before = User.objects.count()
        api_client.raise_request_exception = False
        resp = api_client.post(REGISTER_URL, payload, format="json")
        api_client.raise_request_exception = True
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert User.objects.count() == count_before

    # TC_AVW_003
    def test_register_invalid_email(self, api_client):
        payload = build_register_payload(username="bad_email_user", email="bad-email")
        resp = api_client.post(REGISTER_URL, payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert "email" in resp.data["errors"]

    # TC_AVW_004
    def test_register_duplicate_username(self, api_client, make_user):
        make_user(username="dup_register_user")
        payload = build_register_payload(username="dup_register_user")
        resp = api_client.post(REGISTER_URL, payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert "username" in resp.data["errors"]


# ===========================================================================
# 3.2 UserAccountDetailView
# ===========================================================================
class TestUserAccountDetailView:
    # TC_AVW_008, TC_AVW_009, TC_AVW_012
    def test_profile_returns_own_user_requires_auth(self, api_client, make_user):
        assert api_client.get(PROFILE_URL).status_code == status.HTTP_401_UNAUTHORIZED

        owner = make_user(username="profile_owner")
        other = make_user(username="profile_other")
        authenticate(api_client, owner)
        resp = api_client.get(PROFILE_URL)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "User account details fetched successfully"
        assert resp.data["data"]["id"] == owner.id
        assert resp.data["data"]["id"] != other.id

    # TC_AVW_010
    def test_profile_patch_returns_raw_serializer_data(self, api_client, make_user):
        user = make_user(username="profile_patch_user")
        authenticate(api_client, user)
        resp = api_client.patch(PROFILE_URL, {"first_name": "Patched"}, format="json")

        user.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert "isSuccess" not in resp.data
        assert resp.data["first_name"] == "Patched"
        assert user.first_name == "Patched"

    # TC_AVW_011, TC_AVW_013
    def test_profile_patch_ignores_password_and_requires_auth(self, api_client, make_user):
        user = make_user(username="profile_pw_user")

        # TC_AVW_013: Anonymous PATCH blocked
        assert api_client.patch(
            PROFILE_URL, {"first_name": "Blocked"}, format="json"
        ).status_code == status.HTTP_401_UNAUTHORIZED

        # TC_AVW_011: Password field silently ignored
        authenticate(api_client, user)
        old_hash = user.password
        resp = api_client.patch(PROFILE_URL, {"password": "NewPass@123"}, format="json")
        assert resp.status_code == status.HTTP_200_OK
        assert "password" not in resp.data
        user.refresh_from_db()
        assert user.password == old_hash


# ===========================================================================
# 3.3 LoginView
# ===========================================================================
class TestLoginView:
    # TC_AVW_014
    def test_login_success(self, api_client, make_user):
        make_user(username="login_ok", password="Pass@1234")
        resp = api_client.post(LOGIN_URL, {"username": "login_ok", "password": "Pass@1234"}, format="json")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "Login successful"
        assert "access" in resp.data["data"]
        assert "refresh" in resp.data["data"]

    # TC_AVW_015, TC_AVW_016, TC_AVW_017, TC_AVW_018
    @pytest.mark.parametrize(
        "payload_kw,tc",
        [
            ({"username": "login_fail", "password": "WrongPass!"}, "TC_AVW_015"),
            ({"username": "no_such_user", "password": "Pass@1234"}, "TC_AVW_016"),
            ({"password": "Pass@1234"}, "TC_AVW_017"),
            ({"username": "login_fail"}, "TC_AVW_018"),
        ],
    )
    def test_login_failure_returns_200_with_false(self, api_client, make_user, payload_kw, tc):
        make_user(username="login_fail", password="Pass@1234")
        resp = api_client.post(LOGIN_URL, payload_kw, format="json")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is False
        assert resp.data["message"] == "Invalid credentials"
        assert resp.data["data"] == {}

    # TC_AVW_019
    def test_login_inactive_user(self, api_client, make_user):
        make_user(username="inactive_login", password="Pass@1234", is_active=False)
        resp = api_client.post(
            LOGIN_URL, {"username": "inactive_login", "password": "Pass@1234"}, format="json"
        )
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is False
        assert resp.data["message"] == "Invalid credentials"


# ===========================================================================
# 3.4 RefreshTokenView
# ===========================================================================
class TestRefreshTokenView:
    # TC_AVW_020, TC_AVW_024
    def test_refresh_success_and_is_public(self, api_client, make_user):
        user = make_user(username="refresh_user")
        token = RefreshToken.for_user(user)
        resp = api_client.post(REFRESH_URL, {"refresh": str(token)}, format="json")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "Refresh token successfully!"
        assert "access" in resp.data["data"]
        assert "refresh" in resp.data["data"]

    # TC_AVW_021
    def test_refresh_missing_token(self, api_client):
        resp = api_client.post(REFRESH_URL, {}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert resp.data["message"] == "Refresh token is required"

    # TC_AVW_022
    def test_refresh_malformed_token(self, api_client):
        resp = api_client.post(REFRESH_URL, {"refresh": "not.a.valid.token"}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert resp.data["message"].startswith("Invalid refresh token:")

    # TC_AVW_023
    def test_refresh_deleted_user(self, api_client, make_user):
        user = make_user(username="deleted_refresh_user")
        token = RefreshToken.for_user(user)
        user.delete()
        resp = api_client.post(REFRESH_URL, {"refresh": str(token)}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert resp.data["message"].startswith("An error occurred:")


# ===========================================================================
# 3.5 LogoutView
# ===========================================================================
class TestLogoutView:
    # TC_AVW_025, TC_AVW_029
    def test_logout_success_and_is_public(self, api_client, make_user):
        user = make_user(username="logout_ok")
        token = RefreshToken.for_user(user)
        resp = api_client.post(LOGOUT_URL, {"refresh": str(token)}, format="json")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "Logged out successfully"

    # TC_AVW_026
    def test_logout_missing_token(self, api_client):
        resp = api_client.post(LOGOUT_URL, {}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert resp.data["message"] == "Refresh token is required"

    # TC_AVW_027
    def test_logout_malformed_token(self, api_client):
        resp = api_client.post(LOGOUT_URL, {"refresh": "bad.token.here"}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert resp.data["message"].startswith("Invalid refresh token:")

    # TC_AVW_028
    def test_logout_reuse_blacklisted_token(self, api_client, make_user):
        user = make_user(username="logout_reuse")
        token_str = str(RefreshToken.for_user(user))
        first = api_client.post(LOGOUT_URL, {"refresh": token_str}, format="json")
        second = api_client.post(LOGOUT_URL, {"refresh": token_str}, format="json")
        assert first.status_code == status.HTTP_200_OK
        assert second.status_code == status.HTTP_400_BAD_REQUEST
        assert second.data["isSuccess"] is False


# ===========================================================================
# 3.6 UserListView
# ===========================================================================
class TestUserListView:
    @pytest.fixture(autouse=True)
    def setup_users(self, api_client, make_user):
        self.client = api_client
        self.customer = make_user(username="list_customer_user")
        self.admin = make_user(username="list_admin_user", role="admin")
        self.inactive = make_user(username="list_inactive_user", is_active=False)
        authenticate(self.client, self.customer)

    # TC_AVW_030, TC_AVW_031
    def test_list_requires_auth_and_returns_paginated_wrapper(self):
        resp = self.client.get(USER_LIST_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert "meta" in resp.data
        assert "data" in resp.data

        anon = APIClient()
        assert anon.get(USER_LIST_URL).status_code == status.HTTP_401_UNAUTHORIZED

    # TC_AVW_032
    def test_filter_by_username(self):
        resp = self.client.get(USER_LIST_URL, {"username": self.customer.username})
        names = [u["username"] for u in resp.data["data"]]
        assert names and all(n == self.customer.username for n in names)

    # TC_AVW_033
    def test_filter_by_email(self):
        resp = self.client.get(USER_LIST_URL, {"email": self.admin.email})
        emails = [u["email"] for u in resp.data["data"]]
        assert emails and all(e == self.admin.email for e in emails)

    # TC_AVW_034
    def test_filter_by_role(self):
        resp = self.client.get(USER_LIST_URL, {"role": "admin"})
        roles = [u["role"] for u in resp.data["data"]]
        assert roles and all("admin" in r for r in roles)

    # TC_AVW_035
    def test_filter_by_is_active(self):
        resp = self.client.get(USER_LIST_URL, {"is_active": "False"})
        flags = [u["is_active"] for u in resp.data["data"]]
        assert flags and all(f is False for f in flags)

    # TC_AVW_036
    def test_sort_username_asc(self, make_user):
        make_user(username="alpha_user")
        make_user(username="zeta_user")
        resp = self.client.get(USER_LIST_URL, {"sort": "username-asc"})
        names = [u["username"] for u in resp.data["data"]]
        assert names == sorted(names)

    # TC_AVW_037
    def test_out_of_range_current_page(self, make_user):
        for i in range(1, 9):
            make_user(username=f"paged_user_{i}")
        resp = self.client.get(USER_LIST_URL, {"pageSize": 5, "current": 9999})
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["meta"]["currentPage"] == 9999
        assert len(resp.data["data"]) <= 5

    # TC_AVW_038
    def test_invalid_current_non_numeric(self):
        resp = self.client.get(USER_LIST_URL, {"current": "abc"})
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["meta"]["currentPage"] == 1

    # TC_AVW_039
    def test_invalid_page_size_non_numeric(self):
        self.client.raise_request_exception = False
        resp = self.client.get(USER_LIST_URL, {"pageSize": "abc"})
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    # TC_AVW_040
    def test_page_size_zero(self):
        self.client.raise_request_exception = False
        resp = self.client.get(USER_LIST_URL, {"pageSize": 0})
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    # TC_AVW_041
    def test_filter_returns_no_matches(self):
        resp = self.client.get(USER_LIST_URL, {"username": "no_such_user_xyz"})
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["data"] == []
        assert resp.data["meta"]["totalItems"] == 0

    # TC_AVW_042
    def test_customer_can_access_full_list(self):
        resp = self.client.get(USER_LIST_URL)
        assert resp.status_code == status.HTTP_200_OK


# ===========================================================================
# 3.7 UserDetailView
# ===========================================================================
class TestUserDetailView:
    @pytest.fixture(autouse=True)
    def setup_users(self, api_client, make_user):
        self.client = api_client
        self.requester = make_user(username="detail_request_user")
        self.target = make_user(username="detail_target_user")
        authenticate(self.client, self.requester)

    # TC_AVW_043, TC_AVW_045
    def test_detail_returns_wrapped_and_requires_auth(self):
        resp = self.client.get(user_detail_url(self.target.id))
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "User details fetched successfully"
        assert resp.data["data"]["id"] == self.target.id

        anon = APIClient()
        assert anon.get(user_detail_url(self.target.id)).status_code == status.HTTP_401_UNAUTHORIZED

    # TC_AVW_044
    def test_detail_404_for_missing_pk(self):
        assert self.client.get(user_detail_url(99999)).status_code == status.HTTP_404_NOT_FOUND

    # TC_AVW_046
    def test_detail_allows_patch(self):
        resp = self.client.patch(
            user_detail_url(self.target.id), {"first_name": "Changed"}, format="json"
        )
        self.target.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert "isSuccess" not in resp.data
        assert resp.data["first_name"] == "Changed"
        assert self.target.first_name == "Changed"

    # TC_AVW_047
    def test_detail_hard_deletes(self):
        resp = self.client.delete(user_detail_url(self.target.id))
        assert resp.status_code == status.HTTP_204_NO_CONTENT
        assert not User.objects.filter(id=self.target.id).exists()

    # TC_AVW_048
    def test_detail_no_ownership_restriction(self):
        resp = self.client.get(user_detail_url(self.target.id))
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["data"]["id"] == self.target.id


# ===========================================================================
# 3.8 UserCreateView
# ===========================================================================
class TestUserCreateView:
    # TC_AVW_049, TC_AVW_050, TC_AVW_056
    def test_create_requires_auth_returns_success_no_password(self, api_client, make_user):
        # TC_AVW_050: anonymous
        payload = build_create_user_payload(username="anon_create")
        assert api_client.post(
            USER_CREATE_URL, payload, format="json"
        ).status_code == status.HTTP_401_UNAUTHORIZED

        # TC_AVW_049, TC_AVW_056: authenticated
        creator = make_user(username="creator_user")
        authenticate(api_client, creator)
        payload = build_create_user_payload(username="created_via_view")
        resp = api_client.post(USER_CREATE_URL, payload, format="json")

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "Create user successfully"
        assert "password" not in resp.data["data"]
        assert User.objects.filter(username="created_via_view").exists()

    # TC_AVW_051
    def test_create_missing_username(self, api_client, make_user):
        authenticate(api_client, make_user(username="validation_creator"))
        payload = build_create_user_payload(username="tmp")
        payload.pop("username")
        resp = api_client.post(USER_CREATE_URL, payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert resp.data["message"] == "Creating user failed"
        assert "username" in resp.data["errors"]

    # TC_AVW_052
    def test_create_duplicate_username(self, api_client, make_user):
        make_user(username="existing_create_user")
        authenticate(api_client, make_user(username="dup_creator"))
        payload = build_create_user_payload(username="existing_create_user")
        resp = api_client.post(USER_CREATE_URL, payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert "username" in resp.data["errors"]

    # TC_AVW_053
    def test_create_customer_can_create_users(self, api_client, make_user):
        customer = make_user(username="customer_creator", role="customer")
        authenticate(api_client, customer)
        resp = api_client.post(
            USER_CREATE_URL,
            build_create_user_payload(username="created_by_customer"),
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True

    # TC_AVW_054
    def test_create_driver_area_city_id_rejected(self, api_client, make_user, make_city):
        authenticate(api_client, make_user(username="da_creator"))
        city = create_city_with_id_not_used_by_any_user(make_city)
        payload = build_create_user_payload(username="city_da_user", driver_area=city.id)
        resp = api_client.post(USER_CREATE_URL, payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["isSuccess"] is False
        assert "driver_area" in resp.data["errors"]

    # TC_AVW_055
    def test_create_driver_area_user_id_causes_500(self, api_client, make_user):
        target = make_user(username="da_wrong_target")
        authenticate(api_client, make_user(username="da_500_creator"))
        api_client.raise_request_exception = False
        payload = build_create_user_payload(username="da_user_payload", driver_area=target.id)
        resp = api_client.post(USER_CREATE_URL, payload, format="json")
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR


# ===========================================================================
# 3.9 UserUpdateView
# ===========================================================================
class TestUserUpdateView:
    @pytest.fixture(autouse=True)
    def setup_users(self, api_client, make_user):
        self.client = api_client
        self.requester = make_user(username="update_request_user")
        self.target = make_user(username="update_target_user")
        authenticate(self.client, self.requester)

    # TC_AVW_057, TC_AVW_058, TC_AVW_059
    def test_update_plain_fields_password_avatar(self):
        resp = self.client.patch(
            user_update_url(self.target.id),
            {
                "first_name": "PatchedName",
                "password": "NewPass@9999",
                "avatar": "https://cdn.example.com/avatar.png",
            },
            format="json",
        )
        self.target.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "User information updated successfully"
        assert self.target.first_name == "PatchedName"
        assert self.target.check_password("NewPass@9999")
        assert self.target.avatar == "https://cdn.example.com/avatar.png"

    # TC_AVW_060
    def test_update_clear_nullable_relations(self, make_user, make_hotel, make_airline, make_city):
        manager = make_user(username="up_manager")
        hotel = make_hotel(name="up_hotel")
        fm = make_user(username="up_fm")
        airline = make_airline(name="UpAirline", code="UPD00001")
        city = make_city(name="UpCity")
        target = make_user(
            username="relation_target",
            manager=manager, hotel=hotel,
            flight_operation_manager=fm, airline=airline, driver_area=city,
        )
        resp = self.client.patch(
            user_update_url(target.id),
            {
                "manager": None, "hotel": None,
                "flight_operation_manager": None, "airline": None, "driver_area": None,
            },
            format="json",
        )
        target.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert target.manager is None
        assert target.hotel is None
        assert target.flight_operation_manager is None
        assert target.airline is None
        assert target.driver_area is None

    # TC_AVW_061
    def test_update_requires_auth(self):
        anon = APIClient()
        resp = anon.patch(
            user_update_url(self.target.id), {"first_name": "Blocked"}, format="json"
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    # TC_AVW_062
    def test_update_404_for_missing_pk(self):
        resp = self.client.patch(
            user_update_url(99999), {"first_name": "Missing"}, format="json"
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    # TC_AVW_063
    def test_update_cross_user_allowed(self):
        resp = self.client.patch(
            user_update_url(self.target.id),
            {"first_name": "CrossUpdated"},
            format="json",
        )
        self.target.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert self.target.first_name == "CrossUpdated"


# ===========================================================================
# 3.10 UserDeleteView
# ===========================================================================
class TestUserDeleteView:
    @pytest.fixture(autouse=True)
    def setup_users(self, api_client, make_user):
        self.client = api_client
        self.requester = make_user(username="delete_request_user")
        self.target = make_user(username="delete_target_user")
        authenticate(self.client, self.requester)

    # TC_AVW_064, TC_AVW_065
    def test_soft_delete_preserves_record(self):
        resp = self.client.delete(user_delete_url(self.target.id))
        self.target.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["isSuccess"] is True
        assert resp.data["message"] == "User soft deleted successfully"
        assert self.target.is_active is False
        assert User.objects.filter(id=self.target.id).exists()

    # TC_AVW_066
    def test_delete_404_for_missing_pk(self):
        assert self.client.delete(user_delete_url(99999)).status_code == status.HTTP_404_NOT_FOUND

    # TC_AVW_067
    def test_delete_requires_auth(self):
        anon = APIClient()
        assert anon.delete(
            user_delete_url(self.target.id)
        ).status_code == status.HTTP_401_UNAUTHORIZED

    # TC_AVW_068
    def test_delete_idempotent(self):
        first = self.client.delete(user_delete_url(self.target.id))
        second = self.client.delete(user_delete_url(self.target.id))
        self.target.refresh_from_db()
        assert first.status_code == status.HTTP_200_OK
        assert second.status_code == status.HTTP_200_OK
        assert self.target.is_active is False

    # TC_AVW_069
    def test_delete_cross_user_allowed(self):
        resp = self.client.delete(user_delete_url(self.target.id))
        self.target.refresh_from_db()
        assert resp.status_code == status.HTTP_200_OK
        assert self.target.is_active is False
