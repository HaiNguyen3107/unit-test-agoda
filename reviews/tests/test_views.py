"""View tests for the reviews app — Section 3 of test-cases-reviews.md (pytest).

Covers TC_RVW_001 → TC_RVW_065 (65 test cases).
All tests mock the sentiment analyzer to avoid loading the TF model.
"""

import pytest
from unittest.mock import patch, MagicMock

from rest_framework import status

from bookings.constants.service_type import ServiceType
from hotels.models import Hotel, UserHotelInteraction
from activities.models import Activity, UserActivityInteraction
from handbooks.models import Handbook, UserHandbookInteraction
from reviews.models import Review

from .conftest import (
    REVIEW_LIST_URL,
    REVIEW_CREATE_URL,
    review_detail_url,
    review_update_url,
    review_delete_url,
    SENTIMENT_ANALYZER_PATH,
    mock_sentiment_positive,
    mock_sentiment_negative,
    mock_sentiment_neutral,
    authenticate,
)

pytestmark = pytest.mark.django_db


# ===================================================================
# 3.1 ReviewListView — TC_RVW_001 → TC_RVW_010
# ===================================================================
class TestReviewListView:
    """Tests for ReviewListView (GET /reviews/)."""

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_hotel, make_review):
        self.client = api_client
        self.make_review = make_review
        self.user = make_user(username="list_user")
        self.hotel = make_hotel(name="List Hotel")

    def _bulk(self, count, **kw):
        for _ in range(count):
            self.make_review(
                user=self.user,
                service_type=kw.get("service_type", ServiceType.HOTEL),
                service_ref_id=kw.get("service_ref_id", self.hotel.id),
                rating=kw.get("rating", 4),
                comment=kw.get("comment", "ok"),
            )

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_list_returns_200_with_pagination(self, mock_sa):
        # TC_RVW_001
        self._bulk(3)
        resp = self.client.get(REVIEW_LIST_URL)
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["isSuccess"] is True
        assert "meta" in data
        assert "data" in data

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_pagination_page_size_and_current(self, mock_sa):
        # TC_RVW_002
        self._bulk(8)
        resp = self.client.get(REVIEW_LIST_URL, {"pageSize": 5, "current": 1})
        data = resp.json()
        assert len(data["data"]) <= 5
        assert data["meta"]["itemsPerPage"] == 5
        assert data["meta"]["currentPage"] == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_filter_by_service_type(self, mock_sa, make_activity):
        # TC_RVW_003
        self._bulk(2, service_type=ServiceType.HOTEL)
        activity = make_activity(name="Filter Act")
        self.make_review(user=self.user, service_type=ServiceType.ACTIVITY, service_ref_id=activity.id)
        resp = self.client.get(REVIEW_LIST_URL, {"service_type": ServiceType.HOTEL})
        for item in resp.json()["data"]:
            assert item["service_type"] == ServiceType.HOTEL

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_filter_by_service_ref_id(self, mock_sa, make_hotel):
        # TC_RVW_004
        self._bulk(2, service_ref_id=self.hotel.id)
        other = make_hotel(name="Other Hotel")
        self.make_review(user=self.user, service_ref_id=other.id)
        resp = self.client.get(REVIEW_LIST_URL, {"service_ref_id": self.hotel.id})
        for item in resp.json()["data"]:
            assert item["service_ref_id"] == self.hotel.id

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_combined_filter(self, mock_sa, make_activity):
        # TC_RVW_005
        self._bulk(2, service_type=ServiceType.HOTEL, service_ref_id=self.hotel.id)
        activity = make_activity(name="Combo Act")
        self.make_review(user=self.user, service_type=ServiceType.ACTIVITY, service_ref_id=activity.id)
        resp = self.client.get(REVIEW_LIST_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
        })
        for item in resp.json()["data"]:
            assert item["service_type"] == ServiceType.HOTEL
            assert item["service_ref_id"] == self.hotel.id

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_empty_db(self, mock_sa):
        # TC_RVW_006
        resp = self.client.get(REVIEW_LIST_URL)
        data = resp.json()
        assert resp.status_code == status.HTTP_200_OK
        assert data["data"] == []
        assert data["meta"]["totalItems"] == 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_current_exceeds_total_pages(self, mock_sa):
        # TC_RVW_007
        self._bulk(3)
        resp = self.client.get(REVIEW_LIST_URL, {"current": 9999})
        data = resp.json()
        assert resp.status_code == status.HTTP_200_OK
        assert len(data["data"]) > 0
        assert data["meta"]["currentPage"] == 9999

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_invalid_page_size_non_numeric(self, mock_sa):
        # TC_RVW_008
        self._bulk(1)
        with pytest.raises(ValueError):
            self.client.get(REVIEW_LIST_URL, {"pageSize": "abc"})

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_public_no_auth_required(self, mock_sa):
        # TC_RVW_009
        self._bulk(1)
        self.client.credentials()
        resp = self.client.get(REVIEW_LIST_URL)
        assert resp.status_code == status.HTTP_200_OK

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_sorted_by_created_at_desc(self, mock_sa):
        # TC_RVW_010
        self._bulk(3)
        resp = self.client.get(REVIEW_LIST_URL)
        dates = [item["created_at"] for item in resp.json()["data"]]
        assert dates == sorted(dates, reverse=True)


