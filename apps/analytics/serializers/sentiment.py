from rest_framework import serializers

from apps.analytics.models.sentiment import ReviewSentimentAnalysis


class ReviewSentimentAnalysisSerializer(serializers.ModelSerializer):
    sentiment_display = serializers.CharField(
        source="get_sentiment_display",
        read_only=True,
    )
    action_status_display = serializers.CharField(
        source="get_action_status_display",
        read_only=True,
    )
    listing_id = serializers.IntegerField(
        source="review.booking.listing_id",
        read_only=True,
    )
    review_rating = serializers.IntegerField(
        source="review.rating",
        read_only=True,
    )

    class Meta:
        model = ReviewSentimentAnalysis
        fields = (
            "id",
            "review",
            "listing_id",
            "review_rating",
            "sentiment",
            "sentiment_display",
            "provider_used",
            "generated_response",
            "action_status",
            "action_status_display",
            "created_at",
        )
        read_only_fields = fields
