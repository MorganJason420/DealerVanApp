from common.permissions import IsActiveUser, IsAdministrator, IsBrandAmbassador
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.models import AuditEvent

from .models import Line, LineAllocation, LineBatch, LineRegistration
from .serializers import (
    AmbassadorInputSerializer,
    BulkAllocationSerializer,
    BulkLineCreateSerializer,
    LineAllocationHistorySerializer,
    LineBatchSerializer,
    LineSerializer,
    RegistrationSerializer,
)


def _record_line_audit(actor, line, action, before, after, reason=""):
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_table=line._meta.label_lower,
        target_id=str(line.pk),
        before=before,
        after=after,
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


def _record_batch_audit(actor, batch, action, before, after):
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_table=batch._meta.label_lower,
        target_id=str(batch.pk),
        before=before,
        after=after,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


def _active_allocation(line):
    return (
        LineAllocation.objects.select_for_update()
        .select_related("ambassador")
        .filter(line=line, effective_to__isnull=True)
        .order_by("-effective_from", "-pk")
        .first()
    )


def _allocation_snapshot(line):
    return {
        "status": line.status,
        "allocated_to": line.allocated_to.pk if line.allocated_to else None,
    }


def _require_active_ambassador(user):
    if (
        user.role != User.Role.BRAND_AMBASSADOR
        or user.status != User.Status.ACTIVE
        or not user.is_active
    ):
        raise serializers.ValidationError({"ambassador": "Select an active Brand Ambassador."})


