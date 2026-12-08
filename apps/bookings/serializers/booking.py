from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.bookings.models.booking import Booking
from apps.bookings.validators import validate_booking_dates_and_guests
from apps.core.constants import (
    MAX_GUESTS_COUNT,
    MIN_GUESTS_COUNT,
)
from apps.listings.models.listing import Listing


class BookingListSerializer(serializers.ModelSerializer):
    """
    Requires preloading of relationships via
    select_related("listing", "listing__address", "tenant") in QuerySet.
    """

    listing_title = serializers.CharField(source="listing.title", read_only=True)
    listing_city = serializers.CharField(source="listing.address.city", read_only=True)
    tenant_email = serializers.EmailField(source="tenant.email", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    nights_count = serializers.IntegerField(read_only=True)
    total_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id",
            "listing",
            "listing_title",
            "listing_city",
            "tenant",
            "tenant_email",
            "check_in",
            "check_out",
            "guests_count",
            "price_per_night",
            "nights_count",
            "total_price",
            "status",
            "status_display",
            "canceled_at",
            "canceled_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class BookingCreateSerializer(serializers.Serializer):
    listing = serializers.PrimaryKeyRelatedField(
        queryset=Listing.objects.filter(is_active=True),
        label=_("Listing"),
        help_text="ID of an active, moderator-approved listing.",
    )
    check_in = serializers.DateField(
        label=_("Check-in date"),
        help_text="Arrival date (YYYY-MM-DD, today or up to 360 days ahead).",
    )
    check_out = serializers.DateField(
        label=_("Check-out date"),
        help_text="Departure date (YYYY-MM-DD, strictly after check-in).",
    )
    guests_count = serializers.IntegerField(
        min_value=MIN_GUESTS_COUNT,
        max_value=MAX_GUESTS_COUNT,
        default=1,
        label=_("Guests count"),
        help_text="Number of guests (must not exceed listing max_guests).",
    )

    def validate(self, attrs: dict) -> dict:
        listing = attrs["listing"]

        try:
            validate_booking_dates_and_guests(
                check_in=attrs["check_in"],
                check_out=attrs["check_out"],
                guests_count=attrs["guests_count"],
                max_guests=listing.max_guests,
                check_future=True,
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)

        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and getattr(user, "is_authenticated", False) and listing.landlord_id == user.id:
            raise serializers.ValidationError({"listing": _("Landlord cannot book their own listing.")})

        return attrs


class BookingStatusActionSerializer(serializers.Serializer):
    """
    An empty serializer for Swagger/OpenAPI documentation of status-change endpoints
    (confirm, reject, cancel, complete) that do not require a request body.
    """

    status = serializers.IntegerField(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    canceled_at = serializers.DateTimeField(read_only=True)
