import datetime as _dt
import re
from unittest.mock import MagicMock, patch

import pytest
from rest_framework.test import APIClient

from accounts.models import CustomUser
from bookings.constants.booking_status import BookingStatus
from bookings.constants.service_type import ServiceType
from bookings.models import Booking, GuestInfo
from payments.constants.payment_method import PaymentMethod
from payments.constants.payment_status import PaymentStatus
from payments.models import Payment
from payments.views import PaymentViewSet


def _make_payment_with_date(service_type, amount, date_obj):
    booking = Booking.objects.create(
        service_type=service_type,
        total_price=amount,
        final_price=amount,
    )
    p = Payment.objects.create(
        booking=booking,
        method=PaymentMethod.ONLINE,
        amount=amount,
    )
    aware_dt = _dt.datetime(date_obj.year, date_obj.month, date_obj.day, tzinfo=_dt.timezone.utc)
    Payment.objects.filter(id=p.id).update(created_at=aware_dt)
    return p


@pytest.mark.django_db
class TestPaymentCreateView:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )

    def test_TC_PAY_VW_001_missing_booking_id_returns_400(self):
        response = self.client.post("/api/payments/", data={}, format="json")
        assert response.status_code == 400
        assert "booking_id" in response.data.get("detail", "")

    def test_TC_PAY_VW_002_nonexistent_booking_id_returns_404(self):
        response = self.client.post("/api/payments/", data={"booking_id": 99999}, format="json")
        assert response.status_code == 404

    def test_TC_PAY_VW_003_valid_booking_creates_payment_in_db(self):
        count_before = Payment.objects.count()
        response = self.client.post(
            "/api/payments/",
            data={"booking_id": self.booking.id, "amount": 500_000.0, "method": PaymentMethod.ONLINE},
            format="json",
        )
        assert response.status_code == 201
        assert Payment.objects.count() == count_before + 1
        payment = Payment.objects.filter(booking=self.booking).first()
        assert payment is not None
        assert payment.status == str(PaymentStatus.PENDING)
        assert payment.booking_id == self.booking.id


@pytest.mark.django_db
class TestPaymentPayView:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
        )

    @pytest.mark.xfail(reason="[BUG] guard check compares string vs IntegerChoices → bypasses guard")
    def test_TC_PAY_VW_004_already_success_payment_returns_400(self):
        self.payment.status = PaymentStatus.SUCCESS
        self.payment.save()
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"success_url": "http://localhost:3000/success", "cancel_url": "http://localhost:3000/cancel"},
            format="json",
        )
        assert response.status_code == 400
        assert "already processed" in response.data.get("detail", "")

    def test_TC_PAY_VW_005_missing_cancel_url_returns_400(self):
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"success_url": "http://localhost:3000/success"},
            format="json",
        )
        assert response.status_code == 400

    def test_TC_PAY_VW_005b_missing_success_url_returns_400(self):
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"cancel_url": "http://localhost:3000/cancel"},
            format="json",
        )
        assert response.status_code == 400

    @patch("payments.views.stripe.checkout.Session.create")
    def test_TC_PAY_VW_006_valid_pay_returns_checkout_url_and_saves_transaction_id(self, mock_stripe_create):
        mock_session = MagicMock()
        mock_session.id = "cs_test_session_abc123"
        mock_session.url = "https://checkout.stripe.com/pay/cs_test_session_abc123"
        mock_stripe_create.return_value = mock_session
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"success_url": "http://localhost:3000/success", "cancel_url": "http://localhost:3000/cancel"},
            format="json",
        )
        assert response.status_code == 200
        assert "checkout_url" in response.data
        assert response.data["checkout_session_id"] == "cs_test_session_abc123"
        self.payment.refresh_from_db()
        assert self.payment.transaction_id == "cs_test_session_abc123"


