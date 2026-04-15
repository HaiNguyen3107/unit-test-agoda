import pytest

from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from payments.constants.payment_method import PaymentMethod
from payments.constants.payment_status import PaymentStatus
from payments.models import Payment
from payments.serializers import PaymentCreateSerializer, PaymentSerializer


@pytest.mark.django_db
class TestPaymentSerializer:
    def setup_method(self, method):
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=750_000.0,
            status=PaymentStatus.PENDING,
        )

    def test_TC_PAY_SRL_001_serializer_contains_expected_fields(self):
        serializer = PaymentSerializer(self.payment)
        data = serializer.data
        for field in ["id", "amount", "method", "status", "transaction_id", "booking", "created_at"]:
            assert field in data, f"Field '{field}' missing from PaymentSerializer output"

    def test_TC_PAY_SRL_002_serializer_has_nested_booking_with_booking_code(self):
        serializer = PaymentSerializer(self.payment)
        data = serializer.data
        assert isinstance(data["booking"], dict), "booking should be a nested dict"
        assert "booking_code" in data["booking"]
        assert data["booking"]["booking_code"].startswith("AGD")


@pytest.mark.django_db
class TestPaymentCreateSerializer:
    def setup_method(self, method):
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_PAY_SRL_003_valid_data_passes_validation(self):
        data = {"booking": self.booking.id, "method": PaymentMethod.ONLINE, "amount": 500_000.0}
        serializer = PaymentCreateSerializer(data=data)
        assert serializer.is_valid(), f"Expected valid but got errors: {serializer.errors}"
        assert serializer.errors == {}

    def test_TC_PAY_SRL_004_missing_booking_fails_validation(self):
        data = {"method": PaymentMethod.ONLINE, "amount": 500_000.0}
        serializer = PaymentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "booking" in serializer.errors

    def test_TC_PAY_SRL_005_nonexistent_booking_id_fails_validation(self):
        data = {"booking": 99999, "method": PaymentMethod.ONLINE, "amount": 500_000.0}
        serializer = PaymentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "booking" in serializer.errors
