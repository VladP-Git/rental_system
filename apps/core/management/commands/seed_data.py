import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from apps.accounts.constants import UserRole
from apps.analytics.services.sentiment_service import SentimentAnalysisService
from apps.bookings.models.booking import Booking, BookingStatus
from apps.listings.models.listing import (
    Address,
    FederalState,
    Listing,
    ListingViewHistory,
    PropertyType,
    SearchQueryHistory,
)
from apps.reviews.models.review import Review

User = get_user_model()

GERMAN_CITIES = [
    ("Berlin", "Mitte", FederalState.BERLIN, "10115"),
    ("Berlin", "Prenzlauer Berg", FederalState.BERLIN, "10435"),
    ("Hamburg", "Altona", FederalState.HAMBURG, "22767"),
    ("München", "Schwabing", FederalState.BAYERN, "80801"),
    ("Frankfurt am Main", "Sachsenhausen", FederalState.HESSEN, "60594"),
    ("Köln", "Ehrenfeld", FederalState.NORDRHEIN_WESTFALEN, "50823"),
    ("Dresden", "Neustadt", FederalState.SACHSEN, "01097"),
    ("Leipzig", "Plagwitz", FederalState.SACHSEN, "04229"),
    ("Stuttgart", "Mitte", FederalState.BADEN_WUERTTEMBERG, "70173"),
    ("Düsseldorf", "Altstadt", FederalState.NORDRHEIN_WESTFALEN, "40213"),
]

SAMPLE_REVIEWS = [
    (
        5,
        "Hervorragende Wohnung! Sehr sauber, modern eingerichtet und perfekter Kontakt zum Vermieter.",
    ),
    (5, "Wunderbarer Aufenthalt in zentraler Lage. Alles war wie beschrieben, gerne wieder!"),
    (
        4,
        "Sehr gemütliche Unterkunft mit guter Anbindung. Kleiner Abzug nur wegen der Parkplatzsituation.",
    ),
    (
        3,
        "Die Wohnung war in Ordnung für ein Wochenende, allerdings war es nachts etwas laut zur Straße.",
    ),
    (
        2,
        "Leider entsprach die Sauberkeit im Bad nicht unseren Erwartungen und das WLAN fiel mehrfach aus.",
    ),
]


