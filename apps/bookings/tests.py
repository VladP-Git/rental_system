from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.bookings.models.booking import Booking, BookingStatus
from apps.listings.models.listing import Address, FederalState, Listing, PropertyType

User = get_user_model()


class BookingsAPITests(APITestCase):
    def setUp(self):
        self.landlord = User.objects.create_user(
            email="host@example.de", name="Host", password="StrongPassword2026!"
        )
        self.tenant1 = User.objects.create_user(
            email="guest1@example.de", name="Guest 1", password="StrongPassword2026!"
        )
        self.tenant2 = User.objects.create_user(
            email="guest2@example.de", name="Guest 2", password="StrongPassword2026!"
        )

        address = Address.objects.create(
            federal_state=FederalState.BERLIN,
            city="Berlin",
            postal_code="10115",
            street="Friedrichstraße",
            house_number="20",
        )
        self.listing = Listing.objects.create(
            landlord=self.landlord,
            address=address,
            title="Berlin Loft",
            description="Modern loft in Mitte.",
            price=Decimal("100.00"),
            rooms_count=2,
            max_guests=3,
            property_type=PropertyType.APARTMENT,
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

        # Второй гость не может забронировать пересекающиеся даты -> 409 Conflict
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

        # Владелец подтверждает бронь, а затем отменяет её из-за форс-мажора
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

        # После отмены даты снова свободны для второго гостя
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
