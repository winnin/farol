from django.urls import include, path
from rest_framework.routers import DefaultRouter

from web.views import BrandViewSet, ReportViewSet

router = DefaultRouter()
router.register("brands", BrandViewSet, basename="brand")
router.register("reports", ReportViewSet, basename="report")

urlpatterns = [
    path("api/", include(router.urls)),
]
