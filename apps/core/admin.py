from django.contrib import admin
from django.utils.translation import gettext_lazy as _


class SoftDeleteAdminMixin(admin.ModelAdmin):
    """
    Displays all records (including soft-deleted ones) and adds an action
    for their bulk restoration in the web admin interface.
    """

    actions = ["restore_selected"]

    def get_queryset(self, request):
        return self.model.all_objects.get_queryset()

    @admin.display(boolean=True, description=_("Is deleted"))
    def is_deleted_flag(self, obj) -> bool:
        return obj.is_deleted

    @admin.action(description=_("Restore selected soft-deleted items"))
    def restore_selected(self, request, queryset):
        for obj in queryset:
            obj.restore()
            self.log_change(request, obj, "Restored soft-deleted item")