@pytest.mark.django_db
class TestPaymentCaptureView:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(
            service_type=ServiceType.HOTEL,
            total_price=500_000.0,
            final_price=500_000.0,
            status=BookingStatus.PENDING,
            payment_status=PaymentStatus.PENDING,
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            method=PaymentMethod.ONLINE,
            amount=500_000.0,
            status=PaymentStatus.PENDING,
            transaction_id="cs_test_existing_session_xyz",
        )

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_007_capture_paid_confirms_booking_and_payment(self, mock_stripe_retrieve):
        mock_session = MagicMock()
        mock_session.payment_status = "paid"
        mock_stripe_retrieve.return_value = mock_session
        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")
        assert response.status_code == 200
        self.payment.refresh_from_db()
        assert self.payment.status == str(PaymentStatus.SUCCESS)
        self.booking.refresh_from_db()
        assert self.booking.payment_status == PaymentStatus.PAID
        assert self.booking.status == BookingStatus.CONFIRMED

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_008_capture_not_paid_returns_400_and_payment_unchanged(self, mock_stripe_retrieve):
        mock_session = MagicMock()
        mock_session.payment_status = "unpaid"
        mock_stripe_retrieve.return_value = mock_session
        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")
        assert response.status_code == 400
        self.payment.refresh_from_db()
        assert self.payment.status != str(PaymentStatus.SUCCESS)
        self.booking.refresh_from_db()
        assert self.booking.status == BookingStatus.PENDING


@pytest.mark.django_db
class TestPaymentListView:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking_a = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        self.booking_b = Booking.objects.create(service_type=ServiceType.FLIGHT, total_price=2_000_000.0, final_price=2_000_000.0)
        self.payment_a = Payment.objects.create(booking=self.booking_a, method=PaymentMethod.ONLINE, amount=500_000.0, status=PaymentStatus.PENDING)
        self.payment_b = Payment.objects.create(booking=self.booking_b, method=PaymentMethod.CASH, amount=2_000_000.0, status=PaymentStatus.PENDING)

    def test_TC_PAY_VW_009_list_payments_returns_200(self):
        response = self.client.get("/api/payments/payments/")
        assert response.status_code == 200

    def test_TC_PAY_VW_010_list_payments_filter_by_booking_code(self):
        url = f"/api/payments/payments/?booking__booking_code={self.booking_a.booking_code}"
        response = self.client.get(url)
        assert response.status_code == 200
        data_list = response.data.get("data", [])
        returned_ids = [item["id"] for item in data_list]
        assert self.payment_a.id in returned_ids
        assert self.payment_b.id not in returned_ids


@pytest.mark.django_db
class TestPaymentDetailView:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=800_000.0, final_price=800_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=800_000.0, status=PaymentStatus.PENDING)

    def test_TC_PAY_VW_011_get_payment_detail_returns_200_and_isSuccess(self):
        response = self.client.get(f"/api/payments/payments/{self.payment.id}/")
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        assert response.data["data"]["id"] == self.payment.id

    def test_TC_PAY_VW_012_get_nonexistent_payment_detail_returns_404(self):
        response = self.client.get("/api/payments/payments/99999/")
        assert response.status_code == 404


@pytest.mark.django_db
class TestPaymentCreateDuplicate:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=500_000.0, status=PaymentStatus.PENDING)

    @pytest.mark.xfail(reason="[BUG] hasattr(booking, 'payment') always False due to wrong related_name 'payments'")
    def test_TC_PAY_VW_013_create_when_payment_exists_expects_400(self):
        response = self.client.post(
            "/api/payments/",
            data={"booking_id": self.booking.id, "amount": 500_000.0, "method": PaymentMethod.ONLINE},
            format="json",
        )
        assert response.status_code == 400
        assert "already exists" in response.data.get("detail", "")


