from decimal import Decimal

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.admin import UserAdmin
from apps.accounts.constants import UserRole
from apps.listings.models.listing import Address, FederalState, Listing, PropertyType

User = get_user_model()


class AccountsAPITests(APITestCase):
    def setUp(self):
        Group.objects.get_or_create(name=UserRole.TENANT)
        Group.objects.get_or_create(name=UserRole.LANDLORD)
        self.register_url = reverse("accounts:register")
        self.login_url = reverse("accounts:login")
        self.profile_url = reverse("accounts:profile")
        self.logout_all_url = reverse("accounts:logout-all")

    def test_register_user_with_multiple_roles_and_case_insensitive_email(self):
        payload = {
            "email": "Max.Mustermann@Example.DE",
            "name": "Max Mustermann",
            "password": "StrongPassword2026!",
            "roles": ["Tenant", "Landlord"],
        }
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["user"]["email"], "max.mustermann@example.de")
        self.assertEqual(set(response.data["user"]["roles"]), {"Tenant", "Landlord"})
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        # Re-registration with the same email address, using a different letter case, should be rejected.
        duplicate_response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(duplicate_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_email_requires_current_password(self):
        user = User.objects.create_user(
            email="user@example.de",
            name="Test User",
            password="StrongPassword2026!",
        )
        self.client.force_authenticate(user=user)

        # An attempt to change the email address without the current password.
        res_no_pwd = self.client.patch(
            self.profile_url,
            {"email": "new@example.de"},
            format="json",
        )
        self.assertEqual(res_no_pwd.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("current_password", res_no_pwd.data)

        # Email successfully changed using the correct current password.
        res_ok = self.client.patch(
            self.profile_url,
            {"email": "new@example.de", "current_password": "StrongPassword2026!"},
            format="json",
        )
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ok.data["email"], "new@example.de")

    def test_soft_deleting_user_deactivates_active_listings(self):
        landlord = User.objects.create_user(
            email="leaving.host@example.de",
            name="Leaving Host",
            password="StrongPassword2026!",
        )
        address = Address.objects.create(
            federal_state=FederalState.BERLIN,
            city="Berlin",
            postal_code="10115",
            street="Linienstraße",
            house_number="12",
        )
        listing = Listing.objects.create(
            landlord=landlord,
            address=address,
            title="Bright Berlin Apartment",
            description="Quiet courtyard apartment in Mitte.",
            price=Decimal("110.00"),
            rooms_count=2,
            max_guests=2,
            property_type=PropertyType.APARTMENT,
            is_active=True,
        )

        landlord.delete()
        listing.refresh_from_db()
        self.assertFalse(listing.is_active)

        landlord.restore()
        listing.refresh_from_db()
        self.assertFalse(listing.is_active)

    def test_admin_bulk_delete_users_deactivates_active_listings(self):
        landlord = User.objects.create_user(
            email="bulk.host@example.de",
            name="Bulk Host",
            password="StrongPassword2026!",
        )
        address = Address.objects.create(
            federal_state=FederalState.HAMBURG,
            city="Hamburg",
            postal_code="22767",
            street="Max-Brauer-Allee",
            house_number="40",
        )
        listing = Listing.objects.create(
            landlord=landlord,
            address=address,
            title="Altona Studio Flat",
            description="Compact studio close to the station.",
            price=Decimal("85.00"),
            rooms_count=1,
            max_guests=2,
            property_type=PropertyType.STUDIO,
            is_active=True,
        )

        user_admin = UserAdmin(User, AdminSite())
        user_admin.delete_queryset(request=None, queryset=User.objects.filter(pk=landlord.pk))

        landlord.refresh_from_db()
        listing.refresh_from_db()
        self.assertTrue(landlord.is_deleted)
        self.assertFalse(listing.is_active)