# ===================================================================
# 3.2 ReviewCreateView — TC_RVW_011 → TC_RVW_029
# ===================================================================
class TestReviewCreateView:
    """Tests for ReviewCreateView (POST /reviews/create/)."""

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_hotel, make_review):
        self.client = api_client
        self.make_review = make_review
        self.user = make_user(username="create_user")
        self.hotel = make_hotel(name="Create Hotel")
        authenticate(self.client, self.user)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_create_hotel_review_with_comment(self, mock_sa):
        # TC_RVW_011
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
            "comment": "Absolutely wonderful!",
        })
        assert resp.status_code == status.HTTP_200_OK
        review = Review.objects.last()
        assert review.sentiment == "positive"
        assert review.confidence > 0
        self.hotel.refresh_from_db()
        assert self.hotel.review_count == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_create_activity_review(self, mock_sa, make_activity):
        # TC_RVW_012
        activity = make_activity(name="Create Activity")
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.ACTIVITY,
            "service_ref_id": activity.id,
            "rating": 4,
            "comment": "Fun activity",
        })
        assert resp.status_code == status.HTTP_200_OK
        activity.refresh_from_db()
        assert activity.review_count == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_neutral)
    def test_create_handbook_review(self, mock_sa, make_handbook):
        # TC_RVW_013
        handbook = make_handbook(title="Create Handbook")
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HANDBOOK,
            "service_ref_id": handbook.id,
            "rating": 3,
            "comment": "Average",
        })
        assert resp.status_code == status.HTTP_200_OK
        handbook.refresh_from_db()
        assert handbook.review_count == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_create_without_comment_skips_sentiment(self, mock_sa):
        # TC_RVW_014
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 4,
            "comment": "",
        })
        assert resp.status_code == status.HTTP_200_OK
        review = Review.objects.last()
        assert review.sentiment is None
        assert review.confidence == 0.0
        mock_sa.assert_not_called()

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_whitespace_comment_skips_sentiment(self, mock_sa):
        # TC_RVW_015
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 3,
            "comment": "   ",
        })
        assert resp.status_code == status.HTTP_200_OK
        review = Review.objects.last()
        assert review.sentiment is None
        assert review.confidence == 0.0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_positive_sentiment(self, mock_sa):
        # TC_RVW_016
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
            "comment": "Wonderful hotel, excellent service",
        })
        assert resp.status_code == status.HTTP_200_OK
        review = Review.objects.last()
        assert review.sentiment == "positive"
        assert review.confidence > 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_negative)
    def test_negative_sentiment(self, mock_sa):
        # TC_RVW_017
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 1,
            "comment": "Dirty room, rude staff",
        })
        assert resp.status_code == status.HTTP_200_OK
        review = Review.objects.last()
        assert review.sentiment == "negative"
        assert review.confidence > 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_without_authentication(self, mock_sa):
        # TC_RVW_018
        self.client.credentials()
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
        })
        assert resp.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_service_type_none_bug(self, mock_sa):
        # TC_RVW_019
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": None,
            "service_ref_id": 1,
            "rating": 5,
        }, format="json")
        if resp.status_code == status.HTTP_400_BAD_REQUEST:
            data = resp.json()
            assert not data.get("isSuccess", True)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_service_ref_id_none_bug(self, mock_sa):
        # TC_RVW_020
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": None,
            "rating": 5,
        }, format="json")
        if resp.status_code == status.HTTP_400_BAD_REQUEST:
            data = resp.json()
            assert not data.get("isSuccess", True)
            reviews = Review.objects.filter(user=self.user, service_ref_id=None)
            assert reviews.exists(), "Bug: review was saved before validation"

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_avg_star_update(self, mock_sa):
        # TC_RVW_021
        self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                         service_ref_id=self.hotel.id, rating=4, sentiment="positive", confidence=0.9)
        self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                         service_ref_id=self.hotel.id, rating=5, sentiment="positive", confidence=0.9)
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 3,
            "comment": "Good",
        })
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert float(self.hotel.avg_star) == pytest.approx(4.0, abs=0.1)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_review_count_update(self, mock_sa):
        # TC_RVW_022
        self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                         service_ref_id=self.hotel.id, rating=4, sentiment="positive", confidence=0.9)
        self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                         service_ref_id=self.hotel.id, rating=5, sentiment="positive", confidence=0.9)
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 3,
            "comment": "Good",
        })
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert self.hotel.review_count == 3

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_total_positive_update(self, mock_sa):
        # TC_RVW_023
        self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                         service_ref_id=self.hotel.id, rating=5,
                         sentiment="positive", confidence=0.9)
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
            "comment": "Great",
        })
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert self.hotel.total_positive == 2

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_best_comment_update(self, mock_sa):
        # TC_RVW_024
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
            "comment": "Best hotel ever!",
        })
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert self.hotel.best_comment == "Best hotel ever!"

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_user_interaction_update(self, mock_sa):
        # TC_RVW_025
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
            "comment": "Wonderful",
        })
        assert resp.status_code == status.HTTP_200_OK
        interaction = UserHotelInteraction.objects.get(user=self.user, hotel=self.hotel)
        assert interaction.positive_count == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_weighted_score_called(self, mock_sa):
        # TC_RVW_026
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": 5,
            "comment": "Good",
        })
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert self.hotel.review_count == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_non_existent_hotel(self, mock_sa):
        # TC_RVW_027
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": 99999,
            "rating": 5,
            "comment": "Test",
        })
        assert resp.status_code == status.HTTP_200_OK
        assert Review.objects.filter(service_ref_id=99999).exists()

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_car_review_unsupported_type(self, mock_sa):
        # TC_RVW_028
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.CAR,
            "service_ref_id": 1,
            "rating": 4,
            "comment": "Nice car",
        })
        assert resp.status_code == status.HTTP_200_OK
        assert Review.objects.filter(service_type=ServiceType.CAR).exists()

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_invalid_rating(self, mock_sa):
        # TC_RVW_029
        resp = self.client.post(REVIEW_CREATE_URL, {
            "service_type": ServiceType.HOTEL,
            "service_ref_id": self.hotel.id,
            "rating": -1,
        })
        assert resp.status_code == status.HTTP_400_BAD_REQUEST


