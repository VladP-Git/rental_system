from django.db.models import QuerySet

from apps.bookings.models.booking import Booking
from apps.reviews.models.review import Review


class ReviewRepository:
    @staticmethod
    def with_related(queryset: QuerySet[Review] | None = None) -> QuerySet[Review]:
        base_qs = queryset if queryset is not None else Review.objects.all()
        return base_qs.select_related(
            "booking",
            "booking__tenant",
            "booking__listing",
            "booking__listing__address",
        )

    @classmethod
    def get_public_reviews(cls, listing_id: int | None = None) -> QuerySet[Review]:
        qs = cls.with_related(Review.objects.filter(booking__listing__is_active=True))
        if listing_id is not None:
            qs = qs.filter(booking__listing_id=listing_id)
        return qs.order_by("-created_at")

    @classmethod
    def get_user_reviews(cls, user) -> QuerySet[Review]:
        return cls.with_related(
            Review.objects.filter(booking__tenant=user)
        ).order_by("-created_at")

    @staticmethod
    def has_active_review(booking: Booking, exclude_pk: int | None = None) -> bool:
        qs = Review.objects.filter(booking=booking)
        if exclude_pk is not None:
            qs = qs.exclude(pk=exclude_pk)
        return qs.exists()

    @classmethod
    def create_review(cls, *, booking: Booking, rating: int, comment: str) -> Review:
        review = Review(
            booking=booking,
            rating=rating,
            comment=comment.strip(),
        )
        review.full_clean()
        review.save()
        return cls.with_related().get(pk=review.pk)
