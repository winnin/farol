from rest_framework import viewsets
from rest_framework.decorators import action

from shop.store import all_brands, find_brand


class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    lookup_field = "brand_id"

    def get_queryset(self):
        return all_brands()

    @action(detail=True, methods=["post"])
    def rename(self, request, brand_id=None):
        return find_brand(brand_id)


def read_only(fetch):
    """A read-only viewset over what fetch returns."""

    class ReadOnly(viewsets.ReadOnlyModelViewSet):
        def get_queryset(self):
            return fetch()

    return ReadOnly


LegacyViewSet = read_only(all_brands)
