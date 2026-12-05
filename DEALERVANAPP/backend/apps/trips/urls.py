from rest_framework.routers import DefaultRouter

from .views import TripStopViewSet, TripViewSet

router = DefaultRouter()
router.register("stops", TripStopViewSet, basename="trip-stop")
router.register("", TripViewSet, basename="trip")
urlpatterns = router.urls
