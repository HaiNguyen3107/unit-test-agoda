from datetime import timedelta
from datetime import datetime as dt_cls
from datetime import date as date_cls
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone as dj_tz
from rest_framework.test import APIClient

from bookings.constants.booking_status import BookingStatus
from bookings.constants.service_type import ServiceType
from bookings.models import Booking, GuestInfo, RefundPolicy
from bookings.views import BookingViewSet
from payments.constants.payment_method import PaymentMethod
from payments.constants.payment_status import PaymentStatus
from payments.models import Payment


# ---------------------------------------------------------------------------
# Helpers for TC_BK_VW_031+
# ---------------------------------------------------------------------------

def _new_country_city(suffix):
    from countries.models import Country
    from cities.models import City
    country = Country.objects.create(name=f"Country_{suffix}")
    city = City.objects.create(name=f"City_{suffix}", country=country)
    return country, city


def _new_hotel_room(city):
    from hotels.models import Hotel
    from rooms.models import Room
    hotel = Hotel.objects.create(name="Test Hotel", city=city)
    room = Room.objects.create(
        hotel=hotel,
        room_type="Standard",
        price_per_night=500_000.0,
        adults_capacity=2,
        children_capacity=0,
        total_rooms=5,
        available_rooms=5,
    )
    return hotel, room


def _new_flight(suffix):
    from airlines.models import Airline, Aircraft
    from airports.models import Airport
    from flights.models import Flight, SeatClassPricing, FlightLeg
    from countries.models import Country
    from cities.models import City
    country = Country.objects.create(name=f"FlightCountry_{suffix}")
    city = City.objects.create(name=f"FlightCity_{suffix}", country=country)
    airline = Airline.objects.create(name=f"Airline_{suffix}", code=f"T{suffix[:3]}")
    aircraft = Aircraft.objects.create(
        airline=airline,
        model="Boeing 737",
        registration_number=f"T{suffix[:3]}-001",
        total_seats=100,
    )
    flight = Flight.objects.create(
        airline=airline, aircraft=aircraft, base_price=1_500_000.0
    )
    dep = Airport.objects.create(
        name=f"DepAirport_{suffix}", code=f"D{suffix[:2].upper()}", city=city
    )
    arr = Airport.objects.create(
        name=f"ArrAirport_{suffix}", code=f"A{suffix[:2].upper()}", city=city
    )
    now = dj_tz.now()
    FlightLeg.objects.create(
        flight=flight,
        departure_time=now + timedelta(days=30),
        arrival_time=now + timedelta(days=30, hours=2),
        departure_airport=dep,
        arrival_airport=arr,
        flight_code=f"T{suffix[:3]}001",
        duration_minutes=120,
    )
    SeatClassPricing.objects.create(
        flight=flight,
        seat_class="economy",
        multiplier=1.0,
        capacity=80,
        available_seats=80,
    )
    return flight


def _new_activity(suffix):
    from activities.models import Activity, ActivityPackage, ActivityDate
    from countries.models import Country
    from cities.models import City
    country = Country.objects.create(name=f"ActCountry_{suffix}")
    city = City.objects.create(name=f"ActCity_{suffix}", country=country)
    activity = Activity.objects.create(
        name=f"TestActivity_{suffix}", city=city, total_time=2
    )
    package = ActivityPackage.objects.create(activity=activity, name="Basic Package")
    now = dj_tz.now()
    activity_date = ActivityDate.objects.create(
        activity_package=package,
        price_adult=100_000.0,
        price_child=50_000.0,
        max_participants=20,
        participants_available=10,
        date_launch=now + timedelta(days=30),
    )
    return activity, package, activity_date


