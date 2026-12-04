import logging

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.bookings.models.booking import Booking, BookingStatus
from apps.core.constants import REVIEW_SUBMISSION_WINDOW_DAYS, REVIEW_WINDOW_DELTA
from apps.reviews.exceptions import (
    ReviewError,
    ReviewPermissionError,
    ReviewValidationError,
)
from apps.reviews.models.review import Review
from apps.reviews.repositories.review_repository import ReviewRepository
from apps.analytics.tasks import process_review_sentiment_task


logger = logging.getLogger("apps.reviews")


class ReviewService:
    @staticmethod
    @transaction.atomic
    def create_review(
        *,
        author,
        booking_id: int,
        rating: int,
        comment: str,
    ) -> Review:
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related("listing", "tenant")
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist as exc:
            raise ReviewError(_("Booking not found.")) from exc

        if booking.tenant_id != author.id:
            raise ReviewPermissionError(
                _("Only the tenant who completed the booking can leave a review.")
            )

        if booking.status != BookingStatus.COMPLETED:
            raise ReviewValidationError(
                _("A review can only be submitted after the stay is completed.")
            )

        today = timezone.localdate()
        if today > booking.check_out + REVIEW_WINDOW_DELTA:
            raise ReviewValidationError(
                _(
                    "The review submission period (%(days)s days) for this booking has expired."
                )
                % {"days": REVIEW_SUBMISSION_WINDOW_DAYS}
            )

        if ReviewRepository.has_active_review(booking):
            raise ReviewValidationError(
                _("An active review already exists for this booking.")
            )

        review = ReviewRepository.create_review(
            booking=booking,
            rating=rating,
            comment=comment,
        )

        def _post_create_hooks():
            logger.info(
                "Review #%s created by user #%s for booking #%s (rating: %s)",
                review.pk,
                author.id,
                booking.pk,
                rating,
            )
            process_review_sentiment_task.enqueue(review.pk)

        transaction.on_commit(_post_create_hooks)
        return review

    @staticmethod
    @transaction.atomic
    def update_review(
        *,
        review_id: int,
        author,
        rating: int | None = None,
        comment: str | None = None,
    ) -> Review:
        try:
            review = (
                Review.objects.select_for_update()
                .select_related("booking")
                .get(pk=review_id)
            )
        except Review.DoesNotExist as exc:
            raise ReviewError(_("Review not found.")) from exc

        if review.booking.tenant_id != author.id:
            raise ReviewPermissionError(_("You can only edit your own reviews."))

        today = timezone.localdate()
        if today > review.booking.check_out + REVIEW_WINDOW_DELTA:
            raise ReviewValidationError(
                _(
                    "The review editing period (%(days)s days) for this booking has expired."
                )
                % {"days": REVIEW_SUBMISSION_WINDOW_DAYS}
            )

        update_fields = ["updated_at"]
        if rating is not None:
            review.rating = rating
            update_fields.append("rating")
        if comment is not None:
            review.comment = comment.strip()
            update_fields.append("comment")

        review.full_clean()
        review.save(update_fields=update_fields)

        def _post_update_hooks():
            logger.info("Review #%s updated by user #%s", review.pk, author.id)
            process_review_sentiment_task.enqueue(review.pk)

        transaction.on_commit(_post_update_hooks)
        return ReviewRepository.with_related().get(pk=review.pk)

    @staticmethod
    @transaction.atomic
    def delete_review(*, review_id: int, actor) -> None:
        try:
            review = (
                Review.objects.select_for_update()
                .select_related("booking")
                .get(pk=review_id)
            )
        except Review.DoesNotExist as exc:
            raise ReviewError(_("Review not found.")) from exc

        is_author = review.booking.tenant_id == actor.id
        if not (is_author or actor.is_staff):
            raise ReviewPermissionError(_("You can only delete your own reviews."))

        review.delete()
        transaction.on_commit(
            lambda: logger.info("Review #%s soft-deleted by user #%s", review_id, actor.id)
        )
