from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.bookings.models.booking import Booking, BookingStatus
from apps.core.constants import MAX_ACTIVE_PENDING_BOOKINGS_PER_TENANT, PENDING_EXPIRATION_DELTA
from apps.listings.models.listing import Address, FederalState, Listing, PropertyType

User = get_user_model()


class BookingsAPITests(APITestCase):
    def setUp(self):
        self.landlord = User.objects.create_user(email="host@example.de", name="Host", password="StrongPassword2026!")
        self.tenant1 = User.objects.create_user(
            email="guest1@example.de", name="Guest 1", password="StrongPassword2026!"
        )
        self.tenant2 = User.objects.create_user(
            email="guest2@example.de", name="Guest 2", password="StrongPassword2026!"
        )

        self.address = Address.objects.create(
            federal_state=FederalState.BERLIN,
            city="Berlin",
            postal_code="10115",
            street="Friedrichstraße",
            house_number="20",
        )
        self.listing = Listing.objects.create(
            landlord=self.landlord,
            address=self.address,
            title="Berlin Loft",
            description="Modern loft in Mitte.",
            price=Decimal("100.00"),
            rooms_count=2,
            max_guests=3,
            property_type=PropertyType.APARTMENT,
            is_active=True,
        )
        self.bookings_url = reverse("bookings:booking-list")

    def test_booking_date_overlap_and_landlord_cancellation(self):
        today = timezone.localdate()
        check_in = today + timedelta(days=10)
        check_out = today + timedelta(days=13)

        self.client.force_authenticate(user=self.tenant1)
        res1 = self.client.post(
            self.bookings_url,
            {
                "listing": self.listing.pk,
                "check_in": str(check_in),
                "check_out": str(check_out),
                "guests_count": 2,
            },
            format="json",
        )
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res1.data["total_price"], "300.00")
        booking_id = res1.data["id"]

        # Second guest cannot book overlapping dates -> 409 Conflict
        self.client.force_authenticate(user=self.tenant2)
        res_overlap = self.client.post(
            self.bookings_url,
            {
                "listing": self.listing.pk,
                "check_in": str(check_in + timedelta(days=1)),
                "check_out": str(check_out + timedelta(days=1)),
                "guests_count": 1,
            },
            format="json",
        )
        self.assertEqual(res_overlap.status_code, status.HTTP_409_CONFLICT)

        # Landlord confirms booking and later cancels due to force majeure
        self.client.force_authenticate(user=self.landlord)
        confirm_url = reverse("bookings:booking-confirm", kwargs={"pk": booking_id})
        res_confirm = self.client.post(confirm_url)
        self.assertEqual(res_confirm.status_code, status.HTTP_200_OK)
        self.assertEqual(res_confirm.data["status"], BookingStatus.CONFIRMED)

        cancel_url = reverse("bookings:booking-cancel", kwargs={"pk": booking_id})
        res_cancel = self.client.post(cancel_url)
        self.assertEqual(res_cancel.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cancel.data["status"], BookingStatus.CANCELED)
        self.assertEqual(res_cancel.data["canceled_by"], self.landlord.pk)

        # Dates become available again after cancellation
        self.client.force_authenticate(user=self.tenant2)
        res_after_cancel = self.client.post(
            self.bookings_url,
            {
                "listing": self.listing.pk,
                "check_in": str(check_in),
                "check_out": str(check_out),
                "guests_count": 1,
            },
            format="json",
        )
        self.assertEqual(res_after_cancel.status_code, status.HTTP_201_CREATED)

    def test_pending_booking_spam_limit_and_expiration(self):
        today = timezone.localdate()
        self.client.force_authenticate(user=self.tenant1)

        # Create MAX_ACTIVE_PENDING_BOOKINGS_PER_TENANT active pending bookings across listings
        for idx in range(MAX_ACTIVE_PENDING_BOOKINGS_PER_TENANT):
            extra_listing = Listing.objects.create(
                landlord=self.landlord,
                address=self.address,
                title=f"Apartment #{idx + 1} in Berlin",
                description="Spacious apartment near Alexanderplatz.",
                price=Decimal("90.00"),
                rooms_count=2,
                max_guests=2,
                property_type=PropertyType.APARTMENT,
                is_active=True,
            )
            res = self.client.post(
                self.bookings_url,
                {
                    "listing": extra_listing.pk,
                    "check_in": str(today + timedelta(days=15 + idx * 5)),
                    "check_out": str(today + timedelta(days=17 + idx * 5)),
                    "guests_count": 1,
                },
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        # Attempt to create a 4th active pending booking must fail
        res_limit = self.client.post(
            self.bookings_url,
            {
                "listing": self.listing.pk,
                "check_in": str(today + timedelta(days=40)),
                "check_out": str(today + timedelta(days=42)),
                "guests_count": 1,
            },
            format="json",
        )
        self.assertEqual(res_limit.status_code, status.HTTP_400_BAD_REQUEST)

        # Simulate expired pending booking (> 48 hours old)
        first_booking = Booking.objects.filter(tenant=self.tenant1).first()
        Booking.objects.filter(pk=first_booking.pk).update(
            created_at=timezone.now() - PENDING_EXPIRATION_DELTA - timedelta(hours=1)
        )

        self.client.force_authenticate(user=self.landlord)
        confirm_url = reverse("bookings:booking-confirm", kwargs={"pk": first_booking.pk})
        res_expired = self.client.post(confirm_url)
        self.assertEqual(res_expired.status_code, status.HTTP_400_BAD_REQUEST)
        first_booking.refresh_from_db()
        self.assertEqual(first_booking.status, BookingStatus.EXPIRED)