@pytest.mark.django_db
class TestBookingListView:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking_hotel = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        GuestInfo.objects.create(
            booking=self.booking_hotel,
            full_name="Nguyen Van A",
            email="filter_test@test.com",
            phone="0901234567",
        )
        self.booking_flight = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=2_000_000.0,
            final_price=2_000_000.0,
        )

    def test_TC_BK_VW_001_list_returns_200_and_isSuccess_true(self):
        response = self.client.get("/api/bookings/")
        assert response.status_code == 200
        assert response.data["isSuccess"]

    def test_TC_BK_VW_002_list_filter_by_email(self):
        response = self.client.get("/api/bookings/?email=filter_test@test.com")
        assert response.status_code == 200
        returned_ids = [item["id"] for item in response.data["data"]]
        assert self.booking_hotel.id in returned_ids
        assert self.booking_flight.id not in returned_ids

    def test_TC_BK_VW_003_list_filter_by_service_type(self):
        response = self.client.get(f"/api/bookings/?service_type={ServiceType.FLIGHT}")
        assert response.status_code == 200
        returned_ids = [item["id"] for item in response.data["data"]]
        assert self.booking_flight.id in returned_ids
        assert self.booking_hotel.id not in returned_ids


@pytest.mark.django_db
class TestCancelBookingView:
    def setup_method(self, method):
        self.client = APIClient()
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund Policy Test",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )

    def _make_booking(self, status, service_type=ServiceType.HOTEL, final_price=600_000.0):
        return Booking.objects.create(
            service_type=service_type,
            total_price=final_price,
            final_price=final_price,
            status=status,
        )

    def test_TC_BK_VW_004_cancel_pending_booking_returns_200(self):
        booking = self._make_booking(BookingStatus.PENDING)
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 200
        assert response.data["isSuccess"]
        booking.refresh_from_db()
        assert booking.status == BookingStatus.CANCELLED

    def test_TC_BK_VW_005_cancel_confirmed_booking_returns_200(self):
        booking = self._make_booking(BookingStatus.CONFIRMED)
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 200
        assert response.data["isSuccess"]
        booking.refresh_from_db()
        assert booking.status == BookingStatus.CANCELLED

    def test_TC_BK_VW_006_cancel_already_cancelled_returns_400(self):
        booking = self._make_booking(BookingStatus.CANCELLED)
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 400
        assert not response.data["isSuccess"]

    def test_TC_BK_VW_007_cancel_completed_returns_400(self):
        booking = self._make_booking(BookingStatus.COMPLETED)
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 400
        assert not response.data["isSuccess"]

    def test_TC_BK_VW_008_cancel_response_contains_refund_amount(self):
        booking = self._make_booking(BookingStatus.PENDING, final_price=600_000.0)
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 200
        assert response.data["refund_amount"] == 600_000.0


