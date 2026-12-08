from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.listings.filters import ListingFilterSet
from apps.listings.models.listing import Listing
from apps.listings.permissions import IsLandlordOrReadOnly, IsListingOwnerOrReadOnly
from apps.listings.repositories.listing_repository import ListingRepository
from apps.listings.serializers import (
    ListingListSerializer,
    ListingViewHistorySerializer,
    ListingWriteSerializer,
    PopularSearchQuerySerializer,
)


class ListingViewSet(viewsets.ModelViewSet):
    """
    Listing management and discovery endpoints:
    - GET /api/v1/listings/ — public catalog with filtering, search, and sorting
    - POST /api/v1/listings/ — create a new listing (Landlord only)
    - GET /api/v1/listings/{id}/ — retrieve listing details and record view history
    - PATCH/PUT /api/v1/listings/{id}/ — update listing (owner only)
    - DELETE /api/v1/listings/{id}/ — soft-delete listing (owner only)
    - GET /api/v1/listings/my/ — list all listings belonging to the current landlord
    - GET /api/v1/listings/popular-searches/ — top frequent search queries
    - GET /api/v1/listings/view-history/ — recent listings viewed by the current user
    """

    filterset_class = ListingFilterSet
    filter_backends = (*viewsets.ModelViewSet.filter_backends,)
    ordering_fields = ("price", "created_at", "views_count", "reviews_count", "average_rating")
    ordering = ("-created_at",)

    def get_permissions(self):
        if self.action in ("list", "retrieve", "popular_searches"):
            return [AllowAny()]
        if self.action in ("my_listings", "view_history"):
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsLandlordOrReadOnly(), IsListingOwnerOrReadOnly()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()

        if self.action == "my_listings":
            return ListingRepository.get_landlord_listings(self.request.user)

        if self.action in ("update", "partial_update", "destroy"):
            return ListingRepository.get_annotated_listings(Listing.objects.filter(landlord=self.request.user))

        return ListingRepository.get_public_listings()

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return ListingWriteSerializer
        if self.action == "popular_searches":
            return PopularSearchQuerySerializer
        if self.action == "view_history":
            return ListingViewHistorySerializer
        return ListingListSerializer

    @extend_schema(
        summary="List active listings with filtering, search, and sorting",
        parameters=[
            OpenApiParameter("search", OpenApiTypes.STR, description="Keyword search in title and description"),
            OpenApiParameter("city", OpenApiTypes.STR, description="Filter by city name (case-insensitive)"),
            OpenApiParameter("district", OpenApiTypes.STR, description="Filter by city district"),
            OpenApiParameter(
                "federal_state",
                OpenApiTypes.STR,
                description="German federal state code (e.g., BE, BY, HH)",
            ),
            OpenApiParameter("min_price", OpenApiTypes.DECIMAL, description="Minimum price per night (EUR)"),
            OpenApiParameter("max_price", OpenApiTypes.DECIMAL, description="Maximum price per night (EUR)"),
            OpenApiParameter("min_rooms", OpenApiTypes.INT, description="Minimum number of rooms"),
            OpenApiParameter("max_rooms", OpenApiTypes.INT, description="Maximum number of rooms"),
            OpenApiParameter("min_guests", OpenApiTypes.INT, description="Minimum guest capacity"),
            OpenApiParameter(
                "property_type",
                OpenApiTypes.STR,
                description="Property type (APARTMENT, HOUSE, STUDIO, ROOM, TOWNHOUSE, VILLA)",
            ),
            OpenApiParameter(
                "ordering",
                OpenApiTypes.STR,
                description=(
                    "Sort by: price, -price, created_at, -created_at, "
                    "views_count, -views_count, average_rating, -average_rating"
                ),
            ),
        ],
        responses={200: ListingListSerializer(many=True)},
    )
    def list(self, request, *args, **kwargs):
        search_term = request.query_params.get("search", "").strip()
        filter_keys = (
            "min_price",
            "max_price",
            "city",
            "district",
            "federal_state",
            "min_rooms",
            "max_rooms",
            "min_guests",
            "property_type",
        )
        applied_filters = {
            key: request.query_params.get(key).strip()
            for key in filter_keys
            if request.query_params.get(key, "").strip()
        }

        page_param = request.query_params.get("page")
        if (
            (search_term or applied_filters)
            and page_param in (None, "", "1")
            and "ordering" not in request.query_params
        ):
            ListingRepository.record_search_query(
                raw_query=search_term,
                filters=applied_filters,
                user=request.user,
            )
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        if not request.user.is_authenticated or instance.landlord_id != request.user.id:
            ListingRepository.record_view(listing=instance, user=request.user)
            # Refresh in-memory count after recording the view
            from apps.listings.models.listing import ListingViewHistory

            instance.views_count = ListingViewHistory.objects.filter(listing=instance).count()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    @extend_schema(request=ListingWriteSerializer, responses={201: ListingListSerializer})
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        address_data = validated.pop("address")
        listing = ListingRepository.create_listing(
            landlord=request.user,
            address_data=address_data,
            listing_data=validated,
        )
        output = ListingListSerializer(listing, context={"request": request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ListingWriteSerializer, responses={200: ListingListSerializer})
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        address_data = validated.pop("address", None)
        listing = ListingRepository.update_listing(
            listing=instance,
            address_data=address_data,
            listing_data=validated,
        )
        output = ListingListSerializer(listing, context={"request": request})
        return Response(output.data, status=status.HTTP_200_OK)

    @extend_schema(responses={200: ListingListSerializer(many=True)})
    @action(detail=False, methods=["get"], url_path="my")
    def my_listings(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @extend_schema(responses={200: PopularSearchQuerySerializer(many=True)})
    @action(detail=False, methods=["get"], url_path="popular-searches")
    def popular_searches(self, request):
        data = ListingRepository.get_popular_search_queries()
        serializer = self.get_serializer(data, many=True)
        return Response(serializer.data)

    @extend_schema(responses={200: ListingViewHistorySerializer(many=True)})
    @action(detail=False, methods=["get"], url_path="view-history")
    def view_history(self, request):
        history = ListingRepository.get_user_view_history(request.user)
        serializer = self.get_serializer(history, many=True)
        return Response(serializer.data)
