from django.utils.translation import gettext_lazy as _
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.constants import UserRole


class IsLandlordOrReadOnly(BasePermission):
    """
    Allows all users to read, but restricts the creation of listings to authenticated users in the Landlord group.
    """

    message = _("Only users with the Landlord role can create listings.")

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True

        user = request.user
        if not user or not user.is_authenticated:
            return False

        return user.groups.filter(name=UserRole.LANDLORD).exists()


class IsListingOwnerOrReadOnly(BasePermission):
    """
    Allows only the owner of an ad to modify or delete it.
    """

    message = _("You can only modify or delete your own listings.")

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in SAFE_METHODS:
            return True

        return obj.landlord_id == request.user.id
