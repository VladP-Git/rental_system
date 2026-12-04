from datetime import date

from django.db.models import Case, Q, QuerySet, Value, When
from django.utils import timezone

from apps.bookings.models.booking import Booking, BookingStatus
from apps.core.constants import PENDING_EXPIRATION_DELTA
from apps.listings.models.listing import Listing


class BookingRepository:
    @staticmethod
    def active_occupying_q() -> Q:
        """
        Условие для заявок, реально занимающих календарь:
        - подтверждённые (CONFIRMED), либо
        - ожидающие подтверждения (PENDING), у которых не истёк срок ответа (48 ч) и дата заезда >= сегодня.
        """
        today = timezone.localdate()
        expiration_cutoff = timezone.now() - PENDING_EXPIRATION_DELTA
        return Q(status=BookingStatus.CONFIRMED) | Q(
            status=BookingStatus.PENDING,
            created_at__gte=expiration_cutoff,
            check_in__gte=today,
        )

    @classmethod
    def has_overlapping_bookings(
        cls,
        listing: Listing,
        check_in: date,
        check_out: date,
    ) -> bool:
        return (
            Booking.objects.filter(
                listing=listing,
                check_in__lt=check_out,
                check_out__gt=check_in,
            )
            .filter(cls.active_occupying_q())
            .exists()
        )

    @classmethod
    def count_active_pending_for_tenant(cls, tenant, listing: Listing | None = None) -> int:
        today = timezone.localdate()
        expiration_cutoff = timezone.now() - PENDING_EXPIRATION_DELTA
        qs = Booking.objects.filter(
            tenant=tenant,
            status=BookingStatus.PENDING,
            created_at__gte=expiration_cutoff,
            check_in__gte=today,
        )
        if listing is not None:
            qs = qs.filter(listing=listing)
        return qs.count()

    @staticmethod
    def with_related(queryset: QuerySet[Booking] | None = None) -> QuerySet[Booking]:
        base_qs = queryset if queryset is not None else Booking.objects.all()
        return base_qs.select_related("listing", "listing__address", "tenant", "canceled_by")

    @classmethod
    def create_booking(
        cls,
        *,
        listing: Listing,
        tenant,
        check_in: date,
        check_out: date,
        guests_count: int,
    ) -> Booking:
        booking = Booking(
            listing=listing,
            tenant=tenant,
            check_in=check_in,
            check_out=check_out,
            guests_count=guests_count,
            price_per_night=listing.price,
            status=BookingStatus.PENDING,
        )
        booking.full_clean()
        booking.save()
        return cls.with_related().get(pk=booking.pk)

    @classmethod
    def get_tenant_bookings(cls, tenant) -> QuerySet[Booking]:
        return cls.with_related(Booking.objects.filter(tenant=tenant)).order_by(
            "-check_in", "-created_at"
        )

    @classmethod
    def get_landlord_bookings(cls, landlord) -> QuerySet[Booking]:
        status_priority = Case(
            When(status=BookingStatus.PENDING, then=Value(0)),
            When(status=BookingStatus.CONFIRMED, then=Value(1)),
            When(status=BookingStatus.COMPLETED, then=Value(2)),
            When(status=BookingStatus.EXPIRED, then=Value(3)),
            When(status=BookingStatus.CANCELED, then=Value(4)),
            When(status=BookingStatus.REJECTED, then=Value(5)),
            default=Value(6),
        )
        return cls.with_related(Booking.objects.filter(listing__landlord=landlord)).order_by(
            status_priority, "check_in"
        )
