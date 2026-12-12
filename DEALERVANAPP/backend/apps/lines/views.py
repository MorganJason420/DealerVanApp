from common.permissions import IsActiveUser, IsAdministrator, IsBrandAmbassador, IsDriver
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.models import AuditEvent

from .models import BatchAssignment, Line, LineAllocation, LineBatch, LineRegistration
from .serializers import (
    AmbassadorInputSerializer,
    BatchAssignmentSerializer,
    BatchAssignSerializer,
    BulkAllocationSerializer,
    BulkLineCreateSerializer,
    LineAllocationHistorySerializer,
    LineBatchCreateSerializer,
    LineBatchSerializer,
    LineBatchUpdateSerializer,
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


def _assert_not_in_transit(lines):
    batch_ids = {line.batch_id for line in lines}
    if LineBatch.objects.filter(pk__in=batch_ids, holder__role=User.Role.DRIVER).exists():
        raise serializers.ValidationError(
            "A selected SIM card's box is out for delivery with a driver. Wait until it is delivered."
        )


def _require_active_ambassador(user):
    if (
        user.role != User.Role.BRAND_AMBASSADOR
        or user.status != User.Status.ACTIVE
        or not user.is_active
    ):
        raise serializers.ValidationError({"ambassador": "Select an active Brand Ambassador."})


UNSOLD = (Line.Status.IN_STOCK, Line.Status.ALLOCATED)


def _with_counts(queryset):
    return queryset.annotate(
        total_count=Count("lines", distinct=True),
        sold_count=Count("lines", filter=Q(lines__status=Line.Status.REGISTERED), distinct=True),
        deactivated_count=Count("lines", filter=Q(lines__status=Line.Status.DEACTIVATED), distinct=True),
        in_stock_count=Count("lines", filter=Q(lines__status=Line.Status.IN_STOCK), distinct=True),
        allocated_count=Count("lines", filter=Q(lines__status=Line.Status.ALLOCATED), distinct=True),
    )


def _batch_snapshot(batch):
    return {
        "holder": batch.holder_id,
        "deliver_to": batch.deliver_to_id,
    }


def _move_batch(batch, holder, actor, *, deliver_to=None, reason="", end_reason="Reassigned"):
    """Hand a box to a new holder (None = back to the warehouse).

    Unsold SIM cards follow the box: given to a Brand Ambassador they are
    allocated to them to sell; with a Driver or in the warehouse they are in
    stock. Sold and deactivated cards stay where they are. Call inside a
    transaction with `batch` locked.
    """
    now = timezone.now()
    before = _batch_snapshot(batch)
    BatchAssignment.objects.filter(batch=batch, ended_at__isnull=True).update(ended_at=now, end_reason=end_reason)

    selling = holder is not None and holder.role == User.Role.BRAND_AMBASSADOR
    lines = list(Line.objects.select_for_update().filter(batch=batch, status__in=UNSOLD).order_by("pk"))
    open_allocations = {
        allocation.line_id: allocation
        for allocation in LineAllocation.objects.select_for_update().filter(
            line__in=lines, effective_to__isnull=True
        )
    }
    ended, created, changed = [], [], []
    for line in lines:
        allocation = open_allocations.get(line.pk)
        if selling and line.allocated_to_id == holder.pk and line.status == Line.Status.ALLOCATED:
            continue
        if allocation:
            allocation.effective_to = now
            ended.append(allocation)
        if selling:
            created.append(
                LineAllocation(
                    line=line,
                    ambassador=holder,
                    allocated_by=actor,
                    effective_from=now,
                    reason=reason or f"Box {batch.box_number or batch.reference}",
                )
            )
            line.status = Line.Status.ALLOCATED
            line.allocated_to = holder
        else:
            line.status = Line.Status.IN_STOCK
            line.allocated_to = None
        line.updated_at = now
        changed.append(line)
    if ended:
        LineAllocation.objects.bulk_update(ended, ["effective_to"])
    if created:
        LineAllocation.objects.bulk_create(created)
    if changed:
        Line.objects.bulk_update(changed, ["status", "allocated_to", "updated_at"])

    batch.holder = holder
    batch.deliver_to = deliver_to
    batch.holder_since = now if holder else None
    batch.save(update_fields=["holder", "deliver_to", "holder_since"])
    if holder:
        BatchAssignment.objects.create(
            batch=batch,
            holder=holder,
            purpose=BatchAssignment.Purpose.SELL if selling else BatchAssignment.Purpose.DELIVER,
            deliver_to=deliver_to,
            assigned_by=actor,
            started_at=now,
            reason=reason,
        )
    action = "LINE_BATCH_RETURNED" if holder is None else (
        "LINE_BATCH_DELIVERED" if end_reason == "Delivered" else "LINE_BATCH_ASSIGNED"
    )
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_table=batch._meta.label_lower,
        target_id=str(batch.pk),
        before=before,
        after={**_batch_snapshot(batch), "sim_cards_moved": len(changed)},
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )
    return len(changed)