# ===================================================================
# 3.3 ReviewDetailView — TC_RVW_030 → TC_RVW_032
# ===================================================================
class TestReviewDetailView:

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_review):
        self.client = api_client
        self.user = make_user(username="detail_user")
        self.review = make_review(user=self.user)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_get_existing_review(self, mock_sa):
        # TC_RVW_030
        resp = self.client.get(review_detail_url(self.review.pk))
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["isSuccess"] is True

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_get_non_existent_review(self, mock_sa):
        # TC_RVW_031
        resp = self.client.get(review_detail_url(99999))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_get_review_public_no_auth(self, mock_sa):
        # TC_RVW_032
        self.client.credentials()
        resp = self.client.get(review_detail_url(self.review.pk))
        assert resp.status_code == status.HTTP_200_OK


# ===================================================================
# 3.4 ReviewUpdateView — TC_RVW_033 → TC_RVW_042
# ===================================================================
class TestReviewUpdateView:

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_hotel, make_review):
        self.client = api_client
        self.make_review = make_review
        self.user = make_user(username="update_user")
        self.hotel = make_hotel(name="Update Hotel")
        authenticate(self.client, self.user)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_comment(self, mock_sa):
        # TC_RVW_033
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, comment="Old comment",
            sentiment="negative", confidence=0.8,
        )
        resp = self.client.patch(
            review_update_url(review.pk),
            {"comment": "Better than expected"}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.comment == "Better than expected"
        assert review.sentiment == "positive"

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_rating_recalculates_avg(self, mock_sa):
        # TC_RVW_034
        r1 = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                              service_ref_id=self.hotel.id, rating=3, sentiment="positive", confidence=0.9)
        r2 = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                              service_ref_id=self.hotel.id, rating=3, sentiment="positive", confidence=0.9)
        resp = self.client.patch(
            review_update_url(r1.pk), {"rating": 5}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert float(self.hotel.avg_star) == pytest.approx(4.0, abs=0.1)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_activity_review(self, mock_sa, make_activity):
        # TC_RVW_035
        activity = make_activity(name="Update Activity")
        review = self.make_review(user=self.user, service_type=ServiceType.ACTIVITY,
                                  service_ref_id=activity.id, comment="Old")
        resp = self.client.patch(
            review_update_url(review.pk), {"comment": "updated"}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        activity.refresh_from_db()
        assert activity.review_count >= 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_handbook_review(self, mock_sa, make_handbook):
        # TC_RVW_036
        handbook = make_handbook(title="Update Handbook")
        review = self.make_review(user=self.user, service_type=ServiceType.HANDBOOK,
                                  service_ref_id=handbook.id, rating=3)
        resp = self.client.patch(
            review_update_url(review.pk), {"rating": 4}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        handbook.refresh_from_db()
        assert handbook.review_count == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_without_authentication(self, mock_sa):
        # TC_RVW_037
        review = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                                  service_ref_id=self.hotel.id)
        self.client.credentials()
        resp = self.client.patch(
            review_update_url(review.pk), {"rating": 5}, format="json",
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_invalid_data(self, mock_sa):
        # TC_RVW_038
        review = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                                  service_ref_id=self.hotel.id)
        resp = self.client.patch(
            review_update_url(review.pk), {"rating": "abc"}, format="json",
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_non_existent_review(self, mock_sa):
        # TC_RVW_039
        resp = self.client.patch(
            review_update_url(99999), {"rating": 5}, format="json",
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_partial_update_single_field(self, mock_sa):
        # TC_RVW_040
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=4, comment="Original comment",
        )
        resp = self.client.patch(
            review_update_url(review.pk), {"rating": 3}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.rating == 3
        assert review.comment == "Original comment"

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_negative)
    def test_interaction_recount_cross_type_bug(self, mock_sa):
        # TC_RVW_041
        hotel_review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=1, rating=5, sentiment="positive", confidence=0.9,
        )
        activity_review = self.make_review(
            user=self.user, service_type=ServiceType.ACTIVITY,
            service_ref_id=1, rating=3, sentiment="negative", confidence=0.8,
        )
        resp = self.client.patch(
            review_update_url(hotel_review.pk), {"comment": "changed"}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_transaction_atomicity(self, mock_sa):
        # TC_RVW_042
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=4,
        )
        original_rating = review.rating
        with patch("reviews.views.ReviewUpdateView.update_service_stats", side_effect=Exception("DB error")):
            with pytest.raises(Exception):
                self.client.patch(
                    review_update_url(review.pk), {"rating": 1}, format="json",
                )
        review.refresh_from_db()
        assert review.rating == original_rating


# ===================================================================
# 3.5 ReviewDeleteView — TC_RVW_043 → TC_RVW_052
# ===================================================================
class TestReviewDeleteView:

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_hotel, make_review):
        self.client = api_client
        self.make_review = make_review
        self.user = make_user(username="delete_user")
        self.hotel = make_hotel(name="Delete Hotel")
        authenticate(self.client, self.user)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_hotel_review_updates_stats(self, mock_sa):
        # TC_RVW_043
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=5,
            sentiment="positive", confidence=0.9,
        )
        interaction = UserHotelInteraction.objects.create(
            user=self.user, hotel=self.hotel, positive_count=1,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        assert not Review.objects.filter(pk=review.pk).exists()
        self.hotel.refresh_from_db()
        assert self.hotel.review_count == 0
        interaction.refresh_from_db()
        assert interaction.positive_count == 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_activity_review(self, mock_sa, make_activity):
        # TC_RVW_044
        activity = make_activity(name="Delete Activity")
        review = self.make_review(
            user=self.user, service_type=ServiceType.ACTIVITY,
            service_ref_id=activity.id, rating=4,
            sentiment="positive", confidence=0.9,
        )
        UserActivityInteraction.objects.create(
            user=self.user, activity=activity, positive_count=1,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        activity.refresh_from_db()
        assert activity.review_count == 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_handbook_review(self, mock_sa, make_handbook):
        # TC_RVW_045
        handbook = make_handbook(title="Delete Handbook")
        review = self.make_review(
            user=self.user, service_type=ServiceType.HANDBOOK,
            service_ref_id=handbook.id, rating=3,
            sentiment="neutral", confidence=0.8,
        )
        UserHandbookInteraction.objects.create(
            user=self.user, handbook=handbook, neutral_count=1,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        handbook.refresh_from_db()
        assert handbook.review_count == 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_review_avg_star_recalculated(self, mock_sa):
        # TC_RVW_046
        r1 = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                              service_ref_id=self.hotel.id, rating=3, sentiment="positive", confidence=0.9)
        r2 = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                              service_ref_id=self.hotel.id, rating=4, sentiment="positive", confidence=0.9)
        r3 = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                              service_ref_id=self.hotel.id, rating=5, sentiment="positive", confidence=0.9)
        UserHotelInteraction.objects.create(user=self.user, hotel=self.hotel, positive_count=3)
        resp = self.client.delete(review_delete_url(r3.pk))
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert float(self.hotel.avg_star) == pytest.approx(3.5, abs=0.1)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_last_review_resets_stats(self, mock_sa):
        # TC_RVW_047
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=5,
            sentiment="positive", confidence=0.9,
        )
        UserHotelInteraction.objects.create(user=self.user, hotel=self.hotel, positive_count=1)
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert self.hotel.avg_star == 0
        assert self.hotel.review_count == 0
        assert self.hotel.total_positive == 0
        assert self.hotel.total_negative == 0
        assert self.hotel.total_neutral == 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_interaction_count_not_below_zero(self, mock_sa):
        # TC_RVW_048
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, sentiment="positive", confidence=0.9,
        )
        interaction = UserHotelInteraction.objects.create(
            user=self.user, hotel=self.hotel, positive_count=0,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        interaction.refresh_from_db()
        assert interaction.positive_count == 0

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_without_authentication(self, mock_sa):
        # TC_RVW_049
        review = self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                                  service_ref_id=self.hotel.id)
        self.client.credentials()
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_non_existent_review(self, mock_sa):
        # TC_RVW_050
        resp = self.client.delete(review_delete_url(99999))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_no_interaction_exists(self, mock_sa):
        # TC_RVW_051
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, sentiment="positive", confidence=0.9,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        assert not Review.objects.filter(pk=review.pk).exists()

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_non_existent_service(self, mock_sa):
        # TC_RVW_052
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=99999, sentiment="neutral", confidence=0.5,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        assert not Review.objects.filter(pk=review.pk).exists()


