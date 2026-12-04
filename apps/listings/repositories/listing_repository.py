from datetime import timedelta

from django.db import transaction
from django.db.models import Avg, Count, OuterRef, QuerySet, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.constants import ANALYTICS_DEDUPLICATION_MINUTES
from apps.listings.models.listing import (
    Address,
    Listing,
    ListingViewHistory,
    SearchQueryHistory,
)
from apps.reviews.models.review import Review


class ListingRepository:
    @staticmethod
    def get_annotated_listings(queryset: QuerySet[Listing] | None = None) -> QuerySet[Listing]:
        """
        Returns listings with loaded relationships and aggregates (views, review count, average rating)
        calculated via subqueries, without row duplication resulting from JOIN operations.
        """
        base_qs = queryset if queryset is not None else Listing.objects.all()

        views_subquery = (
            ListingViewHistory.objects.filter(listing_id=OuterRef("pk"))
            .values("listing_id")
            .annotate(cnt=Count("id"))
            .values("cnt")[:1]
        )

        reviews_count_subquery = (
            Review.objects.filter(booking__listing_id=OuterRef("pk"))
            .values("booking__listing_id")
            .annotate(cnt=Count("id"))
            .values("cnt")[:1]
        )

        avg_rating_subquery = (
            Review.objects.filter(booking__listing_id=OuterRef("pk"))
            .values("booking__listing_id")
            .annotate(avg_val=Avg("rating"))
            .values("avg_val")[:1]
        )

        return base_qs.select_related("address", "landlord").annotate(
            views_count=Coalesce(Subquery(views_subquery), Value(0)),
            reviews_count=Coalesce(Subquery(reviews_count_subquery), Value(0)),
            average_rating=Subquery(avg_rating_subquery),
        )

    @classmethod
    def get_public_listings(cls) -> QuerySet[Listing]:
        return cls.get_annotated_listings(Listing.objects.filter(is_active=True))

    @classmethod
    def get_landlord_listings(cls, landlord) -> QuerySet[Listing]:
        return cls.get_annotated_listings(
            Listing.objects.filter(landlord=landlord)
        ).order_by("-created_at")

    @staticmethod
    @transaction.atomic
    def create_listing(*, landlord, address_data: dict, listing_data: dict) -> Listing:
        address, _ = Address.objects.get_or_create(
            postal_code=address_data["postal_code"],
            city=address_data["city"].strip(),
            street=address_data["street"].strip(),
            house_number=address_data["house_number"].strip(),
            apartment_number=address_data.get("apartment_number", "").strip(),
            defaults={
                "federal_state": address_data["federal_state"],
                "district": address_data.get("district", "").strip(),
            },
        )
        listing = Listing.objects.create(
            landlord=landlord,
            address=address,
            **listing_data,
        )
        return ListingRepository.get_annotated_listings().get(pk=listing.pk)

    @staticmethod
    @transaction.atomic
    def update_listing(*, listing: Listing, address_data: dict | None, listing_data: dict) -> Listing:
        if address_data:
            merged_address = {
                "federal_state": address_data.get("federal_state", listing.address.federal_state),
                "city": address_data.get("city", listing.address.city).strip(),
                "district": address_data.get("district", listing.address.district).strip(),
                "postal_code": address_data.get("postal_code", listing.address.postal_code).strip(),
                "street": address_data.get("street", listing.address.street).strip(),
                "house_number": address_data.get("house_number", listing.address.house_number).strip(),
                "apartment_number": address_data.get(
                    "apartment_number", listing.address.apartment_number
                ).strip(),
            }
            new_address, _ = Address.objects.get_or_create(
                postal_code=merged_address["postal_code"],
                city=merged_address["city"],
                street=merged_address["street"],
                house_number=merged_address["house_number"],
                apartment_number=merged_address["apartment_number"],
                defaults={
                    "federal_state": merged_address["federal_state"],
                    "district": merged_address["district"],
                },
            )
            if new_address.federal_state != merged_address["federal_state"] or (
                merged_address["district"] and new_address.district != merged_address["district"]
            ):
                new_address.federal_state = merged_address["federal_state"]
                new_address.district = merged_address["district"]
                new_address.full_clean()
                new_address.save()

            listing.address = new_address

        for field, value in listing_data.items():
            setattr(listing, field, value)
        listing.full_clean()
        listing.save()
        return ListingRepository.get_annotated_listings().get(pk=listing.pk)

    @staticmethod
    def record_view(*, listing: Listing, user) -> None:
        auth_user = user if (user and user.is_authenticated) else None
        cutoff = timezone.now() - timedelta(minutes=ANALYTICS_DEDUPLICATION_MINUTES)

        if auth_user and ListingViewHistory.objects.filter(
            listing=listing,
            user=auth_user,
            viewed_at__gte=cutoff,
        ).exists():
            return

        ListingViewHistory.objects.create(
            listing=listing,
            user=auth_user,
        )

    @staticmethod
    def record_search_query(*, raw_query: str, user) -> None:
        cleaned = raw_query.strip()
        if not cleaned:
            return
        normalized = cleaned.lower()[:255]
        auth_user = user if (user and user.is_authenticated) else None
        cutoff = timezone.now() - timedelta(minutes=ANALYTICS_DEDUPLICATION_MINUTES)

        if auth_user and SearchQueryHistory.objects.filter(
            user=auth_user,
            normalized_query=normalized,
            created_at__gte=cutoff,
        ).exists():
            return

        SearchQueryHistory.objects.create(
            user=auth_user,
            raw_query=cleaned[:255],
            normalized_query=normalized,
        )

    @staticmethod
    def get_popular_search_queries(limit: int = 10) -> list[dict]:
        return list(
            SearchQueryHistory.objects.values("normalized_query")
            .annotate(search_count=Count("id"))
            .order_by("-search_count", "normalized_query")[:limit]
        )

    @staticmethod
    def get_user_view_history(user, limit: int = 20) -> QuerySet[ListingViewHistory]:
        return (
            ListingViewHistory.objects.filter(user=user)
            .select_related("listing", "listing__address")
            .order_by("-viewed_at")[:limit]
        )