class LineBatchViewSet(viewsets.ModelViewSet):
    """Boxes of SIM cards: add, assign to people, deliver, return, and track."""

    queryset = LineBatch.objects.select_related("imported_by", "holder", "deliver_to").order_by(
        "-created_at", "-pk"
    )
    serializer_class = LineBatchSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    search_fields = ["name", "reference", "box_number", "notes", "start_serial", "end_serial"]
    ordering_fields = ["name", "reference", "box_number", "created_at", "activate_by"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsActiveUser()]
        if self.action == "deliver":
            return [IsDriver()]
        return [IsAdministrator()]

    def get_queryset(self):
        user = self.request.user
        queryset = _with_counts(super().get_queryset())
        role = getattr(user, "role", "")
        if role == User.Role.ADMINISTRATOR:
            holder = self.request.query_params.get("holder", "")
            if holder == "warehouse":
                queryset = queryset.filter(holder__isnull=True)
            elif holder in ("DRIVER", "BRAND_AMBASSADOR"):
                queryset = queryset.filter(holder__role=holder)
            elif holder.isdigit():
                queryset = queryset.filter(holder_id=int(holder))
            return queryset
        if role in (User.Role.BRAND_AMBASSADOR, User.Role.DRIVER):
            return queryset.filter(Q(holder=user) | Q(deliver_to=user))
        return queryset.none()

    def create(self, request, *args, **kwargs):
        serializer = LineBatchCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                batch = LineBatch.objects.create(
                    name=data["name"],
                    reference=data["reference"],
                    box_number=data["box_number"],
                    start_serial=data["start_serial"],
                    end_serial=data["end_serial"],
                    quantity=data["quantity"],
                    activate_by=data.get("activate_by"),
                    notes=data.get("notes", ""),
                    imported_by=request.user,
                )
                Line.objects.bulk_create([Line(batch=batch, serial_number=serial) for serial in data["serials"]])
                _record_batch_audit(
                    request.user,
                    batch,
                    "LINE_BATCH_CREATED",
                    None,
                    {
                        "name": batch.name,
                        "reference": batch.reference,
                        "box_number": batch.box_number,
                        "sim_cards": len(data["serials"]),
                    },
                )
        except IntegrityError as error:
            raise serializers.ValidationError(
                {"start_serial": "Some of these SIM cards or this box were just added by someone else."}
            ) from error
        batch = self.get_queryset().get(pk=batch.pk)
        return Response(LineBatchSerializer(batch).data, status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        batch = self.get_object()
        serializer = LineBatchUpdateSerializer(batch, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            before = {"name": batch.name, "reference": batch.reference, "notes": batch.notes}
            batch = serializer.save()
            _record_batch_audit(
                request.user,
                batch,
                "LINE_BATCH_UPDATED",
                before,
                {"name": batch.name, "reference": batch.reference, "notes": batch.notes},
            )
        return Response(LineBatchSerializer(self.get_queryset().get(pk=batch.pk)).data)

    def _locked(self, pk):
        batch = self.get_object()
        return LineBatch.objects.select_for_update(of=("self",)).select_related("holder", "deliver_to").get(pk=batch.pk)

    @staticmethod
    def _remaining(batch):
        return Line.objects.filter(batch=batch, status__in=UNSOLD).count()

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        serializer = BatchAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        holder = serializer.validated_data["holder"]
        deliver_to = serializer.validated_data.get("deliver_to")
        with transaction.atomic():
            batch = self._locked(pk)
            if not self._remaining(batch):
                raise serializers.ValidationError({"detail": "Every SIM card in this box is sold or deactivated."})
            if batch.holder_id == holder.pk and batch.deliver_to_id == (deliver_to.pk if deliver_to else None):
                raise serializers.ValidationError({"detail": f"{holder.full_name} already has this box."})
            _move_batch(
                batch,
                holder,
                request.user,
                deliver_to=deliver_to,
                reason=serializer.validated_data.get("reason", ""),
            )
        return Response(LineBatchSerializer(self.get_queryset().get(pk=batch.pk)).data)

    @action(detail=True, methods=["post"])
    def deliver(self, request, pk=None):
        with transaction.atomic():
            batch = self._locked(pk)
            if batch.holder_id != request.user.pk:
                raise serializers.ValidationError({"detail": "This box isn't with you."})
            ambassador = batch.deliver_to
            if (
                not ambassador
                or ambassador.role != User.Role.BRAND_AMBASSADOR
                or ambassador.status != User.Status.ACTIVE
                or not ambassador.is_active
            ):
                raise serializers.ValidationError(
                    {"detail": "The Brand Ambassador for this delivery isn't active. Contact your Administrator."}
                )
            _move_batch(
                batch,
                ambassador,
                request.user,
                reason=str(request.data.get("note", "") or "").strip()[:300],
                end_reason="Delivered",
            )
        return Response(LineBatchSerializer(self.get_queryset().filter(pk=batch.pk).first() or batch).data)

    @action(detail=True, methods=["post"], url_path="return")
    def return_to_warehouse(self, request, pk=None):
        with transaction.atomic():
            batch = self._locked(pk)
            if batch.holder_id is None:
                raise serializers.ValidationError({"detail": "This box is already in the warehouse."})
            _move_batch(
                batch,
                None,
                request.user,
                reason=str(request.data.get("reason", "") or "").strip()[:300],
                end_reason="Returned to warehouse",
            )
        return Response(LineBatchSerializer(self.get_queryset().get(pk=batch.pk)).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        batch = self.get_object()
        assignments = batch.assignments.select_related("holder", "deliver_to", "assigned_by")
        return Response(BatchAssignmentSerializer(assignments, many=True).data)

    @action(detail=False, methods=["get"])
    def holders(self, request):
        """Who has what: every holder with their boxes and unsold SIM cards."""
        rows = {}

        def row_for(user):
            if user.pk not in rows:
                rows[user.pk] = {
                    "id": user.pk,
                    "full_name": user.full_name,
                    "phone": user.phone,
                    "role": user.role,
                    "boxes": 0,
                    "remaining": 0,
                    "sold": 0,
                    "incoming_boxes": 0,
                }
            return rows[user.pk]

        boxes = _with_counts(LineBatch.objects.select_related("holder", "deliver_to"))
        warehouse = {"boxes": 0, "remaining": 0}
        totals = {"boxes": 0, "cards": 0, "sold": 0, "remaining": 0, "in_transit": 0}
        for batch in boxes:
            remaining = batch.total_count - batch.sold_count - batch.deactivated_count
            totals["boxes"] += 1
            totals["cards"] += batch.total_count
            totals["sold"] += batch.sold_count
            totals["remaining"] += remaining
            if batch.holder is not None and batch.holder.role == User.Role.DRIVER:
                totals["in_transit"] += 1
            if batch.holder is None:
                warehouse["boxes"] += 1
                warehouse["remaining"] += remaining
                continue
            row = row_for(batch.holder)
            row["boxes"] += 1
            if batch.holder.role == User.Role.DRIVER:
                row["remaining"] += remaining
                if batch.deliver_to:
                    row_for(batch.deliver_to)["incoming_boxes"] += 1

        allocated = (
            Line.objects.filter(status=Line.Status.ALLOCATED, allocated_to__isnull=False)
            .values("allocated_to")
            .annotate(count=Count("pk"))
        )
        sold = LineRegistration.objects.values("registered_by").annotate(count=Count("pk"))
        people = User.objects.in_bulk(
            {item["allocated_to"] for item in allocated} | {item["registered_by"] for item in sold}
        )
        for item in allocated:
            row_for(people[item["allocated_to"]])["remaining"] += item["count"]
        for item in sold:
            user = people[item["registered_by"]]
            if user.pk in rows or user.role == User.Role.BRAND_AMBASSADOR:
                row_for(user)["sold"] += item["count"]

        holders = sorted(rows.values(), key=lambda row: (-row["remaining"], row["full_name"]))
        return Response({"warehouse": warehouse, "holders": holders, "totals": totals})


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
            _assert_not_in_transit(lines)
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
                raise NotFound("This SIM isn't in your boxes. Check the serial, or ask the office if it should be yours.")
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
        data = LineSerializer(line).data
        if line.batch_id:
            box = line.batch
            data["box"] = {
                "id": box.pk,
                "name": box.name,
                "remaining": box.lines.filter(status__in=UNSOLD).count(),
                "sold": box.lines.filter(status=Line.Status.REGISTERED).count(),
            }
        return Response(data, status=201)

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
        _assert_not_in_transit([line])
        if line.status != Line.Status.IN_STOCK or line.allocated_to:
            raise serializers.ValidationError("Only unallocated in-stock lines can be allocated.")
        if LineAllocation.objects.filter(line=line, effective_to__isnull=True).exists():
            raise serializers.ValidationError("This line already has an active allocation.")