@pytest.mark.django_db
class TestPaymentPayPaidStatus:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=500_000.0, status=PaymentStatus.PENDING)

    @patch("payments.views.stripe.checkout.Session.create")
    @pytest.mark.xfail(reason="[BUG] guard check compares string vs int IntegerChoices → bypass")
    def test_TC_PAY_VW_014_pay_with_paid_status_expects_400(self, mock_stripe_create):
        self.payment.status = PaymentStatus.PAID
        self.payment.save()
        mock_session = MagicMock()
        mock_session.id = "cs_test_bypass_paid"
        mock_session.url = "https://checkout.stripe.com/pay/cs_test_bypass_paid"
        mock_stripe_create.return_value = mock_session
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"success_url": "http://localhost:3000/success", "cancel_url": "http://localhost:3000/cancel"},
            format="json",
        )
        assert response.status_code == 400
        assert "already processed" in response.data.get("detail", "")


@pytest.mark.django_db
class TestPaymentCaptureEdgeCase:
    def setup_method(self, method):
        self.client = APIClient(raise_request_exception=False)
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=500_000.0, status=PaymentStatus.PENDING, transaction_id=None)

    @patch("payments.views.stripe.checkout.Session.retrieve")
    @pytest.mark.xfail(reason="[BUG] capture() missing try/except around stripe.checkout.Session.retrieve → 500")
    def test_TC_PAY_VW_015_capture_with_null_transaction_id_expects_400(self, mock_stripe_retrieve):
        mock_stripe_retrieve.side_effect = Exception("No such checkout.session: 'None'")
        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")
        assert response.status_code == 400


@pytest.mark.django_db
class TestGetBookingEmail:
    def setup_method(self, method):
        self.viewset = PaymentViewSet()

    def test_TC_PAY_VW_016_booking_with_user_email_returns_user_email(self):
        user = CustomUser.objects.create_user(username="testuser_email", email="user@test.com", password="pass")
        booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0, user=user)
        result = self.viewset.get_booking_email(booking)
        assert result == "user@test.com"

    def test_TC_PAY_VW_017_booking_without_user_with_guest_info_returns_guest_email(self):
        booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        GuestInfo.objects.create(booking=booking, full_name="Guest User", email="guest@test.com", phone="0123456789")
        result = self.viewset.get_booking_email(booking)
        assert result == "guest@test.com"

    def test_TC_PAY_VW_018_booking_without_user_and_guest_info_returns_none(self):
        booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        result = self.viewset.get_booking_email(booking)
        assert result is None


@pytest.mark.django_db
class TestPaymentPayStripeException:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=500_000.0, status=str(PaymentStatus.PENDING))

    @patch("payments.views.stripe.checkout.Session.create")
    def test_TC_PAY_VW_019_pay_stripe_exception_returns_400(self, mock_create):
        mock_create.side_effect = Exception("stripe test error")
        response = self.client.post(
            f"/api/payments/{self.payment.id}/pay/",
            data={"success_url": "http://localhost:3000/success", "cancel_url": "http://localhost:3000/cancel"},
            format="json",
        )
        assert response.status_code == 400
        assert "stripe test error" in response.data.get("detail", "")


@pytest.mark.django_db
class TestPaymentCaptureEmailNone:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=600_000.0, final_price=600_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=600_000.0, transaction_id="cs_test_email_none_xxx")

    @patch("payments.views.stripe.checkout.Session.retrieve")
    def test_TC_PAY_VW_020_capture_email_to_none_still_confirms_booking(self, mock_retrieve):
        mock_session = MagicMock()
        mock_session.payment_status = "paid"
        mock_retrieve.return_value = mock_session
        response = self.client.post(f"/api/payments/{self.payment.id}/capture/")
        assert response.status_code == 200
        assert response.data.get("detail") == "Payment completed successfully"


