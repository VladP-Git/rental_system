from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.reviews.exceptions import ReviewError
from apps.reviews.models.review import Review
from apps.reviews.repositories.review_repository import ReviewRepository
from apps.reviews.serializers import (
    ReviewCreateSerializer,
    ReviewListSerializer,
    ReviewUpdateSerializer,
)
from apps.reviews.services.review_service import ReviewService
from apps.reviews.views.mixins import ReviewExceptionHandlerMixin


class ReviewViewSet(ReviewExceptionHandlerMixin, viewsets.ModelViewSet):
    """
    Review and rating endpoints:
    - GET /api/v1/reviews/ — list public reviews (optional filter: ?listing=<id>)
    - POST /api/v1/reviews/ — submit a review for a completed booking
    - GET /api/v1/reviews/{id}/ — retrieve review details
    - PATCH/PUT /api/v1/reviews/{id}/ — update own review
    - DELETE /api/v1/reviews/{id}/ — soft-delete own review
    - GET /api/v1/reviews/my/ — list reviews written by the current user
    """

    ordering_fields = ("rating", "created_at")
    ordering = ("-created_at",)

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()

        if self.action == "my_reviews":
            return ReviewRepository.get_user_reviews(self.request.user)

        if self.action in ("update", "partial_update", "destroy"):
            return ReviewRepository.with_related(Review.objects.all())

        listing_param = self.request.query_params.get("listing")
        listing_id = int(listing_param) if (listing_param and listing_param.isdigit()) else None
        return ReviewRepository.get_public_reviews(listing_id=listing_id)

    def get_serializer_class(self):
        if self.action == "create":
            return ReviewCreateSerializer
        if self.action in ("update", "partial_update"):
            return ReviewUpdateSerializer
        return ReviewListSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="listing",
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Filter reviews by listing ID",
            )
        ],
        responses={200: ReviewListSerializer(many=True)},
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=ReviewCreateSerializer, responses={201: ReviewListSerializer})
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        try:
            review = ReviewService.create_review(
                author=request.user,
                booking_id=data["booking"].id,
                rating=data["rating"],
                comment=data["comment"],
            )
        except ReviewError as exc:
            return self.handle_review_error(exc)

        output = ReviewListSerializer(review, context={"request": request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReviewUpdateSerializer, responses={200: ReviewListSerializer})
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        try:
            review = ReviewService.update_review(
                review_id=instance.id,
                author=request.user,
                rating=data.get("rating"),
                comment=data.get("comment"),
            )
        except ReviewError as exc:
            return self.handle_review_error(exc)

        output = ReviewListSerializer(review, context={"request": request})
        return Response(output.data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            ReviewService.delete_review(review_id=instance.id, actor=request.user)
        except ReviewError as exc:
            return self.handle_review_error(exc)

        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses={200: ReviewListSerializer(many=True)})
    @action(detail=False, methods=["get"], url_path="my")
    def my_reviews(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
