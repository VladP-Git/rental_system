from rest_framework import serializers

from apps.listings.models.listing import (
    Address,
    Listing,
    ListingViewHistory,
)


class AddressSerializer(serializers.ModelSerializer):
    federal_state_display = serializers.CharField(
        source="get_federal_state_display",
        read_only=True,
    )

    class Meta:
        model = Address
        fields = (
            "id",
            "federal_state",
            "federal_state_display",
            "city",
            "district",
            "postal_code",
            "street",
            "house_number",
            "apartment_number",
        )
        read_only_fields = ("id", "federal_state_display")


class ListingListSerializer(serializers.ModelSerializer):
    address = AddressSerializer(read_only=True)
    landlord_name = serializers.CharField(source="landlord.name", read_only=True)
    property_type_display = serializers.CharField(
        source="get_property_type_display",
        read_only=True,
    )
    views_count = serializers.IntegerField(read_only=True, default=0)
    reviews_count = serializers.IntegerField(read_only=True, default=0)
    average_rating = serializers.FloatField(read_only=True, default=None)

    class Meta:
        model = Listing
        fields = (
            "id",
            "landlord",
            "landlord_name",
            "address",
            "title",
            "description",
            "price",
            "rooms_count",
            "max_guests",
            "property_type",
            "property_type_display",
            "is_active",
            "views_count",
            "reviews_count",
            "average_rating",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ListingWriteSerializer(serializers.ModelSerializer):
    address = AddressSerializer(help_text="Property address details in Germany.")

    class Meta:
        model = Listing
        fields = (
            "address",
            "title",
            "description",
            "price",
            "rooms_count",
            "max_guests",
            "property_type",
        )
        extra_kwargs = {
            "title": {"help_text": "Short attractive headline (5–200 characters)."},
            "description": {"help_text": "Detailed property description (20–5000 characters)."},
            "price": {"help_text": "Nightly rate in EUR (0.01 – 100000.00)."},
            "rooms_count": {"help_text": "Number of rooms (1–9)."},
            "max_guests": {"help_text": "Maximum allowed guests (1–20)."},
            "property_type": {"help_text": "Category: APARTMENT, HOUSE, STUDIO, ROOM, or TOWNHOUSE."},
        }


class PopularSearchQuerySerializer(serializers.Serializer):
    normalized_query = serializers.CharField(
        read_only=True,
        help_text="Normalized search phrase or canonical filter string.",
    )
    filters = serializers.DictField(
        read_only=True,
        help_text="Dictionary of search filters applied in the query.",
    )
    search_count = serializers.IntegerField(
        read_only=True,
        help_text="Total number of times this search was performed.",
    )


class ListingViewHistorySerializer(serializers.ModelSerializer):
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    listing_city = serializers.CharField(source="listing.address.city", read_only=True)
    listing_price = serializers.DecimalField(
        source="listing.price",
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = ListingViewHistory
        fields = (
            "id",
            "listing",
            "listing_title",
            "listing_city",
            "listing_price",
            "viewed_at",
        )
        read_only_fields = fields
