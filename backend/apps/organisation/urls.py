from common.permissions import IsAdministrator
from rest_framework.routers import DefaultRouter
from rest_framework.serializers import ModelSerializer
from rest_framework.viewsets import ReadOnlyModelViewSet

from .models import County, Outlet


class CountySerializer(ModelSerializer):
    class Meta:
        model = County
        fields = "__all__"


class OutletSerializer(ModelSerializer):
    class Meta:
        model = Outlet
        fields = "__all__"


class CountyViewSet(ReadOnlyModelViewSet):
    queryset = County.objects.filter(is_active=True)
    serializer_class = CountySerializer
    permission_classes = [IsAdministrator]


class OutletViewSet(ReadOnlyModelViewSet):
    queryset = Outlet.objects.filter(is_active=True)
    serializer_class = OutletSerializer
    permission_classes = [IsAdministrator]


router = DefaultRouter()
router.register("counties", CountyViewSet)
router.register("outlets", OutletViewSet)
urlpatterns = router.urls
