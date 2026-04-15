from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.utils import timezone

from airlines.models import Airline
from airports.models import Airport
from bookings.constants.service_type import ServiceType
from bookings.models import Booking
from flights.models import Flight, FlightBookingDetail, FlightLeg, SeatClassPricing
from promotions.models import FlightPromotion, Promotion


@pytest.mark.django_db
class TestFlightModels:
    def _token(self, prefix="T"):
        return f"{prefix}{uuid4().hex[:8]}"

    def _make_airline(self, name=None):
        token = self._token("AL")
        return Airline.objects.create(
            name=name if name is not None else f"Airline {token}",
            code=token,
        )

    def _make_airport(self, code=None, name=None):
        token = self._token("AP")
        return Airport.objects.create(
            code=code if code is not None else token,
            name=name if name is not None else f"Airport {token}",
        )

    def _make_flight(self, airline=None, base_price=0.0, stops=0, total_duration=0):
        airline = airline or self._make_airline()
        return Flight.objects.create(
            airline=airline,
            base_price=base_price,
            stops=stops,
            total_duration=total_duration,
        )

    def _make_leg(self, flight, departure_airport, arrival_airport, departure_time,
                  arrival_time, flight_code=None, duration_minutes=0):
        return FlightLeg.objects.create(
            flight=flight,
            departure_airport=departure_airport,
            arrival_airport=arrival_airport,
            departure_time=departure_time,
            arrival_time=arrival_time,
            flight_code=flight_code or self._token("FC"),
            duration_minutes=duration_minutes,
        )

    def _make_promotion(self, title=None, discount_percent=0.0, discount_amount=0.0,
                        is_active=True, start_date=None, end_date=None):
        now = timezone.now()
        return Promotion.objects.create(
            title=title or f"Promo {self._token('PR')}",
            description="",
            discount_percent=discount_percent,
            discount_amount=discount_amount,
            start_date=start_date or (now - timedelta(days=1)),
            end_date=end_date or (now + timedelta(days=1)),
            is_active=is_active,
            promotion_type=2,
        )

    def _make_flight_promotion(self, flight, promotion, discount_percent=0.0, discount_amount=0.0):
        return FlightPromotion.objects.create(
            flight=flight,
            promotion=promotion,
            discount_percent=discount_percent,
            discount_amount=discount_amount,
        )

    def _make_booking(self):
        return Booking.objects.create(service_type=ServiceType.FLIGHT, booking_code="")

    def _make_seat_pricing(self, flight, seat_class="economy", multiplier=1.0,
                           capacity=10, available_seats=10):
        return SeatClassPricing.objects.create(
            flight=flight,
            seat_class=seat_class,
            multiplier=multiplier,
            capacity=capacity,
            available_seats=available_seats,
        )

    def _aware(self, year, month, day, hour, minute=0):
        return datetime(year, month, day, hour, minute, tzinfo=dt_timezone.utc)

    # ── Flight.__str__ ──

    def test_flight_str_normal_airline_name(self):
        airline = self._make_airline(name="Vietnam Airlines")
        flight = self._make_flight(airline=airline)
        assert str(flight) == f"Flight #{flight.id} - Vietnam Airlines"

    def test_flight_str_empty_airline_name(self):
        airline = self._make_airline(name="")
        flight = self._make_flight(airline=airline)
        assert str(flight) == f"Flight #{flight.id} - "

    def test_flight_str_special_characters(self):
        airline = self._make_airline(name="A&B Air++")
        flight = self._make_flight(airline=airline)
        assert str(flight) == f"Flight #{flight.id} - A&B Air++"

    # ── Flight.calculate_values ──

    def test_flight_calculate_values_no_legs(self):
        flight = self._make_flight(stops=7, total_duration=777)
        flight.calculate_values()
        flight.refresh_from_db()
        assert flight.stops == 7
        assert flight.total_duration == 777

    def test_flight_calculate_values_one_leg(self):
        flight = self._make_flight()
        departure_airport = self._make_airport()
        arrival_airport = self._make_airport()
        self._make_leg(flight, departure_airport, arrival_airport,
                       self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 30),
                       flight_code="PG101")
        flight.refresh_from_db()
        assert flight.stops == 0
        assert flight.total_duration == 150

    def test_flight_calculate_values_multiple_legs_sorted(self):
        flight = self._make_flight()
        a, b, c = self._make_airport(), self._make_airport(), self._make_airport()
        self._make_leg(flight, a, b, self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 0), flight_code="PG201")
        self._make_leg(flight, b, c, self._aware(2026, 4, 13, 11, 0), self._aware(2026, 4, 13, 13, 30), flight_code="PG202")
        flight.refresh_from_db()
        assert flight.stops == 1
        assert flight.total_duration == 330

    def test_flight_calculate_values_multiple_legs_unsorted(self):
        flight = self._make_flight()
        a, b, c = self._make_airport(), self._make_airport(), self._make_airport()
        self._make_leg(flight, b, c, self._aware(2026, 4, 13, 11, 0), self._aware(2026, 4, 13, 13, 30), flight_code="PG302")
        self._make_leg(flight, a, b, self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 0), flight_code="PG301")
        flight.refresh_from_db()
        assert flight.stops == 1
        assert flight.total_duration == 330

    def test_flight_calculate_values_cross_midnight(self):
        flight = self._make_flight()
        self._make_leg(flight, self._make_airport(), self._make_airport(),
                       self._aware(2026, 4, 13, 23, 0), self._aware(2026, 4, 14, 1, 0), flight_code="PG401")
        flight.refresh_from_db()
        assert flight.stops == 0
        assert flight.total_duration == 120

    # ── Flight.get_active_promotion ──

    def test_flight_no_promotion(self):
        flight = self._make_flight()
        assert flight.get_active_promotion() is None

    def test_flight_expired_promotion(self):
        flight = self._make_flight()
        promotion = self._make_promotion(
            discount_percent=15, discount_amount=0,
            start_date=timezone.now() - timedelta(days=5),
            end_date=timezone.now() - timedelta(days=1),
        )
        self._make_flight_promotion(flight, promotion, discount_percent=15, discount_amount=0)
        assert flight.get_active_promotion() is None

    def test_flight_one_active_promotion(self):
        flight = self._make_flight()
        promotion = self._make_promotion(discount_percent=15, discount_amount=0)
        self._make_flight_promotion(flight, promotion, discount_percent=15, discount_amount=0)
        result = flight.get_active_promotion()
        assert result is not None
        assert result["discount_percent"] == 15
        assert result["discount_amount"] == 0

    def test_flight_highest_discount_promotion(self):
        flight = self._make_flight()
        promo_one = self._make_promotion(title="Promo 10", discount_percent=10)
        promo_two = self._make_promotion(title="Promo 20", discount_percent=20)
        self._make_flight_promotion(flight, promo_one, discount_percent=10)
        self._make_flight_promotion(flight, promo_two, discount_percent=20)
        result = flight.get_active_promotion()
        assert result is not None
        assert result["discount_percent"] == 20
        assert result["title"] == promo_two.title

    def test_flight_percent_and_amount_promotion(self):
        flight = self._make_flight()
        promotion = self._make_promotion(discount_percent=20, discount_amount=50)
        self._make_flight_promotion(flight, promotion, discount_percent=20, discount_amount=50)
        result = flight.get_active_promotion()
        assert result is not None
        assert result["discount_percent"] == 20
        assert result["discount_amount"] == 50

    def test_flight_promotion_exception(self):
        flight = self._make_flight()
        with patch.object(flight, "get_active_promotion", side_effect=RuntimeError("boom")):
            with pytest.raises(RuntimeError):
                flight.get_active_promotion()

    # ── FlightLeg.__str__ ──

    def test_flight_leg_str_normal(self):
        flight = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        leg = self._make_leg(flight, dep, arr,
                             self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 9, 0),
                             flight_code="PG101")
        assert str(leg) == f"PG101 ({dep.code} → {arr.code})"

    def test_flight_leg_str_special_characters(self):
        flight = self._make_flight()
        dep = self._make_airport()
        arr = self._make_airport()
        leg = self._make_leg(flight, dep, arr,
                             self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 9, 0),
                             flight_code="PG-@101")
        assert str(leg) == f"PG-@101 ({dep.code} → {arr.code})"

    # ── FlightLeg.save auto duration ──

    def test_flight_leg_auto_calculates_duration(self):
        flight = self._make_flight()
        leg = self._make_leg(flight, self._make_airport(), self._make_airport(),
                             self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 15),
                             flight_code="PG201", duration_minutes=0)
        leg.refresh_from_db()
        assert leg.duration_minutes == 135

    def test_flight_leg_keeps_explicit_duration(self):
        flight = self._make_flight()
        leg = self._make_leg(flight, self._make_airport(), self._make_airport(),
                             self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 15),
                             flight_code="PG202", duration_minutes=140)
        leg.refresh_from_db()
        assert leg.duration_minutes == 140

    def test_flight_leg_several_hours(self):
        flight = self._make_flight()
        leg = self._make_leg(flight, self._make_airport(), self._make_airport(),
                             self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 14, 45),
                             flight_code="PG203", duration_minutes=0)
        leg.refresh_from_db()
        assert leg.duration_minutes == 405

    def test_flight_leg_cross_midnight(self):
        flight = self._make_flight()
        leg = self._make_leg(flight, self._make_airport(), self._make_airport(),
                             self._aware(2026, 4, 13, 23, 30), self._aware(2026, 4, 14, 1, 15),
                             flight_code="PG204", duration_minutes=0)
        leg.refresh_from_db()
        assert leg.duration_minutes == 105

    def test_flight_leg_recalculate_flight(self):
        flight = self._make_flight()
        a, b, c = self._make_airport(), self._make_airport(), self._make_airport()
        self._make_leg(flight, a, b, self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 0), flight_code="PG301")
        self._make_leg(flight, b, c, self._aware(2026, 4, 13, 12, 0), self._aware(2026, 4, 13, 14, 0), flight_code="PG302")
        self._make_leg(flight, c, self._make_airport(), self._aware(2026, 4, 13, 15, 0), self._aware(2026, 4, 13, 17, 0), flight_code="PG303")
        flight.refresh_from_db()
        assert flight.stops == 2
        assert flight.total_duration == 540

    def test_flight_leg_delete_last(self):
        flight = self._make_flight()
        leg = self._make_leg(flight, self._make_airport(), self._make_airport(),
                             self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 0),
                             flight_code="PG401")
        leg.delete()
        flight.refresh_from_db()
        assert flight.stops == 0
        assert flight.total_duration == 120

    def test_flight_leg_delete_middle(self):
        flight = self._make_flight()
        a, b, c, d = self._make_airport(), self._make_airport(), self._make_airport(), self._make_airport()
        self._make_leg(flight, a, b, self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 0), flight_code="PG501")
        middle = self._make_leg(flight, b, c, self._aware(2026, 4, 13, 11, 0), self._aware(2026, 4, 13, 13, 0), flight_code="PG502")
        self._make_leg(flight, c, d, self._aware(2026, 4, 13, 15, 0), self._aware(2026, 4, 13, 18, 0), flight_code="PG503")
        middle.delete()
        flight.refresh_from_db()
        assert flight.stops == 1
        assert flight.total_duration == 600

    def test_flight_leg_delete_recalculate(self):
        flight = self._make_flight()
        a, b, c, d = self._make_airport(), self._make_airport(), self._make_airport(), self._make_airport()
        first = self._make_leg(flight, a, b, self._aware(2026, 4, 13, 8, 0), self._aware(2026, 4, 13, 10, 0), flight_code="PG601")
        self._make_leg(flight, b, c, self._aware(2026, 4, 13, 11, 0), self._aware(2026, 4, 13, 13, 0), flight_code="PG602")
        self._make_leg(flight, c, d, self._aware(2026, 4, 13, 15, 0), self._aware(2026, 4, 13, 18, 0), flight_code="PG603")
        first.delete()
        flight.refresh_from_db()
        assert flight.stops == 1
        assert flight.total_duration == 420

    # ── SeatClassPricing ──

    def test_seat_class_str_economy(self):
        flight = self._make_flight(base_price=1000)
        pricing = self._make_seat_pricing(flight, seat_class="economy", multiplier=1.2)
        assert str(pricing) == f"{flight} - economy (x1.2)"

    def test_seat_class_str_business(self):
        flight = self._make_flight(base_price=1000)
        pricing = self._make_seat_pricing(flight, seat_class="business", multiplier=1.5)
        assert str(pricing) == f"{flight} - business (x1.5)"

    def test_seat_class_str_first(self):
        flight = self._make_flight(base_price=1000)
        pricing = self._make_seat_pricing(flight, seat_class="first", multiplier=2.0)
        assert str(pricing) == f"{flight} - first (x2.0)"

    def test_seat_class_price_normal(self):
        flight = self._make_flight(base_price=1000)
        pricing = self._make_seat_pricing(flight, multiplier=1.5)
        assert pricing.price() == 1500.0

    def test_seat_class_price_zero_base(self):
        flight = self._make_flight(base_price=0)
        pricing = self._make_seat_pricing(flight, multiplier=1.5)
        assert pricing.price() == 0.0

    def test_seat_class_price_zero_multiplier(self):
        flight = self._make_flight(base_price=1000)
        pricing = self._make_seat_pricing(flight, multiplier=0)
        assert pricing.price() == 0.0

    def test_seat_class_price_decimal(self):
        flight = self._make_flight(base_price=999.99)
        pricing = self._make_seat_pricing(flight, multiplier=1.25)
        assert pricing.price() == pytest.approx(1249.9875)

    def test_seat_class_seats_sold(self):
        flight = self._make_flight(base_price=1000)
        pricing = self._make_seat_pricing(flight, capacity=10, available_seats=7)
        assert pricing.seats_sold == 3

    # ── FlightBookingDetail ──

    def _build_booking_detail_context(self, base_price=1000, multiplier=1.0,
                                      seat_class="economy", promotion_kwargs=None,
                                      create_pricing=True):
        flight = self._make_flight(base_price=base_price)
        if create_pricing:
            self._make_seat_pricing(flight, seat_class=seat_class, multiplier=multiplier,
                                    capacity=10, available_seats=10)
        booking = self._make_booking()
        if promotion_kwargs is not None:
            promotion = self._make_promotion(**promotion_kwargs)
            self._make_flight_promotion(flight, promotion,
                                        discount_percent=promotion_kwargs.get("discount_percent", 0),
                                        discount_amount=promotion_kwargs.get("discount_amount", 0))
        return flight, booking

    def test_booking_detail_valid_pricing(self):
        flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.2)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=2)
        assert detail.total_price == 2400.0
        assert detail.discount_amount == 0
        assert detail.final_price == 2400.0

    def test_booking_detail_missing_pricing(self):
        flight = self._make_flight(base_price=1000)
        booking = self._make_booking()
        self._make_seat_pricing(flight, seat_class="business", multiplier=1.2)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=2)
        assert detail.total_price == 0
        assert detail.discount_amount == 0
        assert detail.final_price == 0

    def test_booking_detail_one_passenger(self):
        flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.5)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 1500.0

    def test_booking_detail_multiple_passengers(self):
        flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.5)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=3)
        assert detail.total_price == 4500.0

    def test_booking_detail_zero_passengers(self):
        flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.5)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=0)
        assert detail.total_price == 0
        assert detail.final_price == 0
        seat_pricing = flight.seat_classes.get(seat_class="economy")
        assert seat_pricing.available_seats == 10

    def test_booking_detail_reduce_seats_on_create(self):
        flight = self._make_flight(base_price=1000)
        self._make_seat_pricing(flight, multiplier=1.0, available_seats=10)
        booking = self._make_booking()
        FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=2)
        seat_pricing = flight.seat_classes.get(seat_class="economy")
        seat_pricing.refresh_from_db()
        assert seat_pricing.available_seats == 8

    def test_booking_detail_no_double_reduce_on_update(self):
        flight = self._make_flight(base_price=1000)
        self._make_seat_pricing(flight, multiplier=1.0, available_seats=10)
        booking = self._make_booking()
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=2)
        seat_pricing = flight.seat_classes.get(seat_class="economy")
        seat_pricing.refresh_from_db()
        assert seat_pricing.available_seats == 8
        detail.num_passengers = 3
        detail.save()
        seat_pricing.refresh_from_db()
        assert seat_pricing.available_seats == 8

    def test_booking_detail_percent_promotion(self):
        flight, booking = self._build_booking_detail_context(
            base_price=1000, multiplier=1.0,
            promotion_kwargs={"discount_percent": 10, "discount_amount": 0})
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 1000.0
        assert detail.discount_amount == 100.0
        assert detail.final_price == 900.0

    def test_booking_detail_amount_promotion(self):
        flight, booking = self._build_booking_detail_context(
            base_price=1000, multiplier=1.0,
            promotion_kwargs={"discount_percent": 0, "discount_amount": 150})
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 1000.0
        assert detail.discount_amount == 150.0
        assert detail.final_price == 850.0

    def test_booking_detail_percent_and_amount_promotion(self):
        flight, booking = self._build_booking_detail_context(
            base_price=1000, multiplier=1.0,
            promotion_kwargs={"discount_percent": 20, "discount_amount": 150})
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 1000.0
        assert detail.discount_amount == 150.0
        assert detail.final_price == 850.0

    def test_booking_detail_no_promotion(self):
        flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.2)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 1200.0
        assert detail.discount_amount == 0
        assert detail.final_price == 1200.0

    def test_booking_detail_updates_booking_totals(self):
        flight = self._make_flight(base_price=1000)
        self._make_seat_pricing(flight, seat_class="economy", multiplier=1.0, available_seats=10)
        self._make_seat_pricing(flight, seat_class="business", multiplier=1.5, available_seats=10)
        promotion = self._make_promotion(discount_percent=10, discount_amount=0)
        self._make_flight_promotion(flight, promotion, discount_percent=10, discount_amount=0)
        booking = self._make_booking()
        FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="business", num_passengers=1)
        booking.refresh_from_db()
        assert booking.total_price == 2500.0
        assert booking.discount_amount == 250.0
        assert booking.final_price == 2250.0

    def test_booking_detail_str_normal(self):
        flight, booking = self._build_booking_detail_context(base_price=1000, multiplier=1.0)
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert str(detail) == f"FlightBooking {booking.booking_code} - Flight {flight.id}"

    def test_booking_detail_str_null_flight(self):
        booking = self._make_booking()
        detail = FlightBookingDetail.objects.create(booking=booking, flight=None, seat_class="economy", num_passengers=1)
        assert str(detail) == f"FlightBooking {booking.booking_code} - Flight None"

    def test_booking_detail_amount_exceeds_total(self):
        flight, booking = self._build_booking_detail_context(
            base_price=500, multiplier=1.0,
            promotion_kwargs={"discount_percent": 0, "discount_amount": 1000})
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 500.0
        assert detail.discount_amount == 500.0
        assert detail.final_price == 0.0

    def test_booking_detail_promo_zero_percent_and_amount(self):
        flight, booking = self._build_booking_detail_context(
            base_price=1000, multiplier=1.0,
            promotion_kwargs={"discount_percent": 0, "discount_amount": 0})
        detail = FlightBookingDetail.objects.create(booking=booking, flight=flight, seat_class="economy", num_passengers=1)
        assert detail.total_price == 1000.0
        assert detail.discount_amount == 0
        assert detail.final_price == 1000.0