@pytest.mark.django_db
class TestCalculateRefundAmount:
    def setup_method(self, method):
        self.viewset = BookingViewSet()

    def _make_booking(self, final_price):
        return Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=final_price,
            final_price=final_price,
        )

    def test_TC_BK_VW_009_no_policy_returns_full_price(self):
        RefundPolicy.objects.filter(service_type=ServiceType.HOTEL).delete()
        booking = self._make_booking(final_price=1_000_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 1_000_000.0

    def test_TC_BK_VW_010_full_refund_policy_returns_full_price(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=800_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 800_000.0

    def test_TC_BK_VW_011_no_refund_policy_returns_zero(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="No Refund",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=500_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 0.0

    def test_TC_BK_VW_012_partial_refund_by_percentage(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="50% Refund",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_percentage=50.0,
            is_active=True,
        )
        booking = self._make_booking(final_price=1_000_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == pytest.approx(500_000.0, abs=1e-2)

    def test_TC_BK_VW_013_partial_refund_by_fixed_amount(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Fixed Amount Refund",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_amount=200_000.0,
            is_active=True,
        )
        booking = self._make_booking(final_price=1_000_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == pytest.approx(200_000.0, abs=1e-2)

    def test_TC_BK_VW_014_partial_refund_fixed_amount_capped_at_final_price(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Capped Fixed Amount Refund",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_amount=9_999_999.0,
            is_active=True,
        )
        booking = self._make_booking(final_price=300_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == pytest.approx(300_000.0, abs=1e-2)


@pytest.mark.django_db
class TestRebookBookingView:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_015_rebook_cancelled_booking_returns_201(self):
        old_booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=1_500_000.0,
            final_price=1_500_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Le Thi C",
            email="lethic@test.com",
            phone="0922345678",
        )
        response = self.client.post(f"/api/bookings/{old_booking.id}/rebook/")
        assert response.status_code == 201
        assert response.data["isSuccess"]
        old_booking.refresh_from_db()
        assert old_booking.status == BookingStatus.REBOOKED
        new_booking = Booking.objects.get(id=response.data["new_booking_id"])
        assert new_booking.status == BookingStatus.PENDING

    def test_TC_BK_VW_016_rebook_non_cancelled_booking_returns_400(self):
        booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=1_500_000.0,
            final_price=1_500_000.0,
            status=BookingStatus.PENDING,
        )
        response = self.client.post(f"/api/bookings/{booking.id}/rebook/")
        assert response.status_code == 400
        assert not response.data["isSuccess"]


@pytest.mark.django_db
class TestBookingCreateView:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_017_create_valid_booking_returns_201(self):
        count_before = Booking.objects.count()
        response = self.client.post(
            "/api/bookings/",
            data={"service_type": ServiceType.FLIGHT, "total_price": 1_500_000.0, "final_price": 1_500_000.0},
            format="json",
        )
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert "booking_code" in response.data
        assert response.data["booking_code"].startswith("AGD")
        assert Booking.objects.count() == count_before + 1
        new_booking = Booking.objects.get(id=response.data["booking_id"])
        assert new_booking.service_type == ServiceType.FLIGHT

    def test_TC_BK_VW_018_create_booking_missing_service_type_returns_400(self):
        response = self.client.post("/api/bookings/", data={}, format="json")
        assert response.status_code == 400


@pytest.mark.django_db
class TestCancelBookingNoRefundBug:
    """TC_BK_VW_019: cancel_booking() with NO_REFUND policy exposes NameError bug → 500."""

    def setup_method(self, method):
        self.client = APIClient(raise_request_exception=False)
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="No Refund Policy",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            is_active=True,
        )

    @pytest.mark.xfail(reason="[BUG] NameError in cancel_booking() else-branch when refund_amount=0")
    def test_TC_BK_VW_019_cancel_with_no_refund_policy_exposes_nameerror_bug(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            status=BookingStatus.PENDING,
        )
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 200
        assert response.data.get("refund_amount") == 0.0


@pytest.mark.django_db
class TestCalculateRefundAmountExtraBranch:
    def setup_method(self, method):
        self.viewset = BookingViewSet()

    def _make_booking(self, final_price):
        return Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=final_price,
            final_price=final_price,
        )

    def test_TC_BK_VW_020_partial_refund_no_percentage_no_amount_defaults_to_50_percent(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Partial Refund No Params",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            refund_percentage=None,
            refund_amount=None,
            is_active=True,
        )
        booking = self._make_booking(final_price=1_000_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == pytest.approx(500_000.0, abs=1e-2)

    def test_TC_BK_VW_021_no_refund_with_hours_before_start_returns_zero_via_early_exit(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="No Refund with Hours",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            hours_before_start=1,
            is_active=True,
        )
        booking = self._make_booking(final_price=700_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 0.0


@pytest.mark.django_db
class TestRefundPolicyViewSet:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_022_list_refund_policies_returns_200(self):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        response = self.client.get("/api/bookings/refund-policies/")
        assert response.status_code == 200
        assert response.data.get("isSuccess")

    def test_TC_BK_VW_023_create_refund_policy_returns_201(self):
        count_before = RefundPolicy.objects.count()
        response = self.client.post(
            "/api/bookings/refund-policies/",
            data={
                "service_type": ServiceType.FLIGHT,
                "name": "Full Refund for Flight",
                "policy_type": RefundPolicy.PolicyType.FULL_REFUND,
            },
            format="json",
        )
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert RefundPolicy.objects.count() == count_before + 1


@pytest.mark.django_db
class TestCancelBookingNotFound:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_024_cancel_nonexistent_booking_returns_404(self):
        response = self.client.post("/api/bookings/99999/cancel/")
        assert response.status_code == 404


@pytest.mark.django_db
class TestRebookBookingNotFound:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_025_rebook_nonexistent_booking_returns_404(self):
        response = self.client.post("/api/bookings/99999/rebook/")
        assert response.status_code == 404


@pytest.mark.django_db
class TestProcessPaymentRefund:
    def setup_method(self, method):
        self.viewset = BookingViewSet()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_BK_VW_026_no_paid_payments_returns_none(self):
        result = self.viewset.process_payment_refund(self.booking, 500_000.0)
        assert result is None

    @patch("bookings.views.stripe.Refund.create")
    def test_TC_BK_VW_027_online_payment_with_transaction_id_calls_stripe_refund(self, mock_refund_create):
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PAID,
            transaction_id="pi_test_xxx",
        )
        mock_refund = MagicMock()
        mock_refund_create.return_value = mock_refund
        result = self.viewset.process_payment_refund(self.booking, 500_000.0)
        mock_refund_create.assert_called_once()
        assert result == mock_refund

    @patch("bookings.views.stripe.Refund.create")
    def test_TC_BK_VW_028_stripe_refund_exception_returns_none(self, mock_refund_create):
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PAID,
            transaction_id="pi_test_fail",
        )
        mock_refund_create.side_effect = Exception("Stripe error: card declined")
        result = self.viewset.process_payment_refund(self.booking, 500_000.0)
        assert result is None

    def test_TC_BK_VW_029_cash_payment_returns_none(self):
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.CASH,
            amount=500_000.0,
            status=PaymentStatus.PAID,
        )
        result = self.viewset.process_payment_refund(self.booking, 500_000.0)
        assert result is None


@pytest.mark.django_db
class TestCancelBookingRebookedStatus:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_030_cancel_rebooked_booking_returns_400(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            status=BookingStatus.REBOOKED,
            payment_status=PaymentStatus.PENDING,
        )
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 400
        assert not response.data.get("isSuccess", True)


# ===========================================================================
# TC_BK_VW_031 – TC_BK_VW_036  BookingViewSet.create() with HOTEL/FLIGHT/ACTIVITY
# ===========================================================================

@pytest.mark.django_db
class TestBookingCreateHotelFlightActivity:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_031_create_hotel_booking_with_room_details_returns_201(self):
        from rooms.models import RoomBookingDetail
        _, city = _new_country_city("031")
        _, room = _new_hotel_room(city)
        now = dj_tz.now()
        count_before = RoomBookingDetail.objects.count()
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.HOTEL,
                "total_price": 1_000_000.0,
                "final_price": 1_000_000.0,
                "room_details": {
                    "room": room.id,
                    "check_in": (now + timedelta(days=1)).isoformat(),
                    "check_out": (now + timedelta(days=3)).isoformat(),
                    "num_guests": 1,
                    "room_count": 1,
                },
            },
            format="json",
        )
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert response.data.get("data") is not None
        assert RoomBookingDetail.objects.count() == count_before + 1

    def test_TC_BK_VW_032_create_flight_booking_with_flight_detail_returns_201(self):
        from flights.models import FlightBookingDetail
        flight = _new_flight("032")
        count_before = FlightBookingDetail.objects.count()
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.FLIGHT,
                "total_price": 1_500_000.0,
                "final_price": 1_500_000.0,
                "flight_detail": {
                    "flight": flight.id,
                    "seat_class": "economy",
                    "num_passengers": 1,
                    "total_price": 1_500_000.0,
                },
            },
            format="json",
        )
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert response.data.get("data") is not None
        assert FlightBookingDetail.objects.count() == count_before + 1

    def test_TC_BK_VW_033_create_activity_missing_activity_date_key_returns_400(self):
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 200_000.0,
                "final_price": 200_000.0,
                "activity_date_detail": {
                    "adult_quantity_booking": 1,
                    "child_quantity_booking": 0,
                },
            },
            format="json",
        )
        assert response.status_code == 400
        assert not response.data.get("isSuccess")
        assert "No activity date selected" in response.data.get("message", "")

    def test_TC_BK_VW_034_create_activity_nonexistent_activity_date_returns_400(self):
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 200_000.0,
                "final_price": 200_000.0,
                "activity_date_detail": {
                    "activity_date": 99999,
                    "adult_quantity_booking": 1,
                    "child_quantity_booking": 0,
                },
            },
            format="json",
        )
        assert response.status_code == 400
        assert not response.data.get("isSuccess")
        assert "Activity date not found" in response.data.get("message", "")

    def test_TC_BK_VW_035_create_activity_insufficient_slots_returns_400(self):
        _, _, activity_date = _new_activity("035")
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 1_000_000.0,
                "final_price": 1_000_000.0,
                "activity_date_detail": {
                    "activity_date": activity_date.id,
                    "adult_quantity_booking": 8,
                    "child_quantity_booking": 5,
                },
            },
            format="json",
        )
        assert response.status_code == 400
        assert not response.data.get("isSuccess")
        assert "Unavailable slot" in response.data.get("message", "")

    def test_TC_BK_VW_036_create_activity_valid_returns_201(self):
        from activities.models import ActivityDateBookingDetail
        _, _, activity_date = _new_activity("036")
        now = dj_tz.now()
        count_before = ActivityDateBookingDetail.objects.count()
        response = self.client.post(
            "/api/bookings/",
            data={
                "service_type": ServiceType.ACTIVITY,
                "total_price": 250_000.0,
                "final_price": 250_000.0,
                "activity_date_detail": {
                    "activity_date": activity_date.id,
                    "adult_quantity_booking": 2,
                    "child_quantity_booking": 1,
                    "date_launch": (now + timedelta(days=30)).isoformat(),
                    "price_adult": 100_000.0,
                    "price_child": 50_000.0,
                },
            },
            format="json",
        )
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert ActivityDateBookingDetail.objects.count() == count_before + 1


