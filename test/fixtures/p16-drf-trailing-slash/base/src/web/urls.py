from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from web.views import BrandViewSet

router = DefaultRouter()
router.register("brands", BrandViewSet, basename="brand")

urlpatterns = [
    path("api/", include(router.urls)),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
