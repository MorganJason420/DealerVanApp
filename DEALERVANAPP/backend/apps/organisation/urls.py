from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    AssignmentOptionsView,
    BrandAmbassadorAssignmentViewSet,
    CountyViewSet,
    DriverAssignmentViewSet,
    OutletViewSet,
    VehicleDriverAssignmentViewSet,
    VehicleOutletAssignmentViewSet,
)

router = DefaultRouter()
router.register("counties", CountyViewSet)
router.register("outlets", OutletViewSet)
router.register("ambassador-assignments", BrandAmbassadorAssignmentViewSet)
router.register("driver-assignments", DriverAssignmentViewSet)
router.register("vehicle-outlet-assignments", VehicleOutletAssignmentViewSet)
router.register("vehicle-driver-assignments", VehicleDriverAssignmentViewSet)

urlpatterns = [
    path("assignment-options/", AssignmentOptionsView.as_view(), name="assignment-options"),
    *router.urls,
]