# ===========================================================================
# TC_BK_VW_037 – TC_BK_VW_039  BookingViewSet.ensure_datetime()
# ===========================================================================

@pytest.mark.django_db
class TestEnsureDatetime:
    def setup_method(self, method):
        self.viewset = BookingViewSet()

    def test_TC_BK_VW_037_ensure_datetime_input_datetime_returns_same(self):
        dt = dt_cls(2025, 6, 15, 10, 0, 0)
        result = self.viewset.ensure_datetime(dt)
        assert result == dt
        assert isinstance(result, dt_cls)

    def test_TC_BK_VW_038_ensure_datetime_input_date_converts_to_datetime(self):
        d = date_cls(2025, 6, 15)
        result = self.viewset.ensure_datetime(d)
        assert isinstance(result, dt_cls)
        assert result == dt_cls(2025, 6, 15, 0, 0, 0)

    def test_TC_BK_VW_039_ensure_datetime_input_none_returns_none(self):
        result = self.viewset.ensure_datetime(None)
        assert result is None


# ===========================================================================
# TC_BK_VW_040  BookingViewSet.get_start_time_for_booking()
# ===========================================================================

@pytest.mark.django_db
class TestGetStartTimeForBooking:
    def setup_method(self, method):
        self.viewset = BookingViewSet()

    def test_TC_BK_VW_040_returns_datetime_instance_from_created_at(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        result = self.viewset.get_start_time_for_booking(booking)
        assert isinstance(result, dt_cls)


# ===========================================================================
# TC_BK_VW_041 – TC_BK_VW_043  calculate_refund_amount() missing branches
# ===========================================================================

@pytest.mark.django_db
class TestCalculateRefundAmountMissingBranches:
    def setup_method(self, method):
        self.viewset = BookingViewSet()

    def _make_booking(self, final_price=500_000.0):
        return Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=final_price,
            final_price=final_price,
        )

    @patch.object(BookingViewSet, "get_start_time_for_booking", return_value=None)
    def test_TC_BK_VW_041_start_time_none_fallback_to_full_refund(self, mock_start):
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund For None Test",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=900_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 900_000.0

    @patch.object(BookingViewSet, "get_start_time_for_booking")
    def test_TC_BK_VW_042_timezone_aware_start_time_does_not_crash(self, mock_start):
        mock_start.return_value = dj_tz.now() + timedelta(hours=24)
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund TZ Test",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        booking = self._make_booking(final_price=500_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 500_000.0

    def test_TC_BK_VW_043_unknown_policy_type_hits_else_branch_returns_final_price(self):
        policy = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Unknown Type Policy",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        RefundPolicy.objects.filter(id=policy.id).update(policy_type=99)
        booking = self._make_booking(final_price=400_000.0)
        result = self.viewset.calculate_refund_amount(booking)
        assert result == 400_000.0


