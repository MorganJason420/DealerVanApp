from apps.fleet.models import ComplianceRecord, VehicleDriverAssignment, VehicleOutletAssignment
from apps.organisation.models import DriverAssignment
from common.permissions import IsActiveUser, IsAdministrator
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Trip


class TripSerializer(serializers.ModelSerializer):
    class Meta:
        model = Trip
        fields = "__all__"
        read_only_fields = ["status", "departure_time", "return_time", "created_by", "created_at", "updated_at"]


class TripViewSet(viewsets.ModelViewSet):
    queryset = Trip.objects.select_related("driver", "vehicle").all()
    serializer_class = TripSerializer

    def get_permissions(self):
        if self.action in ("start", "complete", "abort", "retrieve", "list"):
            return [IsActiveUser()]
        return [IsAdministrator()]

    def get_queryset(self):
        u = self.request.user
        if u.role == "ADMINISTRATOR":
            return super().get_queryset()
        if u.role == "DRIVER":
            return super().get_queryset().filter(driver=u)
        return super().get_queryset().none()

    def get_create_permissions(self):
        return [IsAdministrator()]

    def perform_create(self, s):
        s.save(created_by=self.request.user, status="ASSIGNED")

    def validate_assignment(self, trip):
        today = timezone.localdate()
        assignment = (
            DriverAssignment.objects.filter(
                driver=trip.driver,
                effective_from__lte=today,
            )
            .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
            .first()
        )
        if not assignment:
            raise serializers.ValidationError("Driver has no active outlet assignment.")
        if not VehicleOutletAssignment.objects.filter(
            vehicle=trip.vehicle,
            outlet=assignment.outlet,
            effective_from__lte=today,
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=today)
        ).exists():
            raise serializers.ValidationError("Vehicle is not assigned to the driver outlet.")
        if not VehicleDriverAssignment.objects.filter(
            vehicle=trip.vehicle,
            driver=trip.driver,
            effective_from__lte=today,
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=today)
        ).exists():
            raise serializers.ValidationError("Driver is not assigned to this vehicle.")
        if trip.vehicle.status not in ("AVAILABLE", "ASSIGNED"):
            raise serializers.ValidationError("Vehicle is not operational.")
        if ComplianceRecord.objects.filter(vehicle=trip.vehicle, expiry_date__lt=today).exists():
            raise serializers.ValidationError("Vehicle compliance is not valid.")

    @action(detail=True, methods=["post"])
    def start(self, r, pk=None):
        with transaction.atomic():
            trip = Trip.objects.select_for_update().select_related("driver", "vehicle").get(pk=pk)
            if trip.driver_id != r.user.pk:
                return Response({"detail": "Only the assigned driver can start this trip."}, status=403)
            if trip.status not in ("SCHEDULED", "ASSIGNED"):
                return Response({"detail": "Trip cannot be started."}, status=400)
            odometer = r.data.get("start_odometer")
            if odometer is None:
                return Response({"detail": "start_odometer is required."}, status=400)
            self.validate_assignment(trip)
            active = ~Q(status__in=("COMPLETED", "ABORTED", "CANCELLED"))
            if Trip.objects.filter(active, driver=trip.driver).exclude(pk=trip.pk).exists():
                return Response({"detail": "Driver already has an active trip."}, status=409)
            if Trip.objects.filter(active, vehicle=trip.vehicle).exclude(pk=trip.pk).exists():
                return Response({"detail": "Vehicle already has an active trip."}, status=409)
            trip.start_odometer = odometer
            trip.status = "IN_PROGRESS"
            trip.departure_time = timezone.now()
            trip.save(update_fields=["start_odometer", "status", "departure_time", "updated_at"])
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["post"])
    def complete(self, r, pk=None):
        with transaction.atomic():
            trip = Trip.objects.select_for_update().get(pk=pk)
            if trip.driver_id != r.user.pk:
                return Response({"detail": "Only the assigned driver can complete this trip."}, status=403)
            end = r.data.get("end_odometer")
            if end is None:
                return Response({"detail": "end_odometer is required."}, status=400)
            if trip.start_odometer is not None and int(end) < trip.start_odometer:
                return Response({"detail": "End odometer cannot be less than start odometer."}, status=400)
            trip.end_odometer = end
            trip.status = "COMPLETED"
            trip.return_time = timezone.now()
            trip.save(update_fields=["end_odometer", "status", "return_time", "updated_at"])
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["post"])
    def abort(self, r, pk=None):
        with transaction.atomic():
            trip = Trip.objects.select_for_update().get(pk=pk)
            if trip.driver_id != r.user.pk:
                return Response({"detail": "Only the assigned driver can abort this trip."}, status=403)
            reason = (r.data.get("reason") or "").strip()
            if not reason:
                return Response({"detail": "A reason is required."}, status=400)
            trip.status = "ABORTED"
            trip.abort_reason = reason
            trip.save(update_fields=["status", "abort_reason", "updated_at"])
        return Response(TripSerializer(trip).data)
