from django.core.exceptions import ValidationError
from django.core.validators import (
    MaxLengthValidator,
    MaxValueValidator,
    MinLengthValidator,
    MinValueValidator,
)
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.bookings.models.booking import Booking, BookingStatus
from apps.core.constants import (
    MAX_RATING_VALUE,
    MAX_REVIEW_COMMENT_LENGTH,
    MIN_RATING_VALUE,
    REVIEW_SUBMISSION_WINDOW_DAYS,
    REVIEW_WINDOW_DELTA,
)
from apps.core.models import SoftDeleteModel


class Review(SoftDeleteModel):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT,
        related_name="reviews",
        verbose_name=_("Booking"),
    )
    rating = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(MIN_RATING_VALUE),
            MaxValueValidator(MAX_RATING_VALUE),
        ],
        verbose_name=_("Rating (1-5)"),
    )
    comment = models.TextField(
        validators=[
            MinLengthValidator(5),
            MaxLengthValidator(MAX_REVIEW_COMMENT_LENGTH),
        ],
        verbose_name=_("Review text"),
    )

    class Meta:
        db_table = "reviews_reviews"
        verbose_name = _("Review")
        verbose_name_plural = _("Reviews")
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "deleted_at"],
                name="uq_active_review_per_booking",
            ),
        ]
        indexes = [
            models.Index(fields=["deleted_at", "-created_at"], name="idx_rev_active_created"),
        ]

    def clean(self) -> None:
        super().clean()
        if not self.booking_id:
            return

        if Review.objects.filter(booking_id=self.booking_id).exclude(pk=self.pk).exists():
            raise ValidationError({"booking": _("An active review already exists for this booking.")})

        if self.booking.status != BookingStatus.COMPLETED:
            raise ValidationError({"booking": _("A review can only be submitted after the stay is completed.")})

        today = timezone.localdate()
        if today > self.booking.check_out + REVIEW_WINDOW_DELTA:
            raise ValidationError(
                {
                    "booking": _(
                        "The review submission period (%(days)s days) for this booking has expired."
                    )
                    % {"days": REVIEW_SUBMISSION_WINDOW_DAYS}
                }
            )

    def __str__(self) -> str:
        return f"Review #{self.pk} for booking #{self.booking_id} (rating: {self.rating})"
