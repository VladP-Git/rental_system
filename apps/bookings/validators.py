from datetime import date

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.constants import MAX_BOOKING_HORIZON_DAYS, MAX_BOOKING_HORIZON_DELTA


def validate_booking_dates_and_guests(
    *,
    check_in: date,
    check_out: date,
    guests_count: int | None = None,
    max_guests: int | None = None,
    check_future: bool = True,
) -> None:
    errors: dict[str, list[str]] = {}

    if check_out <= check_in:
        errors.setdefault("check_out", []).append(
            _("Check-out date must be later than check-in date.")
        )

    if check_future:
        today = timezone.localdate()
        if check_in < today:
            errors.setdefault("check_in", []).append(
                _("Check-in date cannot be in the past.")
            )
        if check_in > today + MAX_BOOKING_HORIZON_DELTA:
            errors.setdefault("check_in", []).append(
                _("Booking cannot be made more than %(days)s days in advance.")
                % {"days": MAX_BOOKING_HORIZON_DAYS}
            )

    if guests_count is not None and max_guests is not None and guests_count > max_guests:
        errors.setdefault("guests_count", []).append(
            _("Number of guests exceeds the maximum allowed for this listing (%(max_guests)s).")
            % {"max_guests": max_guests}
        )

    if errors:
        raise ValidationError(errors)
