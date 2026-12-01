from django.urls import include, path

urlpatterns = [
    path("bookings/", include("apps.bookings.urls")),
]
