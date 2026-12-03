from django.contrib import admin

from apps.core.admin import SoftDeleteAdminMixin
from apps.reviews.models.review import Review


@admin.register(Review)
class ReviewAdmin(SoftDeleteAdminMixin):
    list_display = (
        "id",
        "booking",
        "rating",
        "short_comment",
        "is_deleted_flag",
        "created_at",
    )
    list_select_related = ("booking", "booking__listing", "booking__tenant")
    list_filter = ("rating", "deleted_at")
    search_fields = ("comment", "booking__listing__title", "booking__tenant__email")
    readonly_fields = ("created_at", "updated_at", "deleted_at")

    @admin.display(description="Comment")
    def short_comment(self, obj) -> str:
        return obj.comment[:60] + ("..." if len(obj.comment) > 60 else "")