class LineBatchViewSet(viewsets.ModelViewSet):
    queryset = LineBatch.objects.select_related("imported_by").order_by("-created_at", "-pk")
    serializer_class = LineBatchSerializer
    permission_classes = [IsAdministrator]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    search_fields = ["name", "reference", "notes"]
    ordering_fields = ["name", "reference", "created_at"]

    @transaction.atomic
    def perform_create(self, serializer):
        batch = serializer.save(imported_by=self.request.user)
        _record_batch_audit(
            self.request.user,
            batch,
            "LINE_BATCH_CREATED",
            None,
            {"name": batch.name, "reference": batch.reference},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        batch = serializer.instance
        before = {"name": batch.name, "reference": batch.reference, "notes": batch.notes}
        batch = serializer.save()
        _record_batch_audit(
            self.request.user,
            batch,
            "LINE_BATCH_UPDATED",
            before,
            {"name": batch.name, "reference": batch.reference, "notes": batch.notes},
        )


class LineViewSet(viewsets.ModelViewSet):
    queryset = Line.objects.select_related("batch", "allocated_to").order_by("-created_at", "-pk")
    serializer_class = LineSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    filterset_fields = ["status", "batch", "allocated_to"]
    search_fields = [
        "serial_number",
        "batch__name",
        "batch__reference",
        "allocated_to__full_name",
        "allocated_to__phone",
    ]
    ordering_fields = ["serial_number", "status", "created_at", "updated_at"]

    def get_permissions(self):
        if self.action == "register":
            return [IsBrandAmbassador()]
        if self.action in ("list", "retrieve"):
            return [IsActiveUser()]
        if self.action == "history":
            return [IsAdministrator()]
        return [IsAdministrator()]

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, "role", "")
        if role == User.Role.ADMINISTRATOR:
            return super().get_queryset()
        if role == User.Role.BRAND_AMBASSADOR:
            return super().get_queryset().filter(allocated_to=user)
        return super().get_queryset().none()

    @transaction.atomic
    def perform_create(self, serializer):
        line = serializer.save()
        _record_line_audit(
            self.request.user,
            line,
            "LINE_CREATED",
            None,
            {"serial_number": line.serial_number, "batch": line.batch_id},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        line = serializer.instance
        before = {"serial_number": line.serial_number, "batch": line.batch_id}
        line = serializer.save()
        _record_line_audit(
            self.request.user,
            line,
            "LINE_UPDATED",
            before,
            {"serial_number": line.serial_number, "batch": line.batch_id},
        )

    @action(detail=False, methods=["post"], url_path="bulk-create")
    def bulk_create(self, request):
        serializer = BulkLineCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        batch = serializer.validated_data["batch"]
        serial_numbers = serializer.validated_data["serial_numbers"]
        try:
            with transaction.atomic():
                lines = []
                for serial_number in serial_numbers:
                    line = Line.objects.create(batch=batch, serial_number=serial_number)
                    lines.append(line)
                for line in lines:
                    _record_line_audit(
                        request.user,
                        line,
                        "LINE_CREATED",
                        None,
                        {"serial_number": line.serial_number, "batch": line.batch_id},
                    )
        except IntegrityError as error:
            raise serializers.ValidationError(
                {"serial_numbers": "One or more serial numbers already exist; no lines were added."}
            ) from error
        return Response(LineSerializer(lines, many=True).data, status=201)

    @action(detail=False, methods=["post"], url_path="bulk-allocate")
    def bulk_allocate(self, request):
        serializer = BulkAllocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        line_ids = serializer.validated_data["line_ids"]
        ambassador = serializer.validated_data["ambassador"]
        reason = serializer.validated_data.get("reason", "")
        _require_active_ambassador(ambassador)

        with transaction.atomic():
            lines = list(
                Line.objects.select_for_update()
                .filter(pk__in=line_ids)
                .order_by("pk")
            )
            if len(lines) != len(line_ids):
                raise NotFound("One or more selected lines do not exist.")
            if any(line.status != Line.Status.IN_STOCK or line.allocated_to for line in lines):
                raise serializers.ValidationError("Only unallocated in-stock lines can be allocated.")
            if LineAllocation.objects.filter(line__in=lines, effective_to__isnull=True).exists():
                raise serializers.ValidationError("A selected line already has an active allocation.")

            now = timezone.now()
            LineAllocation.objects.bulk_create(
                [
                    LineAllocation(
                        line=line,
                        ambassador=ambassador,
                        allocated_by=request.user,
                        effective_from=now,
                        reason=reason,
                    )
                    for line in lines
                ]
            )
            for line in lines:
                before = _allocation_snapshot(line)
                line.status = Line.Status.ALLOCATED
                line.allocated_to = ambassador
                line.updated_at = now
                _record_line_audit(
                    request.user,
                    line,
                    "LINE_ALLOCATED",
                    before,
                    _allocation_snapshot(line),
                    reason,
                )
            Line.objects.bulk_update(lines, ["status", "allocated_to", "updated_at"])
        return Response(LineSerializer(lines, many=True).data, status=200)

    @action(detail=True, methods=["post"])
    def allocate(self, request, pk=None):
        serializer = AmbassadorInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ambassador = serializer.validated_data["ambassador"]
        reason = serializer.validated_data.get("reason", "")
        _require_active_ambassador(ambassador)

        with transaction.atomic():
            line = self._locked_line(pk)
            self._assert_in_stock(line)
            now = timezone.now()
            before = _allocation_snapshot(line)
            LineAllocation.objects.create(
                line=line,
                ambassador=ambassador,
                allocated_by=request.user,
                effective_from=now,
                reason=reason,
            )
            line.status = Line.Status.ALLOCATED
            line.allocated_to = ambassador
            line.save(update_fields=["status", "allocated_to", "updated_at"])
            _record_line_audit(
                request.user,
                line,
                "LINE_ALLOCATED",
                before,
                _allocation_snapshot(line),
                reason,
            )
        return Response(LineSerializer(line).data)

    @action(detail=True, methods=["post"])
    def transfer(self, request, pk=None):
        serializer = AmbassadorInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ambassador = serializer.validated_data["ambassador"]
        reason = serializer.validated_data.get("reason", "")
        _require_active_ambassador(ambassador)

        with transaction.atomic():
            line = self._locked_line(pk)
            if line.status not in (Line.Status.ALLOCATED, Line.Status.REGISTERED):
                raise serializers.ValidationError("Only allocated or registered lines can be transferred.")
            if line.allocated_to and line.allocated_to.pk == ambassador.pk:
                raise serializers.ValidationError("The line is already allocated to this Brand Ambassador.")
            allocation = _active_allocation(line)
            if not allocation or not line.allocated_to or allocation.ambassador.pk != line.allocated_to.pk:
                raise serializers.ValidationError(
                    "The line's active allocation history is missing or inconsistent; transfer was not made."
                )

            now = timezone.now()
            before = _allocation_snapshot(line)
            allocation.effective_to = now
            allocation.save(update_fields=["effective_to"])
            LineAllocation.objects.create(
                line=line,
                ambassador=ambassador,
                allocated_by=request.user,
                effective_from=now,
                reason=reason,
            )
            line.allocated_to = ambassador
            line.save(update_fields=["allocated_to", "updated_at"])
            _record_line_audit(
                request.user,
                line,
                "LINE_TRANSFERRED",
                before,
                _allocation_snapshot(line),
                reason,
            )
        return Response(LineSerializer(line).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise serializers.ValidationError({"reason": "A reason is required to deactivate a line."})

        with transaction.atomic():
            line = self._locked_line(pk)
            if line.status == Line.Status.DEACTIVATED:
                raise serializers.ValidationError("This line is already deactivated.")
            allocation = _active_allocation(line)
            if line.allocated_to and (
                not allocation or allocation.ambassador.pk != line.allocated_to.pk
            ):
                raise serializers.ValidationError(
                    "The line's active allocation history is missing or inconsistent; deactivation was not made."
                )

            before = _allocation_snapshot(line)
            now = timezone.now()
            if allocation:
                allocation.effective_to = now
                allocation.save(update_fields=["effective_to"])
            line.status = Line.Status.DEACTIVATED
            line.deactivated_at = now
            line.save(update_fields=["status", "deactivated_at", "updated_at"])
            _record_line_audit(
                request.user,
                line,
                "LINE_DEACTIVATED",
                before,
                _allocation_snapshot(line),
                reason,
            )
        return Response(LineSerializer(line).data)

    @action(detail=False, methods=["post"])
    def register(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serial_number = serializer.validated_data["serial_number"]

        with transaction.atomic():
            line = (
                Line.objects.select_for_update()
                .filter(serial_number=serial_number, allocated_to=request.user)
                .first()
            )
            if not line:
                raise NotFound("No line with this serial number is allocated to your account.")
            if line.status != Line.Status.ALLOCATED:
                raise serializers.ValidationError("Only an allocated, unregistered line can be registered.")
            allocation = _active_allocation(line)
            if not allocation or allocation.ambassador.pk != request.user.pk:
                raise serializers.ValidationError(
                    "The line's active allocation history is missing or inconsistent; registration was not made."
                )
            if LineRegistration.objects.filter(line=line).exists():
                raise serializers.ValidationError("This line already has a registration record.")

            registration = LineRegistration.objects.create(
                line=line,
                registered_by=request.user,
                customer_name=serializer.validated_data.get("customer_name", ""),
                customer_phone=serializer.validated_data.get("customer_phone", ""),
                activation_confirmed=serializer.validated_data["activation_confirmed"],
            )
            before = _allocation_snapshot(line)
            line.status = Line.Status.REGISTERED
            line.activated_at = registration.registered_at
            line.save(update_fields=["status", "activated_at", "updated_at"])
            _record_line_audit(
                request.user,
                line,
                "LINE_REGISTERED",
                before,
                {
                    **_allocation_snapshot(line),
                    "registered_by": request.user.pk,
                    "activation_confirmed": registration.activation_confirmed,
                },
            )
        return Response(LineSerializer(line).data, status=201)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        line = self.get_object()
        allocations = line.allocations.select_related("ambassador", "allocated_by").order_by(
            "effective_from", "pk"
        )
        return Response(LineAllocationHistorySerializer(allocations, many=True).data)

    def _locked_line(self, pk):
        line = self.get_object()
        return Line.objects.select_for_update().get(pk=line.pk)

    @staticmethod
    def _assert_in_stock(line):
        if line.status != Line.Status.IN_STOCK or line.allocated_to:
            raise serializers.ValidationError("Only unallocated in-stock lines can be allocated.")
        if LineAllocation.objects.filter(line=line, effective_to__isnull=True).exists():
            raise serializers.ValidationError("This line already has an active allocation.")
