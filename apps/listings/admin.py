from django.contrib import admin

from apps.core.admin import SoftDeleteAdminMixin
from apps.listings.models.listing import (
    Address,
    Listing,
    ListingViewHistory,
    SearchQueryHistory,
)


@admin.register(Address)
class AddressAdmin(SoftDeleteAdminMixin):
    list_display = (
        "id",
        "postal_code",
        "city",
        "district",
        "street",
        "house_number",
        "apartment_number",
        "federal_state",
        "is_deleted_flag",
    )
    list_filter = ("federal_state", "city", "deleted_at")
    search_fields = ("city", "district", "postal_code", "street")
    readonly_fields = ("created_at", "updated_at", "deleted_at")


@admin.register(Listing)
class ListingAdmin(SoftDeleteAdminMixin):
    actions = ["restore_selected", "approve_listings"]
    list_display = (
        "id",
        "title",
        "landlord",
        "address",
        "price",
        "rooms_count",
        "max_guests",
        "property_type",
        "is_active",
        "is_deleted_flag",
        "created_at",
    )
    list_select_related = ("landlord", "address")
    list_filter = ("property_type", "is_active", "address__federal_state", "deleted_at")
    search_fields = ("title", "description", "address__city", "landlord__email")
    readonly_fields = ("created_at", "updated_at", "deleted_at")

    @admin.action(description="Approve selected listings (set Is active = True)")
    def approve_listings(self, request, queryset):
        for obj in queryset:
            obj.is_active = True
            obj.save(update_fields=["is_active", "updated_at"])
            self.log_change(request, obj, "Approved listing")


@admin.register(SearchQueryHistory)
class SearchQueryHistoryAdmin(admin.ModelAdmin):
    list_display = ("id", "normalized_query", "raw_query", "user", "created_at")
    list_select_related = ("user",)
    search_fields = ("normalized_query", "user__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ListingViewHistory)
class ListingViewHistoryAdmin(admin.ModelAdmin):
    list_display = ("id", "listing", "user", "viewed_at")
    list_select_related = ("listing", "user")
    search_fields = ("listing__title", "user__email")
    readonly_fields = ("viewed_at",)
