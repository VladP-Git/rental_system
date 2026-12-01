from rest_framework import status
from rest_framework.response import Response

from apps.bookings.exceptions import (
    BookingDateOverlapError,
    BookingError,
    BookingPermissionError,
    BookingStatusTransitionError,
)


class BookingExceptionHandlerMixin:
    """
    Converts BookingService domain exceptions into corresponding DRF HTTP statuses.
    """

    @staticmethod
    def handle_booking_error(exc: BookingError) -> Response:
        detail = {"detail": str(exc)}
        if isinstance(exc, BookingDateOverlapError):
            return Response(detail, status=status.HTTP_409_CONFLICT)
        if isinstance(exc, BookingPermissionError):
            return Response(detail, status=status.HTTP_403_FORBIDDEN)
        if isinstance(exc, BookingStatusTransitionError):
            return Response(detail, status=status.HTTP_400_BAD_REQUEST)
        return Response(detail, status=status.HTTP_400_BAD_REQUEST)
