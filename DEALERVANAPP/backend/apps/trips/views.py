from types import SimpleNamespace

from common.permissions import IsActiveUser, IsAdministrator
from common.rls import unrestricted_visibility
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.fleet.models import (
    ComplianceRecord,
    MaintenanceRecord,
    Vehicle,
    VehicleDriverAssignment,
    VehicleOutletAssignment,
    VehicleStatusHistory,
)
from apps.organisation.models import DriverAssignment, Outlet

from .models import Trip, TripStatusHistory, TripStop

ACTIVE_TRIP_STATUSES = (
    Trip.Status.SCHEDULED,
    Trip.Status.ASSIGNED,
    Trip.Status.IN_PROGRESS,
)


def _record_trip_audit(actor, instance, action, before, after, reason=""):
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_table=instance._meta.label_lower,
        target_id=str(instance.pk),
        before=before,
        after=after,
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


def _validate_trip_assignment(trip, effective_date=None):
    date = effective_date or trip.scheduled_date or timezone.localdate()
    driver = trip.driver
    vehicle = trip.vehicle
    outlet = getattr(trip, "outlet", None)
    if not User.objects.filter(
        pk=driver.pk,
        role=User.Role.DRIVER,
        status=User.Status.ACTIVE,
        is_active=True,
    ).exists():
        raise serializers.ValidationError({"driver": "Select an active Driver."})
    if vehicle.status not in (Vehicle.Status.AVAILABLE, Vehicle.Status.ASSIGNED):
        raise serializers.ValidationError({"vehicle": "Vehicle is not eligible for a trip."})
    if outlet is None or not outlet.is_active or not outlet.county.is_active:
        raise serializers.ValidationError({"outlet": "Select an active outlet in an active county."})

    driver_assignment = (
        DriverAssignment.objects.filter(
            driver=driver,
            effective_from__lte=date,
        )
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=date))
        .order_by("-effective_from", "-pk")
        .first()
    )
    if not driver_assignment:
        raise serializers.ValidationError({"driver": "Driver has no active outlet assignment."})
    if driver_assignment.outlet_id != outlet.pk:
        raise serializers.ValidationError({"outlet": "Outlet must match the Driver's effective assignment."})
    if not VehicleOutletAssignment.objects.filter(
        vehicle=vehicle,
        outlet=outlet,
        effective_from__lte=date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=date)).exists():
        raise serializers.ValidationError({"vehicle": "Vehicle is not assigned to the selected outlet."})
    if not VehicleDriverAssignment.objects.filter(
        vehicle=vehicle,
        driver=driver,
        effective_from__lte=date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=date)).exists():
        raise serializers.ValidationError({"driver": "Driver is not assigned to this vehicle."})

    for category in (ComplianceRecord.Category.INSURANCE, ComplianceRecord.Category.INSPECTION):
        latest_record = (
            ComplianceRecord.objects.filter(vehicle=vehicle, category=category)
            .order_by("-issue_date", "-created_at", "-pk")
            .first()
        )
        if latest_record and latest_record.expiry_date < date:
            raise serializers.ValidationError(
                {"vehicle": f"The latest {category.lower()} compliance record has expired."}
            )

    conflicts = Trip.objects.filter(
        scheduled_date=date,
        status__in=ACTIVE_TRIP_STATUSES,
    ).filter(Q(driver=driver) | Q(vehicle=vehicle))
    if trip.pk:
        conflicts = conflicts.exclude(pk=trip.pk)
    # Other drivers' trips are hidden from a Driver by row-level security, so
    # check conflicts with full visibility (only a yes/no answer is used).
    with transaction.atomic(), unrestricted_visibility():
        has_conflict = conflicts.exists()
    if has_conflict:
        raise serializers.ValidationError("Driver or vehicle already has a trip scheduled for this date.")


def _update_vehicle_status(vehicle, status, actor, reason, action, current_odometer=None):
    before_status = vehicle.status
    vehicle.status = status
    update_fields = ["status", "updated_at"]
    if current_odometer is not None:
        vehicle.current_odometer = current_odometer
        update_fields.append("current_odometer")
    vehicle.save(update_fields=update_fields)
    VehicleStatusHistory.objects.create(
        vehicle=vehicle,
        status=status,
        reason=reason,
        actor=actor,
    )
    _record_trip_audit(
        actor,
        vehicle,
        action,
        {"status": before_status},
        {"status": status},
        reason,
    )


