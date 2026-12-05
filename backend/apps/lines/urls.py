from rest_framework.routers import DefaultRouter

from .views import LineBatchViewSet, LineViewSet

router = DefaultRouter()
router.register("batches", LineBatchViewSet, basename="line-batch")
router.register("", LineViewSet, basename="line")
urlpatterns = router.urls
