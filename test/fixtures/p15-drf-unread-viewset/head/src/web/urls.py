from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from notifications.drf import NotificationViewSet
from rest_framework.routers import DefaultRouter

from shop.store import all_brands
from web.views import BrandViewSet, LegacyViewSet, read_only

router = DefaultRouter()
router.register("brands", BrandViewSet, basename="brand")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("catalog", read_only(all_brands), basename="catalog")
router.register("legacy", LegacyViewSet, basename="legacy")

urlpatterns = [
    path("api/", include(router.urls)),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