# ===========================================================================
# TC_BK_VW_044 – TC_BK_VW_046  cancel_booking() extra branches
# ===========================================================================

@pytest.mark.django_db
class TestCancelBookingExtraBranches:
    def setup_method(self, method):
        self.client = APIClient()
        RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Full Refund Hotel Cancel",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )

    def test_TC_BK_VW_044_cancel_rebooked_with_unpaid_status_bypasses_guard_returns_200(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=600_000.0,
            final_price=600_000.0,
            status=BookingStatus.REBOOKED,
            payment_status=PaymentStatus.UNPAID,
        )
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        booking.refresh_from_db()
        assert booking.status == BookingStatus.CANCELLED

    @patch.object(BookingViewSet, "process_payment_refund", return_value=None)
    def test_TC_BK_VW_045_cancel_with_payment_status_paid_calls_process_payment_refund(self, mock_process):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=700_000.0,
            final_price=700_000.0,
            status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.PAID,
        )
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        assert response.status_code == 200
        mock_process.assert_called_once()

    def test_TC_BK_VW_046_cancel_activity_booking_restores_participants_available(self):
        from activities.models import ActivityDateBookingDetail
        _, _, activity_date = _new_activity("046")
        booking = Booking.objects.create(
            service_type=ServiceType.ACTIVITY,
            total_price=300_000.0,
            final_price=300_000.0,
            status=BookingStatus.PENDING,
        )
        ActivityDateBookingDetail.objects.create(
            booking=booking,
            activity_date=activity_date,
            adult_quantity_booking=2,
            child_quantity_booking=1,
            price_adult=100_000.0,
            price_child=50_000.0,
            date_launch=activity_date.date_launch,
        )
        activity_date.refresh_from_db()
        participants_after_booking = activity_date.participants_available

        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")

        assert response.status_code == 200
        activity_date.refresh_from_db()
        assert activity_date.participants_available == participants_after_booking + 3


