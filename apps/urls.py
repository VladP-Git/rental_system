from django.urls import include, path

urlpatterns = [
    path("auth/", include("apps.accounts.urls")),
    path("listings/", include("apps.listings.urls")),
    path("bookings/", include("apps.bookings.urls")),
    path("reviews/", include("apps.reviews.urls")),
    path("analytics/", include("apps.analytics.urls")),
]
