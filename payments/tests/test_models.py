import pytest

from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from payments.constants.payment_method import PaymentMethod
from payments.constants.payment_status import PaymentStatus
from payments.models import Payment


@pytest.mark.django_db
class TestPaymentModel:
    def setup_method(self, method):
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_PAY_MDL_001_payment_linked_to_correct_booking(self):
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )
        retrieved = Payment.objects.get(id=payment.id)
        assert retrieved.booking_id == self.booking.id

    def test_TC_PAY_MDL_002_default_status_is_pending(self):
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
        )
        payment.refresh_from_db()
        assert payment.status == str(PaymentStatus.PENDING)

    def test_TC_PAY_MDL_003_amount_stored_correctly(self):
        expected_amount = 1_250_000.0
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.CASH,
            amount=expected_amount,
        )
        payment.refresh_from_db()
        assert payment.amount == expected_amount

    def test_TC_PAY_MDL_004_transaction_id_default_null(self):
        payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=300_000.0,
        )
        payment.refresh_from_db()
        assert payment.transaction_id is None

    def test_TC_PAY_MDL_005_payment_accessible_via_booking_related_name(self):
        Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
        )
        assert self.booking.payments.count() == 1
