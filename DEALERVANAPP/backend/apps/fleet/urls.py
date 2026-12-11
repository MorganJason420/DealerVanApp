import hashlib
from pathlib import PurePath

import magic
from common.permissions import IsActiveUser, IsAdministrator
from common.validators import validate_document
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.audit.models import AuditEvent
from apps.documents.models import Document
from apps.fleet.models import (
    ComplianceRecord,
    IncidentHistory,
    MaintenanceRecord,
    Vehicle,
    VehicleDriverAssignment,
    VehicleIncident,
    VehicleOutletAssignment,
    VehicleStatusHistory,
)


class IsDriverOrAdministrator(IsActiveUser):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role in (
            "DRIVER",
            "ADMINISTRATOR",
        )


def _record_fleet_audit(actor, instance, action, before, after, reason=""):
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


class VehicleSerializer(serializers.ModelSerializer):
    registration_number = serializers.CharField(max_length=30, validators=[])

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "registration_number",
            "make",
            "model",
            "year",
            "vehicle_type",
            "status",
            "current_odometer",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "current_odometer",
            "created_at",
            "updated_at",
        ]

    def validate_registration_number(self, value):
        registration_number = value.strip().upper()
        queryset = Vehicle.objects.filter(registration_number=registration_number)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A vehicle with this registration already exists.")
        return registration_number


class VehicleStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            choice
            for choice in Vehicle.Status.choices
            if choice[0] != Vehicle.Status.ON_TRIP
        ]
    )
    reason = serializers.CharField(max_length=300, allow_blank=False)


class VehicleStatusHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = VehicleStatusHistory
        fields = ["id", "status", "reason", "actor", "actor_name", "occurred_at"]


