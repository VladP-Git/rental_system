from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.accounts.models.user import User
from apps.core.admin import SoftDeleteAdminMixin
from apps.listings.models.listing import Listing


@admin.register(User)
class UserAdmin(SoftDeleteAdminMixin, BaseUserAdmin):
    list_display = (
        "id",
        "email",
        "name",
        "get_roles",
        "is_active",
        "is_staff",
        "is_deleted_flag",
        "date_joined",
    )
    list_filter = ("is_active", "is_staff", "groups", "deleted_at")
    search_fields = ("email", "name")
    ordering = ("-date_joined",)
    readonly_fields = ("date_joined", "last_login", "created_at", "updated_at", "deleted_at")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Personal info"), {"fields": ("name",)}),
        (
            _("Permissions"),
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (
            _("Important dates"),
            {"fields": ("last_login", "date_joined", "created_at", "updated_at", "deleted_at")},
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "name", "password1", "password2", "groups"),
            },
        ),
    )

    def delete_queryset(self, request, queryset):
        user_ids = list(queryset.values_list("id", flat=True))
        super().delete_queryset(request, queryset)
        if user_ids:
            Listing.all_objects.filter(landlord_id__in=user_ids, is_active=True).update(
                is_active=False,
                updated_at=timezone.now(),
            )

    @admin.display(description=_("Roles"))
    def get_roles(self, obj) -> str:
        return ", ".join(obj.groups.values_list("name", flat=True)) or "-"
