import logging

from django.tasks import task

from apps.analytics.services.sentiment_service import SentimentAnalysisService

logger = logging.getLogger("apps.analytics")


@task
def process_review_sentiment_task(review_id: int) -> None:
    try:
        SentimentAnalysisService.analyze_and_notify(review_id)
    except Exception:
        logger.exception("Background sentiment analysis failed for review #%s", review_id)
