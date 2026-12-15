from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from rest_framework.routers import DefaultRouter, SimpleRouter

from web.views import BrandViewSet

NO_SLASH = False

router = DefaultRouter()
router.register("brands", BrandViewSet, basename="brand")

internal = SimpleRouter(NO_SLASH)
internal.register("brands", BrandViewSet, basename="internal-brand")

legacy = SimpleRouter(trailing_slash=settings.APPEND_SLASH)
legacy.register("brands", BrandViewSet, basename="legacy-brand")

urlpatterns = [
    path("api/", include(router.urls)),
    path("internal/", include(internal.urls)),
    path("legacy/", include(legacy.urls)),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