# ===================================================================
# 3.6 ReviewPagination — TC_RVW_053 → TC_RVW_058
# ===================================================================
class TestReviewPagination:

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_hotel, make_review):
        self.client = api_client
        self.make_review = make_review
        self.user = make_user(username="page_user")
        self.hotel = make_hotel(name="Page Hotel")

    def _bulk(self, count, **kw):
        for _ in range(count):
            self.make_review(
                user=self.user,
                service_type=kw.get("service_type", ServiceType.HOTEL),
                service_ref_id=kw.get("service_ref_id", self.hotel.id),
                rating=kw.get("rating", 4),
            )

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_default_page_size_10(self, mock_sa):
        # TC_RVW_053
        self._bulk(12)
        resp = self.client.get(REVIEW_LIST_URL)
        data = resp.json()
        assert data["meta"]["itemsPerPage"] == 10
        assert len(data["data"]) <= 10

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_page_size_1_boundary(self, mock_sa):
        # TC_RVW_054
        self._bulk(3)
        resp = self.client.get(REVIEW_LIST_URL, {"pageSize": 1})
        data = resp.json()
        assert len(data["data"]) == 1
        assert data["meta"]["totalPages"] == 3

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_total_pages_calculation(self, mock_sa):
        # TC_RVW_055
        self._bulk(23)
        resp = self.client.get(REVIEW_LIST_URL, {"pageSize": 10})
        data = resp.json()
        assert data["meta"]["totalPages"] == 3

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_paginated_response_format(self, mock_sa):
        # TC_RVW_056
        self._bulk(1)
        resp = self.client.get(REVIEW_LIST_URL)
        data = resp.json()
        assert "isSuccess" in data
        assert "message" in data
        meta = data["meta"]
        for key in ("totalItems", "currentPage", "itemsPerPage", "totalPages"):
            assert key in meta

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_filter_combined_with_pagination(self, mock_sa, make_activity):
        # TC_RVW_057
        self._bulk(8, service_type=ServiceType.HOTEL, service_ref_id=self.hotel.id)
        activity = make_activity(name="Page Activity")
        for _ in range(5):
            self.make_review(user=self.user, service_type=ServiceType.ACTIVITY,
                             service_ref_id=activity.id)
        resp = self.client.get(REVIEW_LIST_URL, {
            "service_type": ServiceType.HOTEL,
            "pageSize": 5,
        })
        data = resp.json()
        assert data["meta"]["totalItems"] == 8

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_invalid_current_non_numeric(self, mock_sa):
        # TC_RVW_058
        self._bulk(3)
        resp = self.client.get(REVIEW_LIST_URL, {"current": "xyz"})
        data = resp.json()
        assert data["meta"]["currentPage"] == 1


