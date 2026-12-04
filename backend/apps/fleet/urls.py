from common.permissions import IsActiveUser, IsAdministrator
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.routers import DefaultRouter

from .models import (
    ComplianceRecord,
    MaintenanceRecord,
    Vehicle,
    VehicleDriverAssignment,
    VehicleIncident,
)


class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = "__all__"


class MaintenanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceRecord
        fields = "__all__"


class ComplianceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplianceRecord
        fields = "__all__"


class IncidentSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleIncident
        fields = "__all__"
        read_only_fields = ["reported_by", "status", "created_at", "updated_at"]


class VehicleViewSet(viewsets.ModelViewSet):
    queryset = Vehicle.objects.order_by("registration_number")
    serializer_class = VehicleSerializer

    def get_permissions(self):
        return [IsAdministrator()] if self.request.method != "GET" else [IsActiveUser()]

    def get_queryset(self):
        user = self.request.user
        if user.role == "ADMINISTRATOR":
            return super().get_queryset()
        if user.role != "DRIVER":
            return super().get_queryset().none()

        today = timezone.localdate()
        active_assignments = VehicleDriverAssignment.objects.filter(
            driver=user,
            effective_from__lte=today,
        ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
        return super().get_queryset().filter(
            id__in=active_assignments.values("vehicle_id")
        )


class MaintenanceViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceRecord.objects.all()
    serializer_class = MaintenanceSerializer

    def get_permissions(self):
        return [IsAdministrator()]


class ComplianceViewSet(viewsets.ModelViewSet):
    queryset = ComplianceRecord.objects.all()
    serializer_class = ComplianceSerializer

    def get_permissions(self):
        return [IsAdministrator()]


class IncidentViewSet(viewsets.ModelViewSet):
    queryset = VehicleIncident.objects.all()
    serializer_class = IncidentSerializer

    def get_permissions(self):
        return [IsActiveUser()]

    def get_queryset(self):
        u = self.request.user
        return super().get_queryset() if u.role == "ADMINISTRATOR" else super().get_queryset().filter(reported_by=u)

    def perform_create(self, s):
        s.save(reported_by=self.request.user)


router = DefaultRouter()
router.register("vehicles", VehicleViewSet)
router.register("maintenance", MaintenanceViewSet)
router.register("compliance", ComplianceViewSet)
router.register("incidents", IncidentViewSet)
urlpatterns = router.urls