def _vehicle_return_status(vehicle):
    today = timezone.localdate()
    active_range = Q(effective_to__isnull=True) | Q(effective_to__gte=today)
    if VehicleOutletAssignment.objects.filter(
        vehicle=vehicle,
        effective_from__lte=today,
    ).filter(active_range).exists():
        return Vehicle.Status.ASSIGNED
    return Vehicle.Status.AVAILABLE


class TripStatusHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = TripStatusHistory
        fields = [
            "id",
            "from_status",
            "to_status",
            "action",
            "reason",
            "actor",
            "actor_name",
            "occurred_at",
        ]


class TripSerializer(serializers.ModelSerializer):
    outlet = serializers.PrimaryKeyRelatedField(
        queryset=Outlet.objects.filter(
            is_active=True,
            county__is_active=True,
        ),
        allow_null=True,
        required=True,
    )
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)
    outlet_name = serializers.CharField(source="outlet.name", read_only=True, allow_null=True)
    status_history = TripStatusHistorySerializer(many=True, read_only=True)

    class Meta:
        model = Trip
        fields = [
            "id",
            "reference",
            "driver",
            "driver_name",
            "vehicle",
            "vehicle_registration",
            "outlet",
            "outlet_name",
            "origin",
            "destination",
            "purpose",
            "scheduled_date",
            "start_odometer",
            "end_odometer",
            "departure_time",
            "return_time",
            "status",
            "abort_reason",
            "cancellation_reason",
            "created_by",
            "created_at",
            "updated_at",
            "status_history",
        ]
        read_only_fields = [
            "status",
            "start_odometer",
            "end_odometer",
            "departure_time",
            "return_time",
            "abort_reason",
            "cancellation_reason",
            "created_by",
            "created_at",
            "updated_at",
            "status_history",
        ]

    def validate(self, attrs):
        if self.instance and self.instance.status not in (
            Trip.Status.SCHEDULED,
            Trip.Status.ASSIGNED,
        ):
            raise serializers.ValidationError("Only scheduled trips can be edited.")
        driver = attrs.get("driver", getattr(self.instance, "driver", None))
        vehicle = attrs.get("vehicle", getattr(self.instance, "vehicle", None))
        outlet = attrs.get("outlet", getattr(self.instance, "outlet", None))
        scheduled_date = attrs.get(
            "scheduled_date",
            getattr(self.instance, "scheduled_date", timezone.localdate()),
        )
        if driver and vehicle:
            trip = self.instance or SimpleNamespace(
                pk=None,
                driver=driver,
                vehicle=vehicle,
                outlet=outlet,
                scheduled_date=scheduled_date,
            )
            trip.driver = driver
            trip.vehicle = vehicle
            trip.outlet = outlet
            trip.scheduled_date = scheduled_date
            _validate_trip_assignment(trip, scheduled_date)
        return attrs


class TripActionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class TripAbortSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, allow_blank=False)
    end_odometer = serializers.IntegerField(min_value=0)


class TripStartSerializer(serializers.Serializer):
    start_odometer = serializers.IntegerField(min_value=0)


class TripCompleteSerializer(serializers.Serializer):
    end_odometer = serializers.IntegerField(min_value=0)


class TripStopSerializer(serializers.ModelSerializer):
    class Meta:
        model = TripStop
        fields = [
            "id",
            "trip",
            "sequence",
            "location",
            "notes",
            "planned_arrival",
            "planned_departure",
            "actual_arrival",
            "actual_departure",
        ]
        read_only_fields = ["id", "actual_arrival", "actual_departure"]

    def validate(self, attrs):
        trip = attrs.get("trip", getattr(self.instance, "trip", None))
        if self.instance and trip and trip.pk != self.instance.trip_id:
            raise serializers.ValidationError(
                {"trip": "A stop cannot be moved to a different trip."}
            )
        if trip and trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
            raise serializers.ValidationError("Stops can only be edited before a trip starts.")
        planned_arrival = attrs.get(
            "planned_arrival",
            getattr(self.instance, "planned_arrival", None),
        )
        planned_departure = attrs.get(
            "planned_departure",
            getattr(self.instance, "planned_departure", None),
        )
        if planned_arrival and planned_departure and planned_departure < planned_arrival:
            raise serializers.ValidationError(
                {"planned_departure": "Planned departure cannot precede arrival."}
            )
        return attrs