@pytest.mark.django_db
class TestPaymentDetailViewUpdateDestroy:
    def setup_method(self, method):
        self.client = APIClient()
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=500_000.0)

    def test_TC_PAY_VW_021_update_payment_returns_200_and_persists(self):
        response = self.client.put(
            f"/api/payments/payments/{self.payment.id}/",
            data={"booking": self.booking.id, "method": PaymentMethod.ONLINE, "amount": 999_000.0, "status": str(PaymentStatus.PENDING)},
            format="json",
        )
        assert response.status_code == 200
        self.payment.refresh_from_db()
        assert self.payment.amount == pytest.approx(999_000.0)

    def test_TC_PAY_VW_022_destroy_payment_returns_204_and_removes_from_db(self):
        pk = self.payment.id
        count_before = Payment.objects.count()
        response = self.client.delete(f"/api/payments/payments/{self.payment.id}/")
        assert response.status_code == 204
        assert Payment.objects.count() == count_before - 1
        assert not Payment.objects.filter(id=pk).exists()


@pytest.mark.django_db
class TestPaymentListOverviewStatisticBy:
    def setup_method(self, method):
        self.client = APIClient()
        _make_payment_with_date(ServiceType.HOTEL, 300_000.0, _dt.date(2025, 3, 15))
        _make_payment_with_date(ServiceType.FLIGHT, 500_000.0, _dt.date(2025, 6, 20))

    def test_TC_PAY_VW_023_overview_statistic_by_month_returns_200(self):
        response = self.client.get("/api/payments/payments/overview/?statistic_by=month")
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        data = response.data.get("data", {})
        assert "labels" in data
        assert "revenues" in data
        assert "revenue_growth" in data
        assert len(data["labels"]) > 0

    def test_TC_PAY_VW_024_overview_statistic_by_day_labels_not_year_only(self):
        response = self.client.get("/api/payments/payments/overview/?statistic_by=day")
        assert response.status_code == 200
        data = response.data.get("data", {})
        labels = data.get("labels", [])
        assert len(labels) > 0
        for label in labels:
            assert not re.match(r"^\d{4}$", label)

    def test_TC_PAY_VW_025_overview_statistic_by_quarter_labels_start_with_Q(self):
        response = self.client.get("/api/payments/payments/overview/?statistic_by=quarter")
        assert response.status_code == 200
        data = response.data.get("data", {})
        labels = data.get("labels", [])
        assert len(labels) > 0
        for label in labels:
            assert label.startswith("Q"), f"Label '{label}' must start with 'Q'"

    def test_TC_PAY_VW_026_overview_statistic_by_year_labels_are_4digit(self):
        response = self.client.get("/api/payments/payments/overview/?statistic_by=year")
        assert response.status_code == 200
        data = response.data.get("data", {})
        labels = data.get("labels", [])
        assert len(labels) > 0
        for label in labels:
            assert re.match(r"^\d{4}$", label), f"Label '{label}' must be 4-digit year"


@pytest.mark.django_db
class TestPaymentListOverviewCalcGrowth:
    def setup_method(self, method):
        self.client = APIClient()

    def test_TC_PAY_VW_027_overview_empty_db_returns_zero_growth(self):
        response = self.client.get("/api/payments/payments/overview/")
        assert response.status_code == 200
        data = response.data.get("data", {})
        assert data.get("revenue_growth") == 0.0
        assert data.get("customer_growth") == 0.0
        assert data.get("order_growth") == 0.0

    def test_TC_PAY_VW_028_overview_single_period_returns_zero_growth(self):
        _make_payment_with_date(ServiceType.HOTEL, 200_000.0, _dt.date(2025, 4, 5))
        _make_payment_with_date(ServiceType.HOTEL, 150_000.0, _dt.date(2025, 4, 20))
        response = self.client.get("/api/payments/payments/overview/?statistic_by=month")
        assert response.status_code == 200
        data = response.data.get("data", {})
        assert data.get("revenue_growth") == 0.0