class MaintenanceSerializer(serializers.ModelSerializer):
    odometer = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    cost = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    vehicle_registration = serializers.CharField(
        source="vehicle.registration_number",
        read_only=True,
    )

    class Meta:
        model = MaintenanceRecord
        fields = [
            "id",
            "vehicle",
            "vehicle_registration",
            "record_type",
            "description",
            "odometer",
            "service_date",
            "next_service_date",
            "cost",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        service_date = attrs.get("service_date", getattr(self.instance, "service_date", None))
        next_service_date = attrs.get(
            "next_service_date",
            getattr(self.instance, "next_service_date", None),
        )
        if service_date and next_service_date and next_service_date < service_date:
            raise serializers.ValidationError(
                {"next_service_date": "The next service date cannot precede the service date."}
            )
        return attrs


class ComplianceSerializer(serializers.ModelSerializer):
    vehicle_registration = serializers.CharField(
        source="vehicle.registration_number",
        read_only=True,
    )

    class Meta:
        model = ComplianceRecord
        fields = [
            "id",
            "vehicle",
            "vehicle_registration",
            "category",
            "reference",
            "issue_date",
            "expiry_date",
            "notes",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        issue_date = attrs.get("issue_date", getattr(self.instance, "issue_date", None))
        expiry_date = attrs.get("expiry_date", getattr(self.instance, "expiry_date", None))
        if issue_date and expiry_date and expiry_date < issue_date:
            raise serializers.ValidationError(
                {"expiry_date": "The expiry date cannot precede the issue date."}
            )
        return attrs


class IncidentSerializer(serializers.ModelSerializer):
    vehicle_registration = serializers.CharField(
        source="vehicle.registration_number",
        read_only=True,
    )
    reporter_name = serializers.CharField(source="reported_by.full_name", read_only=True)

    class Meta:
        model = VehicleIncident
        fields = [
            "id",
            "vehicle",
            "vehicle_registration",
            "reported_by",
            "reporter_name",
            "incident_type",
            "description",
            "occurred_at",
            "location",
            "status",
            "is_serious",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["reported_by", "status", "created_at", "updated_at"]

    def validate_vehicle(self, vehicle):
        request = self.context["request"]
        if request.user.role == "DRIVER":
            today = timezone.localdate()
            if not VehicleDriverAssignment.objects.filter(
                vehicle=vehicle,
                driver=request.user,
                effective_from__lte=today,
            ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today)).exists():
                raise serializers.ValidationError(
                    "You can only report incidents for a vehicle currently assigned to you."
                )
        return vehicle

    def validate_occurred_at(self, value):
        if value > timezone.now():
            raise serializers.ValidationError("An incident cannot have a future occurrence time.")
        return value


class IncidentHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = IncidentHistory
        fields = ["id", "status", "action", "actor", "actor_name", "created_at"]


class IncidentStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=VehicleIncident.Status.choices)
    action = serializers.CharField(max_length=1000, allow_blank=False)


class VehicleViewSet(viewsets.ModelViewSet):
    queryset = Vehicle.objects.order_by("registration_number", "pk")
    serializer_class = VehicleSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    filterset_fields = ["status", "vehicle_type", "make", "model"]
    search_fields = ["registration_number", "make", "model", "vehicle_type"]
    ordering_fields = ["registration_number", "make", "model", "year", "status"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsActiveUser()]
        return [IsAdministrator()]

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
        return super().get_queryset().filter(id__in=active_assignments.values("vehicle_id"))

    @transaction.atomic
    def perform_create(self, serializer):
        vehicle = serializer.save()
        before_after = VehicleSerializer(vehicle).data
        VehicleStatusHistory.objects.create(
            vehicle=vehicle,
            status=vehicle.status,
            reason="Vehicle created.",
            actor=self.request.user,
        )
        _record_fleet_audit(
            self.request.user,
            vehicle,
            "VEHICLE_CREATED",
            None,
            dict(before_after),
        )

    @transaction.atomic
    def perform_update(self, serializer):
        before = dict(VehicleSerializer(serializer.instance).data)
        vehicle = serializer.save()
        _record_fleet_audit(
            self.request.user,
            vehicle,
            "VEHICLE_UPDATED",
            before,
            dict(VehicleSerializer(vehicle).data),
        )

    @action(detail=True, methods=["post"], url_path="set-status")
    def set_status(self, request, pk=None):
        serializer = VehicleStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_status = serializer.validated_data["status"]
        reason = serializer.validated_data["reason"].strip()
        if not reason:
            raise serializers.ValidationError({"reason": "A reason is required."})

        with transaction.atomic():
            vehicle = Vehicle.objects.select_for_update().get(pk=self.get_object().pk)
            current_status = vehicle.status
            allowed_transitions = {
                Vehicle.Status.AVAILABLE: {
                    Vehicle.Status.ASSIGNED,
                    Vehicle.Status.UNDER_MAINTENANCE,
                    Vehicle.Status.OUT_OF_SERVICE,
                    Vehicle.Status.RETIRED,
                },
                Vehicle.Status.ASSIGNED: {
                    Vehicle.Status.AVAILABLE,
                    Vehicle.Status.UNDER_MAINTENANCE,
                    Vehicle.Status.OUT_OF_SERVICE,
                    Vehicle.Status.RETIRED,
                },
                Vehicle.Status.UNDER_MAINTENANCE: {
                    Vehicle.Status.AVAILABLE,
                    Vehicle.Status.ASSIGNED,
                    Vehicle.Status.OUT_OF_SERVICE,
                    Vehicle.Status.RETIRED,
                },
                Vehicle.Status.OUT_OF_SERVICE: {
                    Vehicle.Status.AVAILABLE,
                    Vehicle.Status.ASSIGNED,
                    Vehicle.Status.UNDER_MAINTENANCE,
                    Vehicle.Status.RETIRED,
                },
            }
            if target_status not in allowed_transitions.get(current_status, set()):
                raise serializers.ValidationError(
                    {"status": f"Cannot change vehicle status from {current_status} to {target_status}."}
                )

            today = timezone.localdate()
            active_outlet_assignments = VehicleOutletAssignment.objects.filter(
                vehicle=vehicle,
                effective_from__lte=today,
            ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
            active_driver_assignments = VehicleDriverAssignment.objects.filter(
                vehicle=vehicle,
                effective_from__lte=today,
            ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
            if target_status == Vehicle.Status.ASSIGNED and not active_outlet_assignments.exists():
                raise serializers.ValidationError(
                    {"status": "Assign the vehicle to an active outlet before marking it assigned."}
                )
            if target_status == Vehicle.Status.AVAILABLE and (
                active_outlet_assignments.exists() or active_driver_assignments.exists()
            ):
                raise serializers.ValidationError(
                    {"status": "End active outlet and driver assignments before marking the vehicle available."}
                )
            if target_status == Vehicle.Status.RETIRED and (
                VehicleOutletAssignment.objects.filter(
                    vehicle=vehicle,
                    effective_to__isnull=True,
                ).exists()
                or VehicleDriverAssignment.objects.filter(
                    vehicle=vehicle,
                    effective_to__isnull=True,
                ).exists()
            ):
                raise serializers.ValidationError(
                    {"status": "End open-ended vehicle assignments before retiring the vehicle."}
                )

            if target_status in (
                Vehicle.Status.UNDER_MAINTENANCE,
                Vehicle.Status.OUT_OF_SERVICE,
                Vehicle.Status.RETIRED,
            ):
                from apps.trips.models import Trip

                if Trip.objects.filter(
                    vehicle=vehicle,
                    status__in=("SCHEDULED", "ASSIGNED", "IN_PROGRESS"),
                ).exists():
                    raise serializers.ValidationError(
                        {"status": "Resolve scheduled or active trips before changing this vehicle status."}
                    )

            before = {"status": current_status}
            vehicle.status = target_status
            vehicle.save(update_fields=["status", "updated_at"])
            VehicleStatusHistory.objects.create(
                vehicle=vehicle,
                status=target_status,
                reason=reason,
                actor=request.user,
            )
            _record_fleet_audit(
                request.user,
                vehicle,
                "VEHICLE_STATUS_CHANGED",
                before,
                {"status": target_status},
                reason,
            )
        return Response(VehicleSerializer(vehicle).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        vehicle = self.get_object()
        outlet_assignments = vehicle.outlet_assignments.select_related("outlet").order_by(
            "effective_from", "pk"
        )
        driver_assignments = vehicle.driver_assignments.select_related("driver").order_by(
            "effective_from", "pk"
        )
        return Response(
            {
                "status_history": VehicleStatusHistorySerializer(
                    vehicle.status_history.select_related("actor").order_by("occurred_at", "pk"),
                    many=True,
                ).data,
                "outlet_assignments": [
                    {
                        "outlet": item.outlet.name,
                        "effective_from": item.effective_from,
                        "effective_to": item.effective_to,
                        "reason": item.reason,
                    }
                    for item in outlet_assignments
                ],
                "driver_assignments": [
                    {
                        "driver": item.driver.full_name,
                        "effective_from": item.effective_from,
                        "effective_to": item.effective_to,
                        "reason": item.reason,
                    }
                    for item in driver_assignments
                ],
                "maintenance_records": MaintenanceSerializer(
                    vehicle.maintenance_records.order_by("-service_date", "-pk"),
                    many=True,
                ).data,
                "compliance_records": ComplianceSerializer(
                    vehicle.compliance_records.order_by("-expiry_date", "-pk"),
                    many=True,
                ).data,
            }
        )


class MaintenanceViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceRecord.objects.select_related("vehicle").order_by(
        "-service_date", "-pk"
    )
    serializer_class = MaintenanceSerializer
    permission_classes = [IsAdministrator]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["vehicle", "record_type"]
    search_fields = ["vehicle__registration_number", "description"]
    ordering_fields = ["service_date", "next_service_date", "cost", "created_at"]

    @transaction.atomic
    def perform_create(self, serializer):
        record = serializer.save()
        _record_fleet_audit(
            self.request.user,
            record,
            "VEHICLE_MAINTENANCE_RECORDED",
            None,
            dict(serializer.data),
        )


class ComplianceViewSet(viewsets.ModelViewSet):
    queryset = ComplianceRecord.objects.select_related("vehicle").order_by(
        "expiry_date", "pk"
    )
    serializer_class = ComplianceSerializer
    permission_classes = [IsAdministrator]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["vehicle", "category"]
    search_fields = ["vehicle__registration_number", "reference", "notes"]
    ordering_fields = ["issue_date", "expiry_date", "category", "created_at"]

    @transaction.atomic
    def perform_create(self, serializer):
        record = serializer.save()
        _record_fleet_audit(
            self.request.user,
            record,
            "VEHICLE_COMPLIANCE_RECORDED",
            None,
            dict(serializer.data),
        )

    @action(detail=False, methods=["get"], url_path="expiring")
    def expiring(self, request):
        raw_days = request.query_params.get("days", "30")
        try:
            days = int(raw_days)
        except ValueError as error:
            raise serializers.ValidationError({"days": "Provide a whole number from 0 to 365."}) from error
        if days < 0 or days > 365:
            raise serializers.ValidationError({"days": "Provide a whole number from 0 to 365."})
        deadline = timezone.localdate() + timezone.timedelta(days=days)
        records = self.get_queryset().filter(expiry_date__lte=deadline)
        return Response(ComplianceSerializer(records, many=True).data)


class IncidentViewSet(viewsets.ModelViewSet):
    queryset = VehicleIncident.objects.select_related(
        "vehicle", "reported_by"
    ).prefetch_related("history__actor")
    serializer_class = IncidentSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    filterset_fields = ["vehicle", "incident_type", "status", "is_serious"]
    search_fields = ["vehicle__registration_number", "description", "location", "reported_by__full_name"]
    ordering_fields = ["occurred_at", "created_at", "status"]

    def get_permissions(self):
        if self.action in (
            "list",
            "retrieve",
            "history",
            "attachments",
            "upload_attachment",
            "download_attachment",
        ):
            return [IsActiveUser()]
        if self.action == "create":
            return [IsDriverOrAdministrator()]
        if self.action == "set_status":
            return [IsAdministrator()]
        return [IsAdministrator()]

    def get_queryset(self):
        user = self.request.user
        if user.role == "ADMINISTRATOR":
            return super().get_queryset()
        if user.role == "DRIVER":
            return super().get_queryset().filter(reported_by=user)
        return super().get_queryset().none()

    @transaction.atomic
    def perform_create(self, serializer):
        incident = serializer.save(reported_by=self.request.user)
        IncidentHistory.objects.create(
            incident=incident,
            status=incident.status,
            action="Incident reported.",
            actor=self.request.user,
        )
        _record_fleet_audit(
            self.request.user,
            incident,
            "VEHICLE_INCIDENT_REPORTED",
            None,
            {"status": incident.status, "vehicle": incident.vehicle_id},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        before = dict(IncidentSerializer(serializer.instance).data)
        incident = serializer.save()
        _record_fleet_audit(
            self.request.user,
            incident,
            "VEHICLE_INCIDENT_UPDATED",
            before,
            dict(IncidentSerializer(incident).data),
        )

    @action(detail=True, methods=["post"], url_path="set-status")
    def set_status(self, request, pk=None):
        serializer = IncidentStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action_text = serializer.validated_data["action"].strip()
        target_status = serializer.validated_data["status"]
        if not action_text:
            raise serializers.ValidationError({"action": "Provide the action taken."})
        transitions = {
            VehicleIncident.Status.REPORTED: {
                VehicleIncident.Status.UNDER_REVIEW,
                VehicleIncident.Status.ACTION_REQUIRED,
                VehicleIncident.Status.RESOLVED,
                VehicleIncident.Status.CLOSED,
            },
            VehicleIncident.Status.UNDER_REVIEW: {
                VehicleIncident.Status.ACTION_REQUIRED,
                VehicleIncident.Status.RESOLVED,
                VehicleIncident.Status.CLOSED,
            },
            VehicleIncident.Status.ACTION_REQUIRED: {
                VehicleIncident.Status.UNDER_REVIEW,
                VehicleIncident.Status.RESOLVED,
                VehicleIncident.Status.CLOSED,
            },
            VehicleIncident.Status.RESOLVED: {VehicleIncident.Status.CLOSED},
        }
        with transaction.atomic():
            incident = VehicleIncident.objects.select_for_update().get(
                pk=self.get_object().pk
            )
            previous_status = incident.status
            if target_status not in transitions.get(previous_status, set()):
                raise serializers.ValidationError(
                    {"status": f"Cannot change incident status from {previous_status} to {target_status}."}
                )
            incident.status = target_status
            incident.save(update_fields=["status", "updated_at"])
            IncidentHistory.objects.create(
                incident=incident,
                status=target_status,
                action=action_text,
                actor=request.user,
            )
            _record_fleet_audit(
                request.user,
                incident,
                "VEHICLE_INCIDENT_STATUS_CHANGED",
                {"status": previous_status},
                {"status": target_status},
                action_text,
            )
        return Response(IncidentSerializer(incident).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        incident = self.get_object()
        return Response(
            IncidentHistorySerializer(
                incident.history.select_related("actor").order_by("created_at", "pk"),
                many=True,
            ).data
        )

    @action(detail=True, methods=["get"])
    def attachments(self, request, pk=None):
        incident = self.get_object()
        documents = Document.objects.filter(
            incident=incident,
            is_deleted=False,
        ).order_by("created_at", "pk")
        return Response(
            [
                {
                    "id": document.pk,
                    "title": document.title,
                    "filename": PurePath(document.file.name).name,
                    "category": document.category,
                    "size": document.size,
                    "mime_type": document.mime_type,
                    "created_at": document.created_at,
                }
                for document in documents
            ]
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="attachments/upload",
        parser_classes=[MultiPartParser, FormParser],
    )
    @transaction.atomic
    def upload_attachment(self, request, pk=None):
        incident = self.get_object()
        uploaded = request.FILES.get("file")
        if not uploaded:
            raise serializers.ValidationError({"file": "Select an attachment to upload."})
        try:
            validate_document(uploaded)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"file": error.messages}) from error

        title = str(request.data.get("title", uploaded.name)).strip()[:200]
        if not title:
            raise serializers.ValidationError({"title": "Provide a title for this attachment."})
        uploaded.seek(0)
        checksum = hashlib.sha256(uploaded.read()).hexdigest()
        uploaded.seek(0)
        mime_type = magic.from_buffer(uploaded.read(2048), mime=True)
        uploaded.seek(0)
        document = Document.objects.create(
            title=title,
            category="INCIDENT_ATTACHMENT",
            file=uploaded,
            mime_type=mime_type,
            size=uploaded.size,
            checksum=checksum,
            uploaded_by=request.user,
            incident=incident,
        )
        _record_fleet_audit(
            request.user,
            incident,
            "INCIDENT_ATTACHMENT_UPLOADED",
            None,
            {"document_id": document.pk, "title": document.title},
        )
        return Response(
            {
                "id": document.pk,
                "title": document.title,
                "filename": PurePath(document.file.name).name,
                "category": document.category,
                "size": document.size,
                "mime_type": document.mime_type,
                "created_at": document.created_at,
            },
            status=201,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path=r"attachments/(?P<document_id>[^/.]+)/download",
    )
    def download_attachment(self, request, pk=None, document_id=None):
        incident = self.get_object()
        try:
            document = Document.objects.get(
                pk=document_id,
                incident=incident,
                is_deleted=False,
            )
        except Document.DoesNotExist as error:
            raise NotFound("Incident attachment not found.") from error
        document.file.open("rb")
        return FileResponse(
            document.file,
            as_attachment=True,
            filename=PurePath(document.file.name).name,
            content_type=document.mime_type or "application/octet-stream",
        )


router = DefaultRouter()
router.register("vehicles", VehicleViewSet)
router.register("maintenance", MaintenanceViewSet)
router.register("compliance", ComplianceViewSet)
router.register("incidents", IncidentViewSet)
urlpatterns = router.urls
