from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.constants import UserRole
from apps.listings.models.listing import (
    Address,
    FederalState,
    Listing,
    PropertyType,
    SearchQueryHistory,
)

User = get_user_model()


class ListingsAPITests(APITestCase):
    def setUp(self):
        tenant_group, _ = Group.objects.get_or_create(name=UserRole.TENANT)
        landlord_group, _ = Group.objects.get_or_create(name=UserRole.LANDLORD)

        self.landlord = User.objects.create_user(
            email="landlord@example.de",
            name="Landlord One",
            password="StrongPassword2026!",
        )
        self.landlord.groups.add(landlord_group)

        self.tenant = User.objects.create_user(
            email="tenant@example.de",
            name="Tenant One",
            password="StrongPassword2026!",
        )
        self.tenant.groups.add(tenant_group)

        self.list_url = reverse("listings:listing-list")

    def test_only_landlord_can_create_listing_and_premoderation_applies(self):
        payload = {
            "address": {
                "federal_state": FederalState.BERLIN,
                "city": "Berlin",
                "district": "Mitte",
                "postal_code": "10115",
                "street": "Torstraße",
                "house_number": "10",
                "apartment_number": "1",
            },
            "title": "Schöne Wohnung in Berlin",
            "description": "Gemütliche Wohnung im Zentrum.",
            "price": "100.00",
            "rooms_count": 2,
            "max_guests": 4,
            "property_type": PropertyType.APARTMENT,
            "is_active": True,  # Must be ignored by serializer during creation
        }

        self.client.force_authenticate(user=self.tenant)
        res_forbidden = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(res_forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.landlord)
        res_created = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(res_created.status_code, status.HTTP_201_CREATED)
        self.assertFalse(res_created.data["is_active"])

        # Unapproved listing must not appear in the public catalog
        res_public = self.client.get(self.list_url)
        self.assertEqual(res_public.data["count"], 0)

        # Moderator activates listing
        Listing.objects.filter(pk=res_created.data["id"]).update(is_active=True)
        res_public_after = self.client.get(self.list_url)
        self.assertEqual(res_public_after.data["count"], 1)

    def test_owner_views_excluded_unicode_search_and_filter_history_recorded(self):
        address = Address.objects.create(
            federal_state=FederalState.BAYERN,
            city="München",
            district="Schwabing",
            postal_code="80801",
            street="Leopoldstraße",
            house_number="50",
        )
        listing = Listing.objects.create(
            landlord=self.landlord,
            address=address,
            title="Gemütliche Altbauwohnung",
            description="Ruhige Lage in München.",
            price=Decimal("150.00"),
            rooms_count=3,
            max_guests=4,
            property_type=PropertyType.APARTMENT,
            is_active=True,
        )

        detail_url = reverse("listings:listing-detail", kwargs={"pk": listing.pk})

        # Owner view must not increment popularity
        self.client.force_authenticate(user=self.landlord)
        self.client.get(detail_url)

        # Tenant view increments popularity once; repeated view does not duplicate
        self.client.force_authenticate(user=self.tenant)
        res_detail = self.client.get(detail_url)
        self.assertEqual(res_detail.data["views_count"], 1)
        res_detail_repeat = self.client.get(detail_url)
        self.assertEqual(res_detail_repeat.data["views_count"], 1)

        # Case-insensitive Unicode search with umlaut ("gemütliche")
        res_search = self.client.get(self.list_url, {"search": "gemütliche"})
        self.assertEqual(res_search.status_code, status.HTTP_200_OK)
        self.assertEqual(res_search.data["count"], 1)

        # Filter-only query (without text search) must also be recorded in search history
        res_filter = self.client.get(self.list_url, {"city": "München", "max_price": "200"})
        self.assertEqual(res_filter.status_code, status.HTTP_200_OK)
        self.assertEqual(res_filter.data["count"], 1)

        history_entry = SearchQueryHistory.objects.filter(user=self.tenant, raw_query="").first()
        self.assertIsNotNone(history_entry)
        self.assertEqual(history_entry.filters, {"city": "München", "max_price": "200"})