@pytest.mark.django_db
class TestPaymentListOverviewFilter:
    def setup_method(self, method):
        self.client = APIClient()
        self.pay_hotel = _make_payment_with_date(ServiceType.HOTEL, 300_000.0, _dt.date(2025, 1, 15))
        self.pay_flight = _make_payment_with_date(ServiceType.FLIGHT, 900_000.0, _dt.date(2025, 5, 20))

    def test_TC_PAY_VW_029_overview_filter_min_max_date_returns_only_matching(self):
        response = self.client.get("/api/payments/payments/overview/?statistic_by=month&min_date=2025-01-01&max_date=2025-02-28")
        assert response.status_code == 200
        data = response.data.get("data", {})
        revenues = data.get("revenues", [])
        assert len(revenues) == 1
        assert revenues[0] == pytest.approx(300_000.0)

    def test_TC_PAY_VW_030_overview_filter_service_type_flight_returns_only_flight(self):
        response = self.client.get(f"/api/payments/payments/overview/?booking__service_type={ServiceType.FLIGHT}&statistic_by=year")
        assert response.status_code == 200
        data = response.data.get("data", {})
        revenues = data.get("revenues", [])
        assert sum(revenues) == pytest.approx(900_000.0)


@pytest.mark.django_db
class TestPaymentCreateViewEndpoint:
    def setup_method(self, method):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(username="createview_user", email="createview@test.com", password="pass")
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=400_000.0, final_price=400_000.0)

    def test_TC_PAY_VW_031_create_view_valid_data_returns_200_isSuccess(self):
        self.client.force_authenticate(user=self.user)
        count_before = Payment.objects.count()
        response = self.client.post(
            "/api/payments/payments/create/",
            data={"booking": self.booking.id, "method": PaymentMethod.ONLINE, "amount": 400_000.0},
            format="json",
        )
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        assert Payment.objects.count() == count_before + 1

    def test_TC_PAY_VW_032_create_view_invalid_data_returns_400_isSuccess_false(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/payments/payments/create/",
            data={"method": PaymentMethod.ONLINE, "amount": 400_000.0},
            format="json",
        )
        assert response.status_code == 400
        assert not response.data.get("isSuccess")


@pytest.mark.django_db
class TestPaymentUpdateViewEndpoint:
    def setup_method(self, method):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(username="updateview_user", email="updateview@test.com", password="pass")
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=500_000.0, final_price=500_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=500_000.0)

    def test_TC_PAY_VW_033_update_view_valid_data_returns_200_isSuccess(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(
            f"/api/payments/payments/{self.payment.id}/update/",
            data={"amount": 750_000.0},
            format="json",
        )
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        self.payment.refresh_from_db()
        assert self.payment.amount == pytest.approx(750_000.0)

    def test_TC_PAY_VW_034_update_view_invalid_booking_returns_400_isSuccess_false(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(
            f"/api/payments/payments/{self.payment.id}/update/",
            data={"booking": 99999},
            format="json",
        )
        assert response.status_code == 400
        assert not response.data.get("isSuccess")


@pytest.mark.django_db
class TestPaymentDeleteViewEndpoint:
    def setup_method(self, method):
        self.client = APIClient()
        self.user = CustomUser.objects.create_user(username="deleteview_user", email="deleteview@test.com", password="pass")
        self.booking = Booking.objects.create(service_type=ServiceType.HOTEL, total_price=200_000.0, final_price=200_000.0)
        self.payment = Payment.objects.create(booking=self.booking, method=PaymentMethod.ONLINE, amount=200_000.0)

    def test_TC_PAY_VW_035_delete_view_returns_200_and_removes_from_db(self):
        self.client.force_authenticate(user=self.user)
        pk = self.payment.id
        count_before = Payment.objects.count()
        response = self.client.delete(f"/api/payments/payments/{self.payment.id}/delete/")
        assert response.status_code == 200
        assert response.data.get("isSuccess")
        assert Payment.objects.count() == count_before - 1
        assert not Payment.objects.filter(id=pk).exists()
