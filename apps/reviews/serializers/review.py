from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.bookings.models.booking import Booking
from apps.core.constants import (
    MAX_RATING_VALUE,
    MAX_REVIEW_COMMENT_LENGTH,
    MIN_RATING_VALUE,
)
from apps.reviews.models.review import Review


class ReviewListSerializer(serializers.ModelSerializer):
    """
    Requires preloading of relationships via
    select_related("booking", "booking__tenant", "booking__listing") in QuerySet.
    """

    listing = serializers.IntegerField(source="booking.listing_id", read_only=True)
    listing_title = serializers.CharField(source="booking.listing.title", read_only=True)
    author = serializers.IntegerField(source="booking.tenant_id", read_only=True)
    author_name = serializers.CharField(source="booking.tenant.name", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "booking",
            "listing",
            "listing_title",
            "author",
            "author_name",
            "rating",
            "comment",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ReviewCreateSerializer(serializers.Serializer):
    booking = serializers.PrimaryKeyRelatedField(
        queryset=Booking.objects.all(),
        label=_("Booking"),
    )
    rating = serializers.IntegerField(
        min_value=MIN_RATING_VALUE,
        max_value=MAX_RATING_VALUE,
        label=_("Rating (1-5)"),
    )
    comment = serializers.CharField(
        min_length=5,
        max_length=MAX_REVIEW_COMMENT_LENGTH,
        label=_("Review text"),
    )


class ReviewUpdateSerializer(serializers.Serializer):
    rating = serializers.IntegerField(
        min_value=MIN_RATING_VALUE,
        max_value=MAX_RATING_VALUE,
        required=False,
        label=_("Rating (1-5)"),
    )
    comment = serializers.CharField(
        min_length=5,
        max_length=MAX_REVIEW_COMMENT_LENGTH,
        required=False,
        label=_("Review text"),
    )

    def validate(self, attrs: dict) -> dict:
        if not attrs:
            raise serializers.ValidationError(
                _("At least one field (rating or comment) must be provided.")
            )
        return attrs
