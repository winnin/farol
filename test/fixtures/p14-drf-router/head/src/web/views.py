from rest_framework import mixins, viewsets
from rest_framework.decorators import action

from shop.store import all_brands, find_brand


class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    lookup_field = "brand_id"

    def get_queryset(self):
        return [b for b in all_brands() if b.name]

    @action(detail=True, methods=["post"])
    def rename(self, request, brand_id=None):
        return find_brand(brand_id)


class StatsViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    def get_queryset(self):
        return all_brands()

    @action(detail=False)
    def top(self, request):
        return all_brands()[:3]

    @action(detail=True, methods=["post"], url_path="reset-counter")
    def reset(self, request, pk=None):
        return find_brand(pk)

    @reset.mapping.delete
    def clear(self, request, pk=None):
        return None


class TagViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    lookup_field: str = "tag_id"

    def get_queryset(self):
        return all_brands()

    @action(detail=False, methods=("post",))
    def bulk(self, request):
        return all_brands()
