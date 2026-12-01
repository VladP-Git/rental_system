from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.bookings.exceptions import BookingError
from apps.bookings.models.booking import Booking
from apps.bookings.repositories.booking_repository import BookingRepository
from apps.bookings.serializers import (
    BookingCreateSerializer,
    BookingListSerializer,
    BookingStatusActionSerializer,
)
from apps.bookings.services.booking_service import BookingService
from apps.bookings.views.mixins import BookingExceptionHandlerMixin


class BookingViewSet(
    BookingExceptionHandlerMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Booking management endpoints:
    - GET /api/v1/bookings/ — list bookings made by the current tenant
    - POST /api/v1/bookings/ — create a new booking
    - GET /api/v1/bookings/{id}/ — retrieve booking details (accessible by tenant or listing owner)
    - GET /api/v1/bookings/incoming/ — list incoming bookings for the current landlord's listings
    - POST /api/v1/bookings/{id}/confirm/ — confirm a pending booking (landlord only)
    - POST /api/v1/bookings/{id}/reject/ — reject a pending booking (landlord only)
    - POST /api/v1/bookings/{id}/cancel/ — cancel a pending or confirmed booking (tenant only)
    - POST /api/v1/bookings/{id}/complete/ — mark a confirmed booking as completed after check-out
    """

    permission_classes = [IsAuthenticated]
    filterset_fields = ("status", "listing")
    ordering_fields = ("check_in", "check_out", "created_at", "status")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()

        user = self.request.user
        if self.action == "list":
            return BookingRepository.get_tenant_bookings(user)
        if self.action == "incoming":
            return BookingRepository.get_landlord_bookings(user)

        # For detail retrieval and status transition actions, return bookings
        # where the current user is either the tenant or the listing owner.
        return BookingRepository.with_related(
            Booking.objects.filter(Q(tenant=user) | Q(listing__landlord=user))
        )

    def get_serializer_class(self):
        if self.action == "create":
            return BookingCreateSerializer
        if self.action in ("confirm", "reject", "cancel", "complete"):
            return BookingStatusActionSerializer
        return BookingListSerializer

    @extend_schema(
        request=BookingCreateSerializer,
        responses={201: BookingListSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        try:
            booking = BookingService.create_booking(
                tenant=request.user,
                listing_id=data["listing"].id,
                check_in=data["check_in"],
                check_out=data["check_out"],
                guests_count=data["guests_count"],
            )
        except BookingError as exc:
            return self.handle_booking_error(exc)

        output_serializer = BookingListSerializer(booking, context={"request": request})
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)

    @extend_schema(responses={200: BookingListSerializer(many=True)})
    @action(detail=False, methods=["get"], url_path="incoming")
    def incoming(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(request=None, responses={200: BookingListSerializer})
    @action(detail=True, methods=["post"], url_path="confirm")
    def confirm(self, request, pk=None):
        booking = self.get_object()
        try:
            updated = BookingService.confirm_booking(
                booking_id=booking.id,
                landlord=request.user,
            )
        except BookingError as exc:
            return self.handle_booking_error(exc)

        updated = BookingRepository.with_related().get(pk=updated.pk)
        return Response(
            BookingListSerializer(updated, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=None, responses={200: BookingListSerializer})
    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        booking = self.get_object()
        try:
            updated = BookingService.reject_booking(
                booking_id=booking.id,
                landlord=request.user,
            )
        except BookingError as exc:
            return self.handle_booking_error(exc)

        updated = BookingRepository.with_related().get(pk=updated.pk)
        return Response(
            BookingListSerializer(updated, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=None, responses={200: BookingListSerializer})
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        booking = self.get_object()
        try:
            updated = BookingService.cancel_booking(
                booking_id=booking.id,
                tenant=request.user,
            )
        except BookingError as exc:
            return self.handle_booking_error(exc)

        updated = BookingRepository.with_related().get(pk=updated.pk)
        return Response(
            BookingListSerializer(updated, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=None, responses={200: BookingListSerializer})
    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        booking = self.get_object()
        try:
            updated = BookingService.complete_booking(
                booking_id=booking.id,
                actor=request.user,
            )
        except BookingError as exc:
            return self.handle_booking_error(exc)

        updated = BookingRepository.with_related().get(pk=updated.pk)
        return Response(
            BookingListSerializer(updated, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )
