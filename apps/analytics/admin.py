from django.contrib import admin

from apps.analytics.models.sentiment import ReviewSentimentAnalysis


@admin.register(ReviewSentimentAnalysis)
class ReviewSentimentAnalysisAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "review",
        "sentiment",
        "provider_used",
        "action_status",
        "created_at",
    )
    list_select_related = ("review",)
    list_filter = ("sentiment", "action_status", "provider_used")
    search_fields = ("generated_response", "error_details")
    readonly_fields = ("created_at", "updated_at")
