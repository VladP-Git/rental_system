import django_filters
from django.db.models import Q

from apps.listings.models.listing import FederalState, Listing, PropertyType


class ListingFilterSet(django_filters.FilterSet):
    search = django_filters.CharFilter(method="filter_search")
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")
    city = django_filters.CharFilter(field_name="address__city", lookup_expr="icontains")
    district = django_filters.CharFilter(field_name="address__district", lookup_expr="icontains")
    federal_state = django_filters.ChoiceFilter(
        field_name="address__federal_state",
        choices=FederalState.choices,
    )
    min_rooms = django_filters.NumberFilter(field_name="rooms_count", lookup_expr="gte")
    max_rooms = django_filters.NumberFilter(field_name="rooms_count", lookup_expr="lte")
    min_guests = django_filters.NumberFilter(field_name="max_guests", lookup_expr="gte")
    property_type = django_filters.ChoiceFilter(choices=PropertyType.choices)

    class Meta:
        model = Listing
        fields = (
            "search",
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

    def filter_search(self, queryset, name, value):
        cleaned = value.strip()
        if not cleaned:
            return queryset
        return queryset.filter(
            Q(title__icontains=cleaned) | Q(description__icontains=cleaned)
        )
