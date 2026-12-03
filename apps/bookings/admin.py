from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from apps.bookings.models.booking import Booking
from apps.core.admin import SoftDeleteAdminMixin


@admin.register(Booking)
class BookingAdmin(SoftDeleteAdminMixin):
    list_display = (
        "id",
        "listing",
        "tenant",
        "check_in",
        "check_out",
        "guests_count",
        "price_per_night",
        "total_price_display",
        "status",
        "canceled_at",
        "is_deleted_flag",
    )
    list_select_related = ("listing", "tenant")
    list_filter = ("status", "check_in", "deleted_at")
    search_fields = ("listing__title", "tenant__email")
    readonly_fields = ("canceled_at", "created_at", "updated_at", "deleted_at")

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            # Protection of the locked-in nightly rate against being overwritten after a booking is created.
            base.append("price_per_night")
        return base

    @admin.display(description=_("Total price (EUR)"))
    def total_price_display(self, obj) -> str:
        return f"{obj.total_price} EUR"
