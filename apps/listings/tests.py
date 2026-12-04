from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.constants import UserRole
from apps.listings.models.listing import Address, FederalState, Listing, PropertyType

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

    def test_only_landlord_can_create_listing(self):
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
        }

        self.client.force_authenticate(user=self.tenant)
        res_forbidden = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(res_forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.landlord)
        res_created = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(res_created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_created.data["address"]["city"], "Berlin")

    def test_owner_views_do_not_increment_popularity_and_unicode_search_works(self):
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
        )

        detail_url = reverse("listings:listing-detail", kwargs={"pk": listing.pk})

        # Просмотр владельцем не должен засчитываться
        self.client.force_authenticate(user=self.landlord)
        self.client.get(detail_url)

        # Просмотр арендатором засчитывается 1 раз
        self.client.force_authenticate(user=self.tenant)
        res_detail = self.client.get(detail_url)
        self.assertEqual(res_detail.data["views_count"], 1)

        # Поиск по умлауту в нижнем регистре ("gemütliche")
        res_search = self.client.get(self.list_url, {"search": "gemütliche"})
        self.assertEqual(res_search.status_code, status.HTTP_200_OK)
        self.assertEqual(res_search.data["count"], 1)
