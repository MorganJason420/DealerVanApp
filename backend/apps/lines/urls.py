from common.permissions import IsAdministrator
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.routers import DefaultRouter

from .models import Line, LineBatch


class LineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Line
        fields = "__all__"
        read_only_fields = ["status", "allocated_to", "activated_at", "deactivated_at"]


class LineBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = LineBatch
        fields = "__all__"
        read_only_fields = ["imported_by", "created_at"]


class LineViewSet(viewsets.ModelViewSet):
    queryset = Line.objects.all()
    serializer_class = LineSerializer

    def get_permissions(self):
        return [IsAdministrator()] if self.request.method != "GET" else [IsAuthenticated()]

    def get_queryset(self):
        u = self.request.user
        return super().get_queryset() if u.role == "ADMINISTRATOR" else super().get_queryset().filter(allocated_to=u)


class BatchViewSet(viewsets.ModelViewSet):
    queryset = LineBatch.objects.all()
    serializer_class = LineBatchSerializer
    permission_classes = [IsAdministrator]

    def perform_create(self, s):
        s.save(imported_by=self.request.user)


router = DefaultRouter()
router.register("batches", BatchViewSet)
router.register("", LineViewSet, basename="line")
urlpatterns = router.urls