# ===========================================================================
# TC_BK_VW_047 – TC_BK_VW_049  rebook_booking() with HOTEL, FLIGHT, ACTIVITY
# ===========================================================================

@pytest.mark.django_db
class TestRebookBookingExtraServiceTypes:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_BK_VW_047_rebook_hotel_booking_clones_room_booking_detail(self):
        from rooms.models import RoomBookingDetail
        _, city = _new_country_city("047H")
        _, room = _new_hotel_room(city)
        now = dj_tz.now()
        old_booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=1_000_000.0,
            final_price=1_000_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Guest Hotel 47",
            email="gh47@test.com",
            phone="0901",
        )
        RoomBookingDetail.objects.create(
            booking=old_booking,
            room=room,
            check_in=now + timedelta(days=10),
            check_out=now + timedelta(days=12),
            num_guests=1,
            room_count=1,
        )
        count_before = RoomBookingDetail.objects.count()
        response = self.client.post(
            f"/api/bookings/{old_booking.id}/rebook/",
            data={"num_rooms": 1},
            format="json",
        )
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert RoomBookingDetail.objects.count() == count_before + 1

    def test_TC_BK_VW_048_rebook_flight_booking_clones_flight_booking_detail(self):
        from flights.models import FlightBookingDetail
        flight = _new_flight("048")
        old_booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=1_500_000.0,
            final_price=1_500_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Guest Flight 48",
            email="gf48@test.com",
            phone="0902",
        )
        FlightBookingDetail.objects.create(
            booking=old_booking,
            flight=flight,
            seat_class="economy",
            num_passengers=1,
            total_price=1_500_000.0,
        )
        count_before = FlightBookingDetail.objects.count()
        response = self.client.post(f"/api/bookings/{old_booking.id}/rebook/")
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert FlightBookingDetail.objects.count() == count_before + 1

    def test_TC_BK_VW_049_rebook_activity_booking_clones_activity_date_booking_detail(self):
        from activities.models import ActivityDateBookingDetail
        _, _, activity_date = _new_activity("049")
        old_booking = Booking.objects.create(
            service_type=ServiceType.ACTIVITY,
            total_price=200_000.0,
            final_price=200_000.0,
            status=BookingStatus.CANCELLED,
        )
        GuestInfo.objects.create(
            booking=old_booking,
            full_name="Guest Activity 49",
            email="ga49@test.com",
            phone="0903",
        )
        ActivityDateBookingDetail.objects.create(
            booking=old_booking,
            activity_date=activity_date,
            adult_quantity_booking=2,
            child_quantity_booking=1,
            price_adult=100_000.0,
            price_child=50_000.0,
            date_launch=activity_date.date_launch,
        )
        count_before = ActivityDateBookingDetail.objects.count()
        response = self.client.post(f"/api/bookings/{old_booking.id}/rebook/")
        assert response.status_code == 201
        assert response.data.get("isSuccess")
        assert ActivityDateBookingDetail.objects.count() == count_before + 1


