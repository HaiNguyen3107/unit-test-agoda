import pytest

from bookings.constants.booking_status import BookingStatus
from bookings.constants.service_type import ServiceType
from bookings.models import Booking, GuestInfo, RefundPolicy


@pytest.mark.django_db
class TestBookingSave:
    def test_TC_BK_MDL_001_booking_code_auto_generated_on_create(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        booking.refresh_from_db()
        assert booking.booking_code is not None
        assert booking.booking_code != ""

    def test_TC_BK_MDL_002_booking_code_starts_with_AGD(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=100_000.0,
            final_price=100_000.0,
        )
        assert booking.booking_code.startswith("AGD")

    def test_TC_BK_MDL_003_booking_code_length_is_9(self):
        booking = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=2_000_000.0,
            final_price=2_000_000.0,
        )
        assert len(booking.booking_code) == 9

    def test_TC_BK_MDL_004_booking_code_unchanged_on_update(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=300_000.0,
            final_price=300_000.0,
        )
        original_code = booking.booking_code
        booking.total_price = 400_000.0
        booking.save()
        booking.refresh_from_db()
        assert booking.booking_code == original_code

    def test_TC_BK_MDL_005_booking_codes_are_unique(self):
        booking1 = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=100_000.0,
            final_price=100_000.0,
        )
        booking2 = Booking.objects.create(
            service_type=ServiceType.FLIGHT,
            total_price=200_000.0,
            final_price=200_000.0,
        )
        assert booking1.booking_code != booking2.booking_code

    def test_TC_BK_MDL_006_default_status_is_pending(self):
        booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=100_000.0,
            final_price=100_000.0,
        )
        booking.refresh_from_db()
        assert booking.status == BookingStatus.PENDING

    def test_TC_BK_MDL_007_default_total_price_is_zero(self):
        booking = Booking.objects.create(service_type=ServiceType.HOTEL)
        assert booking.total_price == 0.0


@pytest.mark.django_db
class TestGuestInfoModel:
    def setup_method(self, method):
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_BK_MDL_008_guest_info_linked_to_booking(self):
        guest = GuestInfo.objects.create(
            booking=self.booking,
            full_name="Nguyen Van A",
            email="nguyenvana@test.com",
            phone="0901234567",
        )
        retrieved = GuestInfo.objects.get(booking=self.booking)
        assert retrieved.full_name == "Nguyen Van A"
        assert retrieved.email == "nguyenvana@test.com"
        assert retrieved.booking_id == self.booking.id
        assert retrieved.id == guest.id


@pytest.mark.django_db
class TestRefundPolicyModel:
    def test_TC_BK_MDL_009_default_policy_type_is_full_refund(self):
        policy = RefundPolicy.objects.create(
            service_type=ServiceType.HOTEL,
            name="Policy test mặc định",
        )
        policy.refresh_from_db()
        assert policy.policy_type == RefundPolicy.PolicyType.FULL_REFUND

    def test_TC_BK_MDL_010_is_active_default_true(self):
        policy = RefundPolicy.objects.create(
            service_type=ServiceType.FLIGHT,
            name="Policy flight test",
        )
        assert policy.is_active
