from django.urls import include, path

urlpatterns = [
    path("auth/", include("apps.accounts.urls")),
    path("bookings/", include("apps.bookings.urls")),
]
