import pytest

from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from bookings.serializers import BookingSerializer, GuestInfoSerializer


@pytest.mark.django_db
class TestGuestInfoSerializer:
    def test_TC_BK_SRL_001_valid_data_passes_validation(self):
        data = {
            "full_name": "Tran Thi B",
            "email": "tranthib@test.com",
            "phone": "0912345678",
            "country": "Vietnam",
        }
        serializer = GuestInfoSerializer(data=data)
        assert serializer.is_valid(), f"Expected valid but got errors: {serializer.errors}"

    def test_TC_BK_SRL_002_missing_full_name_fails_validation(self):
        data = {"email": "test@test.com", "phone": "0912345678"}
        serializer = GuestInfoSerializer(data=data)
        assert not serializer.is_valid()
        assert "full_name" in serializer.errors

    def test_TC_BK_SRL_003_invalid_email_format_fails_validation(self):
        data = {"full_name": "Test User", "email": "not-an-email", "phone": "0912345678"}
        serializer = GuestInfoSerializer(data=data)
        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_TC_BK_SRL_004_missing_phone_fails_validation(self):
        data = {"full_name": "Test User", "email": "test@test.com"}
        serializer = GuestInfoSerializer(data=data)
        assert not serializer.is_valid()
        assert "phone" in serializer.errors

    def test_TC_BK_SRL_005_optional_fields_not_required(self):
        data = {"full_name": "Le Van C", "email": "levanc@test.com", "phone": "0933445566"}
        serializer = GuestInfoSerializer(data=data)
        assert serializer.is_valid(), f"Expected valid but got errors: {serializer.errors}"


@pytest.mark.django_db
class TestBookingSerializer:
    def setup_method(self, method):
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=450_000.0,
            discount_amount=50_000.0,
        )

    def test_TC_BK_SRL_006_serializer_contains_booking_code(self):
        serializer = BookingSerializer(self.booking)
        data = serializer.data
        assert "booking_code" in data
        assert data["booking_code"] == self.booking.booking_code

    def test_TC_BK_SRL_007_serializer_contains_service_type(self):
        serializer = BookingSerializer(self.booking)
        assert serializer.data["service_type"] == ServiceType.HOTEL

    def test_TC_BK_SRL_008_serializer_contains_price_fields(self):
        serializer = BookingSerializer(self.booking)
        data = serializer.data
        assert data["total_price"] == 500_000.0
        assert data["final_price"] == 450_000.0
        assert data["discount_amount"] == 50_000.0
