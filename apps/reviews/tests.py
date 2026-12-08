from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.analytics.models.sentiment import ReviewSentimentAnalysis, SentimentLabel
from apps.bookings.models.booking import Booking, BookingStatus
from apps.core.constants import REVIEW_WINDOW_DELTA
from apps.listings.models.listing import Address, FederalState, Listing, PropertyType

User = get_user_model()


class ReviewsAndAnalyticsAPITests(APITestCase):
    def setUp(self):
        self.landlord = User.objects.create_user(
            email="landlord@example.de", name="Host", password="StrongPassword2026!"
        )
        self.tenant = User.objects.create_user(email="tenant@example.de", name="Tenant", password="StrongPassword2026!")
        address = Address.objects.create(
            federal_state=FederalState.SACHSEN_ANHALT,
            city="Magdeburg",
            postal_code="39104",
            street="Breiter Weg",
            house_number="1",
        )
        listing = Listing.objects.create(
            landlord=self.landlord,
            address=address,
            title="Magdeburg Studio",
            description="Zentrales Studio.",
            price=Decimal("70.00"),
            rooms_count=1,
            max_guests=2,
            property_type=PropertyType.STUDIO,
            is_active=True,
        )
        today = timezone.localdate()
        self.completed_booking = Booking.objects.create(
            listing=listing,
            tenant=self.tenant,
            check_in=today - timedelta(days=5),
            check_out=today - timedelta(days=2),
            guests_count=1,
            price_per_night=listing.price,
            status=BookingStatus.COMPLETED,
        )
        self.reviews_url = reverse("reviews:review-list")

    @patch("apps.analytics.services.sentiment_service.SentimentAnalysisService._build_providers")
    def test_create_edit_reanalyze_soft_delete_and_recreate_review(self, mock_providers):
        mock_providers.return_value = []  # Use deterministic rule-based fallback
        self.client.force_authenticate(user=self.tenant)

        with self.captureOnCommitCallbacks(execute=True):
            res_create = self.client.post(
                self.reviews_url,
                {
                    "booking": self.completed_booking.pk,
                    "rating": 5,
                    "comment": "Alles war super sauber und bequem!",
                },
                format="json",
            )
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        review_id = res_create.data["id"]

        analysis = ReviewSentimentAnalysis.objects.get(review_id=review_id)
        self.assertEqual(analysis.sentiment, SentimentLabel.POSITIVE)

        # Edit review within 30-day window -> sentiment must be recalculated
        detail_url = reverse("reviews:review-detail", kwargs={"pk": review_id})
        with self.captureOnCommitCallbacks(execute=True):
            res_edit = self.client.patch(
                detail_url,
                {"rating": 1, "comment": "Nach genauerer Betrachtung war vieles defekt."},
                format="json",
            )
        self.assertEqual(res_edit.status_code, status.HTTP_200_OK)
        analysis.refresh_from_db()
        self.assertEqual(analysis.sentiment, SentimentLabel.NEGATIVE)

        # Editing after 30-day window expires must be rejected
        expired_checkout = timezone.localdate() - REVIEW_WINDOW_DELTA - timedelta(days=1)
        self.completed_booking.check_in = expired_checkout - timedelta(days=3)
        self.completed_booking.check_out = expired_checkout
        self.completed_booking.save(update_fields=["check_in", "check_out", "updated_at"])

        res_edit_expired = self.client.patch(
            detail_url,
            {"rating": 4},
            format="json",
        )
        self.assertEqual(res_edit_expired.status_code, status.HTTP_400_BAD_REQUEST)

        # Soft-delete review and recreate within valid window
        self.completed_booking.check_in = timezone.localdate() - timedelta(days=5)
        self.completed_booking.check_out = timezone.localdate() - timedelta(days=2)
        self.completed_booking.save(update_fields=["check_in", "check_out", "updated_at"])

        res_delete = self.client.delete(detail_url)
        self.assertEqual(res_delete.status_code, status.HTTP_204_NO_CONTENT)

        with self.captureOnCommitCallbacks(execute=True):
            res_recreate = self.client.post(
                self.reviews_url,
                {
                    "booking": self.completed_booking.pk,
                    "rating": 4,
                    "comment": "Alles in allem ein guter Aufenthalt.",
                },
                format="json",
            )
        self.assertEqual(res_recreate.status_code, status.HTTP_201_CREATED)
