from common.permissions import IsAdministrator
from rest_framework import serializers, viewsets

from .models import AuditEvent


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = "__all__"


class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditEvent.objects.all()
    serializer_class = AuditSerializer
    permission_classes = [IsAdministrator]


from rest_framework.routers import DefaultRouter

router = DefaultRouter()
router.register("", AuditViewSet, basename="audit")
urlpatterns = router.urls
