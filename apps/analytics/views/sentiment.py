from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.analytics.models.sentiment import ReviewSentimentAnalysis
from apps.analytics.serializers import ReviewSentimentAnalysisSerializer


class ReviewSentimentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """
    Read-only access to AI sentiment analysis results:
    - Staff users see all analyses.
    - Landlords see analyses for reviews on their own listings.
    - Tenants see analyses for reviews they authored.
    """

    serializer_class = ReviewSentimentAnalysisSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ("sentiment", "action_status")
    ordering_fields = ("created_at", "sentiment")
    ordering = ("-created_at",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ReviewSentimentAnalysis.objects.none()

        base_qs = ReviewSentimentAnalysis.objects.select_related(
            "review",
            "review__booking",
            "review__booking__listing",
        )
        user = self.request.user
        if user.is_staff:
            return base_qs

        return base_qs.filter(
            Q(review__booking__listing__landlord=user)
            | Q(review__booking__tenant=user)
        )
