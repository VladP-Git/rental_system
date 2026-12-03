from rest_framework import status
from rest_framework.response import Response

from apps.reviews.exceptions import (
    ReviewError,
    ReviewPermissionError,
    ReviewValidationError,
)


class ReviewExceptionHandlerMixin:
    @staticmethod
    def handle_review_error(exc: ReviewError) -> Response:
        detail = {"detail": str(exc)}
        if isinstance(exc, ReviewPermissionError):
            return Response(detail, status=status.HTTP_403_FORBIDDEN)
        if isinstance(exc, ReviewValidationError):
            return Response(detail, status=status.HTTP_400_BAD_REQUEST)
        return Response(detail, status=status.HTTP_400_BAD_REQUEST)