# ===========================================================================
# TC_BK_VW_050 – TC_BK_VW_053  RefundPolicyViewSet extra (filter, update, destroy)
# ===========================================================================

@pytest.mark.django_db
class TestRefundPolicyViewSetExtra:
    def setup_method(self, method):
        self.client = APIClient()
        self.flight_policy = RefundPolicy.objects.create(
            service_type=ServiceType.FLIGHT,
            name="Flight Full Refund Active",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        self.hotel_policy = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Hotel Inactive Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=False,
        )

    def test_TC_BK_VW_050_filter_by_service_type_returns_only_matching_policies(self):
        response = self.client.get(
            f"/api/bookings/refund-policies/?service_type={ServiceType.FLIGHT}"
        )
        assert response.status_code == 200
        returned_ids = [item["id"] for item in response.data["data"]]
        assert self.flight_policy.id in returned_ids
        assert self.hotel_policy.id not in returned_ids

    def test_TC_BK_VW_051_filter_by_is_active_false_returns_only_inactive_policies(self):
        response = self.client.get("/api/bookings/refund-policies/?is_active=false")
        assert response.status_code == 200
        returned_ids = [item["id"] for item in response.data["data"]]
        assert self.hotel_policy.id in returned_ids
        assert self.flight_policy.id not in returned_ids

    def test_TC_BK_VW_052_update_refund_policy_returns_200_and_persists_to_db(self):
        response = self.client.put(
            f"/api/bookings/refund-policies/{self.flight_policy.id}/",
            data={
                "service_type": ServiceType.FLIGHT,
                "name": "Updated Flight Policy",
                "policy_type": RefundPolicy.PolicyType.FULL_REFUND,
            },
            format="json",
        )
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        self.flight_policy.refresh_from_db()
        assert self.flight_policy.name == "Updated Flight Policy"

    def test_TC_BK_VW_053_destroy_refund_policy_returns_200_and_reduces_count(self):
        count_before = RefundPolicy.objects.count()
        response = self.client.delete(
            f"/api/bookings/refund-policies/{self.flight_policy.id}/"
        )
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        assert RefundPolicy.objects.count() == count_before - 1


# ===========================================================================
# TC_BK_VW_031/032 (duplicate IDs from original) – RefundPolicyViewSet filter
# ===========================================================================

@pytest.mark.django_db
class TestRefundPolicyFilter:
    def setup_method(self, method):
        self.client = APIClient()
        self.policy_hotel = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Hotel Full Refund",
            policy_type=RefundPolicy.PolicyType.FULL_REFUND,
            is_active=True,
        )
        self.policy_flight = RefundPolicy.objects.create(
            service_type=ServiceType.FLIGHT,
            name="Flight No Refund",
            policy_type=RefundPolicy.PolicyType.NO_REFUND,
            is_active=True,
        )
        self.policy_inactive = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Hotel Inactive Policy",
            policy_type=RefundPolicy.PolicyType.PARTIAL_REFUND,
            is_active=False,
        )

    def test_TC_BK_VW_031b_filter_by_service_type_returns_only_matching(self):
        response = self.client.get(
            f"/api/bookings/refund-policies/?service_type={ServiceType.HOTEL}"
        )
        assert response.status_code == 200
        returned_ids = [item["id"] for item in response.data.get("data", [])]
        assert self.policy_hotel.id in returned_ids
        assert self.policy_flight.id not in returned_ids

    def test_TC_BK_VW_032b_filter_by_is_active_false_returns_only_inactive(self):
        response = self.client.get("/api/bookings/refund-policies/?is_active=false")
        assert response.status_code == 200
        returned_ids = [item["id"] for item in response.data.get("data", [])]
        assert self.policy_inactive.id in returned_ids
        assert self.policy_hotel.id not in returned_ids
        assert self.policy_flight.id not in returned_ids
