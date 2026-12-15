from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from rest_framework.routers import DefaultRouter, SimpleRouter

from web.views import BrandViewSet, StatsViewSet, TagViewSet

router = DefaultRouter()
router.register("brands", BrandViewSet, basename="brand")
router.register("stats", StatsViewSet, basename="stats")

internal = SimpleRouter(False)
internal.register("tags", TagViewSet, basename="tag")

urlpatterns = [
    path("api/", include(router.urls)),
    path("internal/", include(internal.urls)),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
