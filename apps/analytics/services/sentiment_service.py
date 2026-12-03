import logging
from typing import Literal

from django.conf import settings
from django.core.mail import send_mail
from django.utils.translation import gettext_lazy as _
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from apps.analytics.models.sentiment import (
    AutoActionStatus,
    ReviewSentimentAnalysis,
    SentimentLabel,
)
from apps.reviews.models.review import Review

logger = logging.getLogger("apps.analytics")


class SentimentAnalysisSchema(BaseModel):
    sentiment: Literal["POSITIVE", "NEUTRAL", "NEGATIVE"] = Field(
        description="Overall emotional tone of the guest review."
    )
    response_text: str = Field(
        description="Polite customer support email body in the same language as the review."
    )


SYSTEM_PROMPT = """You are a senior customer support manager for a German residential rental platform.
Analyze the guest's review and rating (from 1 to 5):
1. Classify the sentiment strictly as POSITIVE, NEUTRAL, or NEGATIVE.
2. Write a polite, personalized email response to the guest in the SAME language as their review:
   - For POSITIVE reviews: thank the guest warmly for their stay and feedback.
   - For NEUTRAL reviews: thank the guest for their honest feedback and note that we continuously improve our service.
   - For NEGATIVE reviews: sincerely apologize for the inconvenience experienced during their stay and assure them that our quality team is reviewing the issue with the host.
Keep the response concise (3-5 sentences), natural, and without placeholder brackets."""


class SentimentAnalysisService:
    @staticmethod
    def _build_llm_chain():
        """
        Собирает цепочку LangChain со структурированным выводом и резервированием
        провайдеров (Gemini -> OpenAI). Возвращает None, если API-ключи не заданы.
        """
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                (
                    "human",
                    "Property: {listing_title} ({city})\n"
                    "Guest name: {guest_name}\n"
                    "Rating: {rating}/5\n"
                    "Review text: {comment}",
                ),
            ]
        )

        runnables = []
        provider_names = []

        if settings.GEMINI_API_KEY:
            primary_llm = ChatGoogleGenerativeAI(
                model=settings.PRIMARY_LLM_MODEL,
                google_api_key=settings.GEMINI_API_KEY,
                temperature=0.3,
                max_retries=1,
            ).with_structured_output(SentimentAnalysisSchema)
            runnables.append(prompt | primary_llm)
            provider_names.append(settings.PRIMARY_LLM_MODEL)

        if settings.OPENAI_API_KEY:
            fallback_llm = ChatOpenAI(
                model=settings.FALLBACK_LLM_MODEL,
                api_key=settings.OPENAI_API_KEY,
                temperature=0.3,
                max_retries=1,
            ).with_structured_output(SentimentAnalysisSchema)
            runnables.append(prompt | fallback_llm)
            provider_names.append(settings.FALLBACK_LLM_MODEL)

        if not runnables:
            return None, "rule-based-fallback"

        chain = runnables[0]
        if len(runnables) > 1:
            chain = chain.with_fallbacks(runnables[1:])

        return chain, " -> ".join(provider_names)

    @staticmethod
    def _fallback_rule_based(review: Review) -> SentimentAnalysisSchema:
        guest_name = review.booking.tenant.name
        if review.rating >= 4:
            return SentimentAnalysisSchema(
                sentiment=SentimentLabel.POSITIVE,
                response_text=(
                    f"Dear {guest_name}, thank you very much for your wonderful review "
                    f"and for choosing our platform for your stay in {review.booking.listing.address.city}. "
                    "We look forward to welcoming you again!"
                ),
            )
        if review.rating == 3:
            return SentimentAnalysisSchema(
                sentiment=SentimentLabel.NEUTRAL,
                response_text=(
                    f"Dear {guest_name}, thank you for sharing your feedback about your stay. "
                    "We appreciate your comments and will use them to improve our service."
                ),
            )
        return SentimentAnalysisSchema(
            sentiment=SentimentLabel.NEGATIVE,
            response_text=(
                f"Dear {guest_name}, we sincerely apologize that your recent stay did not meet your expectations. "
                "Our support team has forwarded your feedback to the property host for immediate review."
            ),
        )

    @classmethod
    def analyze_and_notify(cls, review_id: int) -> ReviewSentimentAnalysis:
        review = Review.objects.select_related(
            "booking",
            "booking__tenant",
            "booking__listing",
            "booking__listing__address",
        ).get(pk=review_id)

        chain, provider_label = cls._build_llm_chain()
        payload = {
            "listing_title": review.booking.listing.title,
            "city": review.booking.listing.address.city,
            "guest_name": review.booking.tenant.name,
            "rating": review.rating,
            "comment": review.comment,
        }

        if chain is not None:
            try:
                result: SentimentAnalysisSchema = chain.invoke(payload)
            except Exception as exc:
                logger.warning(
                    "LLM chain failed for review #%s (%s). Switching to rule-based fallback.",
                    review.pk,
                    exc,
                )
                result = cls._fallback_rule_based(review)
                provider_label = f"{provider_label} (fallback: rule-based)"
        else:
            result = cls._fallback_rule_based(review)

        analysis, _ = ReviewSentimentAnalysis.objects.update_or_create(
            review=review,
            defaults={
                "sentiment": result.sentiment,
                "provider_used": provider_label,
                "generated_response": result.response_text,
                "action_status": AutoActionStatus.PENDING,
                "error_details": "",
            },
        )

        cls._send_response_email(review=review, analysis=analysis)
        return analysis

    @staticmethod
    def _send_response_email(*, review: Review, analysis: ReviewSentimentAnalysis) -> None:
        recipient = review.booking.tenant.email
        subject_map = {
            SentimentLabel.POSITIVE: _("Thank you for your review!"),
            SentimentLabel.NEUTRAL: _("Thank you for your feedback"),
            SentimentLabel.NEGATIVE: _("We apologize for your experience — follow-up on your stay"),
        }
        subject = str(subject_map.get(analysis.sentiment, _("Thank you for your feedback")))

        try:
            send_mail(
                subject=subject,
                message=analysis.generated_response,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                fail_silently=False,
            )
            analysis.action_status = AutoActionStatus.EMAIL_SENT
            analysis.save(update_fields=["action_status", "updated_at"])
            logger.info(
                "Sentiment email (%s) sent to %s for review #%s",
                analysis.sentiment,
                recipient,
                review.pk,
            )
        except Exception as exc:
            analysis.action_status = AutoActionStatus.FAILED
            analysis.error_details = str(exc)
            analysis.save(update_fields=["action_status", "error_details", "updated_at"])
            logger.exception("Failed to send sentiment email for review #%s", review.pk)