class TripViewSet(viewsets.ModelViewSet):
    queryset = Trip.objects.select_related("driver", "vehicle", "outlet").prefetch_related(
        "status_history__actor"
    )
    serializer_class = TripSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    filterset_fields = ["driver", "vehicle", "outlet", "status", "scheduled_date"]
    search_fields = ["reference", "origin", "destination", "purpose", "driver__full_name", "vehicle__registration_number"]
    ordering_fields = ["reference", "scheduled_date", "status", "created_at"]

    def get_permissions(self):
        if self.action in ("start", "complete", "abort", "retrieve", "list", "history"):
            return [IsActiveUser()]
        return [IsAdministrator()]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMINISTRATOR:
            return super().get_queryset()
        if user.role == User.Role.DRIVER:
            return super().get_queryset().filter(driver=user)
        return super().get_queryset().none()

    @transaction.atomic
    def perform_create(self, serializer):
        User.objects.select_for_update().get(pk=serializer.validated_data["driver"].pk)
        Vehicle.objects.select_for_update().get(pk=serializer.validated_data["vehicle"].pk)
        serializer.validate(serializer.validated_data)
        trip = serializer.save(created_by=self.request.user, status=Trip.Status.ASSIGNED)
        TripStatusHistory.objects.create(
            trip=trip,
            from_status="",
            to_status=trip.status,
            action="TRIP_CREATED",
            reason="Trip assigned by an Administrator.",
            actor=self.request.user,
        )
        _record_trip_audit(
            self.request.user,
            trip,
            "TRIP_CREATED",
            None,
            {"status": trip.status, "driver": trip.driver_id, "vehicle": trip.vehicle_id},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        trip = Trip.objects.select_for_update().get(pk=serializer.instance.pk)
        if trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
            raise serializers.ValidationError("Only scheduled trips can be edited.")
        User.objects.select_for_update().get(pk=serializer.validated_data.get("driver", trip.driver).pk)
        Vehicle.objects.select_for_update().get(pk=serializer.validated_data.get("vehicle", trip.vehicle).pk)
        serializer.instance = trip
        serializer.validate(serializer.validated_data)
        before = {
            "driver": trip.driver_id,
            "vehicle": trip.vehicle_id,
            "outlet": trip.outlet_id,
            "scheduled_date": trip.scheduled_date.isoformat(),
        }
        trip = serializer.save()
        _record_trip_audit(
            self.request.user,
            trip,
            "TRIP_UPDATED",
            before,
            {
                "driver": trip.driver_id,
                "vehicle": trip.vehicle_id,
                "outlet": trip.outlet_id,
                "scheduled_date": trip.scheduled_date.isoformat(),
            },
        )

    def validate_assignment(self, trip, effective_date=None):
        _validate_trip_assignment(trip, effective_date)

    @staticmethod
    def _locked_trip(pk):
        trip_ref = Trip.objects.only("driver_id", "vehicle_id").get(pk=pk)
        User.objects.select_for_update().get(pk=trip_ref.driver_id)
        Vehicle.objects.select_for_update().get(pk=trip_ref.vehicle_id)
        return Trip.objects.select_for_update(of=("self",)).select_related(
            "driver", "vehicle", "outlet"
        ).get(pk=pk)

    @staticmethod
    def _latest_odometer(vehicle):
        maintenance_odometer = MaintenanceRecord.objects.filter(
            vehicle=vehicle,
            odometer__isnull=False,
        ).aggregate(value=Max("odometer"))["value"]
        values = [
            value
            for value in (vehicle.current_odometer, maintenance_odometer)
            if value is not None
        ]
        return max(values) if values else None

    def _ensure_assigned_driver(self, trip, request):
        if trip.driver_id != request.user.pk:
            raise PermissionDenied("Only the assigned Driver can update this trip.")

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        serializer = TripStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            trip = self._locked_trip(self.get_object().pk)
            self._ensure_assigned_driver(trip, request)
            if trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
                raise serializers.ValidationError("Trip cannot be started from its current status.")
            if trip.scheduled_date > timezone.localdate():
                raise serializers.ValidationError("A future trip cannot be started before its scheduled date.")
            self.validate_assignment(trip, timezone.localdate())
            start_odometer = serializer.validated_data["start_odometer"]
            previous_odometer = self._latest_odometer(trip.vehicle)
            if previous_odometer is not None and start_odometer < previous_odometer:
                raise serializers.ValidationError(
                    {"start_odometer": "Start odometer cannot be below the vehicle's latest recorded reading."}
                )
            conflicts = Trip.objects.filter(status=Trip.Status.IN_PROGRESS).filter(
                Q(driver=trip.driver) | Q(vehicle=trip.vehicle)
            ).exclude(pk=trip.pk)
            scheduled_conflicts = Trip.objects.filter(
                scheduled_date=timezone.localdate(),
                status__in=(Trip.Status.SCHEDULED, Trip.Status.ASSIGNED),
            ).filter(Q(driver=trip.driver) | Q(vehicle=trip.vehicle)).exclude(pk=trip.pk)
            with unrestricted_visibility():
                has_conflict = conflicts.exists() or scheduled_conflicts.exists()
            if has_conflict:
                raise serializers.ValidationError("Driver or vehicle already has a conflicting active trip.")

            old_status = trip.status
            trip.status = Trip.Status.IN_PROGRESS
            trip.start_odometer = start_odometer
            trip.departure_time = timezone.now()
            trip.save(
                update_fields=["status", "start_odometer", "departure_time", "updated_at"]
            )
            TripStatusHistory.objects.create(
                trip=trip,
                from_status=old_status,
                to_status=trip.status,
                action="TRIP_STARTED",
                reason="Trip started by the assigned Driver.",
                actor=request.user,
            )
            _record_trip_audit(
                request.user,
                trip,
                "TRIP_STARTED",
                {"status": old_status},
                {"status": trip.status, "start_odometer": start_odometer},
            )
            _update_vehicle_status(
                trip.vehicle,
                Vehicle.Status.ON_TRIP,
                request.user,
                f"Trip {trip.reference} started.",
                "VEHICLE_TRIP_STARTED",
                current_odometer=start_odometer,
            )
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        serializer = TripCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            trip = self._locked_trip(self.get_object().pk)
            self._ensure_assigned_driver(trip, request)
            if trip.status != Trip.Status.IN_PROGRESS:
                raise serializers.ValidationError("Only an active trip can be completed.")
            end_odometer = serializer.validated_data["end_odometer"]
            if trip.start_odometer is None or end_odometer < trip.start_odometer:
                raise serializers.ValidationError(
                    {"end_odometer": "End odometer cannot be less than the trip start reading."}
                )
            old_status = trip.status
            trip.status = Trip.Status.COMPLETED
            trip.end_odometer = end_odometer
            trip.return_time = timezone.now()
            trip.save(
                update_fields=["status", "end_odometer", "return_time", "updated_at"]
            )
            TripStatusHistory.objects.create(
                trip=trip,
                from_status=old_status,
                to_status=trip.status,
                action="TRIP_COMPLETED",
                reason="Trip completed by the assigned Driver.",
                actor=request.user,
            )
            _record_trip_audit(
                request.user,
                trip,
                "TRIP_COMPLETED",
                {"status": old_status, "start_odometer": trip.start_odometer},
                {"status": trip.status, "end_odometer": end_odometer},
            )
            _update_vehicle_status(
                trip.vehicle,
                _vehicle_return_status(trip.vehicle),
                request.user,
                f"Trip {trip.reference} completed.",
                "VEHICLE_TRIP_COMPLETED",
                current_odometer=end_odometer,
            )
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["post"])
    def abort(self, request, pk=None):
        serializer = TripAbortSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"].strip()
        if not reason:
            raise serializers.ValidationError({"reason": "A reason is required."})
        with transaction.atomic():
            trip = self._locked_trip(self.get_object().pk)
            self._ensure_assigned_driver(trip, request)
            if trip.status != Trip.Status.IN_PROGRESS:
                raise serializers.ValidationError("Only an active trip can be aborted by its Driver.")
            end_odometer = serializer.validated_data["end_odometer"]
            if trip.start_odometer is None or end_odometer < trip.start_odometer:
                raise serializers.ValidationError(
                    {"end_odometer": "End odometer cannot be less than the trip start reading."}
                )
            old_status = trip.status
            trip.status = Trip.Status.ABORTED
            trip.abort_reason = reason
            trip.end_odometer = end_odometer
            trip.return_time = timezone.now()
            trip.save(
                update_fields=[
                    "status",
                    "abort_reason",
                    "end_odometer",
                    "return_time",
                    "updated_at",
                ]
            )
            TripStatusHistory.objects.create(
                trip=trip,
                from_status=old_status,
                to_status=trip.status,
                action="TRIP_ABORTED",
                reason=reason,
                actor=request.user,
            )
            _record_trip_audit(
                request.user,
                trip,
                "TRIP_ABORTED",
                {"status": old_status},
                {"status": trip.status, "abort_reason": reason},
                reason,
            )
            _update_vehicle_status(
                trip.vehicle,
                _vehicle_return_status(trip.vehicle),
                request.user,
                f"Trip {trip.reference} aborted: {reason}",
                "VEHICLE_TRIP_ABORTED",
                current_odometer=end_odometer,
            )
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        serializer = TripActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get("reason", "").strip()
        if not reason:
            raise serializers.ValidationError({"reason": "A cancellation reason is required."})
        with transaction.atomic():
            trip = self._locked_trip(self.get_object().pk)
            if trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
                raise serializers.ValidationError("Only a scheduled trip can be cancelled.")
            old_status = trip.status
            trip.status = Trip.Status.CANCELLED
            trip.cancellation_reason = reason
            trip.save(update_fields=["status", "cancellation_reason", "updated_at"])
            TripStatusHistory.objects.create(
                trip=trip,
                from_status=old_status,
                to_status=trip.status,
                action="TRIP_CANCELLED",
                reason=reason,
                actor=request.user,
            )
            _record_trip_audit(
                request.user,
                trip,
                "TRIP_CANCELLED",
                {"status": old_status},
                {"status": trip.status, "cancellation_reason": reason},
                reason,
            )
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["post"], url_path="intervene")
    def intervene(self, request, pk=None):
        serializer = TripAbortSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"].strip()
        if not reason:
            raise serializers.ValidationError({"reason": "An intervention reason is required."})
        with transaction.atomic():
            trip = self._locked_trip(self.get_object().pk)
            if trip.status != Trip.Status.IN_PROGRESS:
                raise serializers.ValidationError("Administrator intervention is only available for active trips.")
            end_odometer = serializer.validated_data["end_odometer"]
            if trip.start_odometer is None or end_odometer < trip.start_odometer:
                raise serializers.ValidationError(
                    {"end_odometer": "End odometer cannot be less than the trip start reading."}
                )
            old_status = trip.status
            trip.status = Trip.Status.ABORTED
            trip.abort_reason = reason
            trip.end_odometer = end_odometer
            trip.return_time = timezone.now()
            trip.save(
                update_fields=[
                    "status",
                    "abort_reason",
                    "end_odometer",
                    "return_time",
                    "updated_at",
                ]
            )
            TripStatusHistory.objects.create(
                trip=trip,
                from_status=old_status,
                to_status=trip.status,
                action="ADMIN_TRIP_INTERVENTION",
                reason=reason,
                actor=request.user,
            )
            _record_trip_audit(
                request.user,
                trip,
                "ADMIN_TRIP_INTERVENTION",
                {"status": old_status},
                {"status": trip.status, "abort_reason": reason},
                reason,
            )
            _update_vehicle_status(
                trip.vehicle,
                _vehicle_return_status(trip.vehicle),
                request.user,
                f"Administrator intervention for trip {trip.reference}: {reason}",
                "VEHICLE_ADMIN_TRIP_INTERVENTION",
                current_odometer=end_odometer,
            )
        return Response(TripSerializer(trip).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        trip = self.get_object()
        return Response(
            TripStatusHistorySerializer(
                trip.status_history.select_related("actor").order_by("occurred_at", "pk"),
                many=True,
            ).data
        )


class TripStopViewSet(viewsets.ModelViewSet):
    queryset = TripStop.objects.select_related("trip").order_by("trip_id", "sequence")
    serializer_class = TripStopSerializer
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]
    filterset_fields = ["trip"]

    def get_permissions(self):
        if self.action in ("list", "retrieve", "arrive", "depart"):
            return [IsActiveUser()]
        return [IsAdministrator()]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMINISTRATOR:
            return super().get_queryset()
        if user.role == User.Role.DRIVER:
            return super().get_queryset().filter(trip__driver=user)
        return super().get_queryset().none()

    @transaction.atomic
    def perform_create(self, serializer):
        trip = Trip.objects.select_for_update().get(pk=serializer.validated_data["trip"].pk)
        if trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
            raise serializers.ValidationError("Stops can only be added before a trip starts.")
        stop = serializer.save()
        _record_trip_audit(
            self.request.user,
            trip,
            "TRIP_STOP_CREATED",
            None,
            {"sequence": stop.sequence, "location": stop.location},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        trip = Trip.objects.select_for_update().get(pk=serializer.instance.trip_id)
        if trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
            raise serializers.ValidationError("Stops can only be edited before a trip starts.")
        before = {"sequence": serializer.instance.sequence, "location": serializer.instance.location}
        stop = serializer.save()
        _record_trip_audit(
            self.request.user,
            trip,
            "TRIP_STOP_UPDATED",
            before,
            {"sequence": stop.sequence, "location": stop.location},
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        if instance.trip.status not in (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED):
            raise serializers.ValidationError("Stops cannot be deleted after a trip starts.")
        trip = instance.trip
        before = {"sequence": instance.sequence, "location": instance.location}
        instance.delete()
        _record_trip_audit(
            self.request.user,
            trip,
            "TRIP_STOP_DELETED",
            before,
            None,
        )

    @action(detail=True, methods=["post"])
    def arrive(self, request, pk=None):
        with transaction.atomic():
            stop = TripStop.objects.select_for_update().select_related("trip").get(
                pk=self.get_object().pk
            )
            if stop.trip.driver_id != request.user.pk:
                raise PermissionDenied("Only the assigned Driver can update this stop.")
            if stop.trip.status != Trip.Status.IN_PROGRESS:
                raise serializers.ValidationError("Stop arrival can only be recorded during an active trip.")
            if stop.actual_arrival:
                raise serializers.ValidationError("Arrival has already been recorded for this stop.")
            stop.actual_arrival = timezone.now()
            stop.save(update_fields=["actual_arrival"])
            _record_trip_audit(
                request.user,
                stop.trip,
                "TRIP_STOP_ARRIVED",
                None,
                {"sequence": stop.sequence, "actual_arrival": stop.actual_arrival.isoformat()},
            )
        return Response(TripStopSerializer(stop).data)

    @action(detail=True, methods=["post"])
    def depart(self, request, pk=None):
        with transaction.atomic():
            stop = TripStop.objects.select_for_update().select_related("trip").get(
                pk=self.get_object().pk
            )
            if stop.trip.driver_id != request.user.pk:
                raise PermissionDenied("Only the assigned Driver can update this stop.")
            if stop.trip.status != Trip.Status.IN_PROGRESS:
                raise serializers.ValidationError("Stop departure can only be recorded during an active trip.")
            if not stop.actual_arrival:
                raise serializers.ValidationError("Record arrival before departure.")
            if stop.actual_departure:
                raise serializers.ValidationError("Departure has already been recorded for this stop.")
            stop.actual_departure = timezone.now()
            stop.save(update_fields=["actual_departure"])
            _record_trip_audit(
                request.user,
                stop.trip,
                "TRIP_STOP_DEPARTED",
                None,
                {"sequence": stop.sequence, "actual_departure": stop.actual_departure.isoformat()},
            )
        return Response(TripStopSerializer(stop).data)
