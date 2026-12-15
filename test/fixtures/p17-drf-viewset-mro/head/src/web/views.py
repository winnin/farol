from rest_framework import viewsets

from shop.store import all_brands, find_brand


class AuditMixin:
    def destroy(self, request, pk=None):
        return find_brand(str(pk))


class SoftDeleteMixin(AuditMixin):
    pass


class ArchiveMixin:
    def destroy(self, request, pk=None):
        return None


class BrandViewSet(SoftDeleteMixin, ArchiveMixin, viewsets.ModelViewSet):
    def get_queryset(self):
        return all_brands()


class ReportBase(viewsets.GenericViewSet):
    def list(self, request):
        return all_brands()


class PagedReport(ReportBase):
    pass


class CachedReport(ReportBase):
    def list(self, request):
        return all_brands()[:5]


class ReportViewSet(PagedReport, CachedReport):
    pass
