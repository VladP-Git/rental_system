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
from apps.listings.models.listing import Address, FederalState, Listing, PropertyType

User = get_user_model()


class ReviewsAndAnalyticsAPITests(APITestCase):
    def setUp(self):
        self.landlord = User.objects.create_user(
            email="landlord@example.de", name="Host", password="StrongPassword2026!"
        )
        self.tenant = User.objects.create_user(
            email="tenant@example.de", name="Tenant", password="StrongPassword2026!"
        )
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
    def test_create_soft_delete_and_recreate_review_with_ai_analysis(self, mock_providers):
        mock_providers.return_value = []  # Используем rule-based fallback без внешних HTTP-запросов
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

        # Проверяем, что создалась запись ИИ-анализа
        analysis = ReviewSentimentAnalysis.objects.get(review_id=review_id)
        self.assertEqual(analysis.sentiment, SentimentLabel.POSITIVE)

        # Мягкое удаление отзыва
        detail_url = reverse("reviews:review-detail", kwargs={"pk": review_id})
        res_delete = self.client.delete(detail_url)
        self.assertEqual(res_delete.status_code, status.HTTP_204_NO_CONTENT)

        # Повторное создание отзыва на то же бронирование после мягкого удаления
        with self.captureOnCommitCallbacks(execute=True):
            res_recreate = self.client.post(
                self.reviews_url,
                {
                    "booking": self.completed_booking.pk,
                    "rating": 2,
                    "comment": "Leider gab es Probleme mit der Heizung.",
                },
                format="json",
            )
        self.assertEqual(res_recreate.status_code, status.HTTP_201_CREATED)
