from django.utils.translation import gettext_lazy as _


class ReviewError(Exception):
    default_message = _("Review operation failed.")

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class ReviewPermissionError(ReviewError):
    default_message = _("You do not have permission to perform this action on the review.")


class ReviewValidationError(ReviewError):
    default_message = _("Review validation failed.")