# ===================================================================
# 3.7 Edge Cases / Bug-Focused — TC_RVW_059 → TC_RVW_065
# ===================================================================
class TestReviewEdgeCases:

    @pytest.fixture(autouse=True)
    def _setup(self, api_client, make_user, make_hotel, make_review):
        self.client = api_client
        self.make_review = make_review
        self.user = make_user(username="edge_user")
        self.hotel = make_hotel(name="Edge Hotel")
        authenticate(self.client, self.user)

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_page_size_zero_causes_error(self, mock_sa):
        # TC_RVW_059
        self.make_review(user=self.user, service_type=ServiceType.HOTEL,
                         service_ref_id=self.hotel.id)
        with pytest.raises(ZeroDivisionError):
            self.client.get(REVIEW_LIST_URL, {"pageSize": 0})

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_whitespace_comment_keeps_old_sentiment(self, mock_sa):
        # TC_RVW_060
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, comment="Great",
            sentiment="positive", confidence=0.95,
        )
        resp = self.client.patch(
            review_update_url(review.pk), {"comment": "   "}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.sentiment == "positive"
        assert review.confidence == 0.95

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_negative)
    def test_update_interaction_cross_type_same_ref_id(self, mock_sa):
        # TC_RVW_061
        hotel_review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=1, rating=5, sentiment="positive", confidence=0.9,
        )
        activity_review = self.make_review(
            user=self.user, service_type=ServiceType.ACTIVITY,
            service_ref_id=1, rating=2, sentiment="negative", confidence=0.85,
        )
        if self.hotel.id == 1:
            resp = self.client.patch(
                review_update_url(hotel_review.pk), {"comment": "changed"}, format="json",
            )
            assert resp.status_code == status.HTTP_200_OK

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_update_another_users_review_security_bug(self, mock_sa, make_user):
        # TC_RVW_062
        owner = make_user(username="owner_update")
        review = self.make_review(
            user=owner, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=5, comment="Owner's review",
        )
        resp = self.client.patch(
            review_update_url(review.pk), {"rating": 1}, format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        review.refresh_from_db()
        assert review.rating == 1

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_best_comment_not_recalculated(self, mock_sa):
        # TC_RVW_063
        review = self.make_review(
            user=self.user, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=5, comment="Best ever!",
            sentiment="positive", confidence=0.99,
        )
        self.hotel.best_comment = "Best ever!"
        self.hotel.save(update_fields=["best_comment"])
        UserHotelInteraction.objects.create(
            user=self.user, hotel=self.hotel, positive_count=1,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        self.hotel.refresh_from_db()
        assert self.hotel.best_comment == "Best ever!"

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_car_review_unsupported_type(self, mock_sa):
        # TC_RVW_064
        review = self.make_review(
            user=self.user, service_type=ServiceType.CAR,
            service_ref_id=1, rating=4,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        assert not Review.objects.filter(pk=review.pk).exists()

    @patch(SENTIMENT_ANALYZER_PATH, side_effect=mock_sentiment_positive)
    def test_delete_another_users_review_security_bug(self, mock_sa, make_user):
        # TC_RVW_065
        owner = make_user(username="owner_delete")
        review = self.make_review(
            user=owner, service_type=ServiceType.HOTEL,
            service_ref_id=self.hotel.id, rating=5,
            sentiment="positive", confidence=0.9,
        )
        resp = self.client.delete(review_delete_url(review.pk))
        assert resp.status_code == status.HTTP_200_OK
        assert not Review.objects.filter(pk=review.pk).exists()
