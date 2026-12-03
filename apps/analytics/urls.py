from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.analytics.views import ReviewSentimentViewSet

app_name = "analytics"

router = DefaultRouter()
router.register(r"sentiments", ReviewSentimentViewSet, basename="sentiment")

urlpatterns = [
    path("", include(router.urls)),
]