class Command(BaseCommand):
    help = "Seeds the database with realistic German users, listings, bookings, and reviews."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete existing seeded records before creating new ones.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        fake = Faker("de_DE")
        Faker.seed(42)
        random.seed(42)

        if options["clear"]:
            self.stdout.write("Clearing existing domain data...")
            from apps.analytics.models.sentiment import ReviewSentimentAnalysis

            ReviewSentimentAnalysis.objects.all().delete()
            Review.all_objects.all().hard_delete()
            Booking.all_objects.all().hard_delete()
            ListingViewHistory.objects.all().delete()
            SearchQueryHistory.objects.all().delete()
            Listing.all_objects.all().hard_delete()
            Address.all_objects.all().hard_delete()
            User.all_objects.filter(is_superuser=False).hard_delete()

        tenant_group, _ = Group.objects.get_or_create(name=UserRole.TENANT)
        landlord_group, _ = Group.objects.get_or_create(name=UserRole.LANDLORD)

        # 1. Creating landlords (5) and tenants (8)
        landlords = []
        for idx in range(1, 6):
            user, created = User.objects.get_or_create(
                email=f"landlord{idx}@rentalsystem.de",
                defaults={"name": fake.name()},
            )
            if created:
                user.set_password("TestPass123!")
                user.save()
            user.groups.add(landlord_group)
            landlords.append(user)

        tenants = []
        for idx in range(1, 9):
            user, created = User.objects.get_or_create(
                email=f"tenant{idx}@rentalsystem.de",
                defaults={"name": fake.name()},
            )
            if created:
                user.set_password("TestPass123!")
                user.save()
            user.groups.add(tenant_group)
            tenants.append(user)

        # The first tenant is additionally assigned the role of Landlord (demonstrating two roles)
        tenants[0].groups.add(landlord_group)

        # 2. Creating addresses and listings (15)
        listings = []
        property_types = list(PropertyType.values)
        for idx in range(15):
            city, district, state, postal_code = GERMAN_CITIES[idx % len(GERMAN_CITIES)]
            address, _ = Address.objects.get_or_create(
                postal_code=postal_code,
                city=city,
                street=fake.street_name(),
                house_number=str(random.randint(1, 120)),
                apartment_number=str(random.randint(1, 24)),
                defaults={
                    "federal_state": state,
                    "district": district,
                },
            )
            rooms = random.randint(1, 5)
            adj = random.choice(["Gemütliche", "Moderne", "Helle", "Ruhige", "Zentrale"])
            listing = Listing.objects.create(
                landlord=random.choice(landlords),
                address=address,
                title=f"{adj} {rooms}-Zimmer-Wohnung in {city}",
                description=(
                    f"Schöne und voll ausgestattete Unterkunft im Stadtteil {district} ({city}). "
                    f"Ideal für Geschäftsreisende und Urlauber. Schnelles WLAN, Küche und Balkon vorhanden."
                ),
                price=Decimal(str(random.randrange(55, 240, 5))) + Decimal("0.00"),
                rooms_count=rooms,
                max_guests=min(20, rooms * 2),
                property_type=random.choice(property_types),
                is_active=True,
            )
            listings.append(listing)

        # 3. Past completed bookings + reviews + AI analysis (10)
        today = timezone.localdate()
        for idx in range(10):
            listing = listings[idx]
            tenant = tenants[idx % len(tenants)]
            check_out = today - timedelta(days=random.randint(2, 20))
            check_in = check_out - timedelta(days=random.randint(2, 6))

            booking = Booking.objects.create(
                listing=listing,
                tenant=tenant,
                check_in=check_in,
                check_out=check_out,
                guests_count=min(2, listing.max_guests),
                price_per_night=listing.price,
                status=BookingStatus.COMPLETED,
            )

            rating, comment = SAMPLE_REVIEWS[idx % len(SAMPLE_REVIEWS)]
            review = Review.objects.create(
                booking=booking,
                rating=rating,
                comment=comment,
            )
            SentimentAnalysisService.analyze_and_notify(review.pk)

        # 4. Upcoming bookings in various statuses (PENDING, CONFIRMED, CANCELED, REJECTED)
        upcoming_statuses = [
            BookingStatus.PENDING,
            BookingStatus.CONFIRMED,
            BookingStatus.CANCELED,
            BookingStatus.REJECTED,
        ]
        for idx, b_status in enumerate(upcoming_statuses):
            listing = listings[(idx + 10) % len(listings)]
            tenant = tenants[(idx + 2) % len(tenants)]
            check_in = today + timedelta(days=10 + idx * 7)
            check_out = check_in + timedelta(days=3)

            Booking.objects.create(
                listing=listing,
                tenant=tenant,
                check_in=check_in,
                check_out=check_out,
                guests_count=1,
                price_per_night=listing.price,
                status=b_status,
                canceled_by=tenant if b_status == BookingStatus.CANCELED else None,
            )

        # 5. Viewing history and popular search queries
        for query in [
            "berlin",
            "berlin",
            "berlin",
            "magdeburg",
            "magdeburg",
            "gemütliche",
            "münchen",
        ]:
            SearchQueryHistory.objects.create(
                user=random.choice(tenants),
                raw_query=query.capitalize(),
                normalized_query=query,
            )

        for _ in range(25):
            ListingViewHistory.objects.get_or_create(
                listing=random.choice(listings),
                user=random.choice(tenants),
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Database seeded successfully! "
                "Test accounts: landlord1@rentalsystem.de / tenant1@rentalsystem.de (password: TestPass123!)"
            )
        )
