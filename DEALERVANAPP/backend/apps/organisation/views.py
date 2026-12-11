from common.permissions import IsAdministrator
from django.db import transaction
from rest_framework import generics, viewsets
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.fleet.models import (
    Vehicle,
    VehicleDriverAssignment,
    VehicleOutletAssignment,
)

from .models import (
    BrandAmbassadorAssignment,
    County,
    DriverAssignment,
    Outlet,
)
from .serializers import (
    BrandAmbassadorAssignmentSerializer,
    CountySerializer,
    DriverAssignmentSerializer,
    OutletSerializer,
    VehicleDriverAssignmentSerializer,
    VehicleOutletAssignmentSerializer,
)


def _serializer_snapshot(serializer, instance=None):
    return dict(serializer.__class__(instance or serializer.instance).data)


def _record_audit(request, instance, action, before, after, reason=""):
    AuditEvent.objects.create(
        actor=request.user,
        action=action,
        target_table=instance._meta.label_lower,
        target_id=str(instance.pk),
        before=before,
        after=after,
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


class AdministratorModelViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdministrator]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    @transaction.atomic
    def perform_create(self, serializer):
        instance = serializer.save()
        _record_audit(
            self.request,
            instance,
            self.audit_create_action,
            None,
            dict(serializer.data),
        )

    @transaction.atomic
    def perform_update(self, serializer):
        before = _serializer_snapshot(serializer)
        instance = serializer.save()
        _record_audit(
            self.request,
            instance,
            self.audit_update_action,
            before,
            dict(serializer.data),
        )


class CountyViewSet(AdministratorModelViewSet):
    queryset = County.objects.all().order_by("name", "pk")
    serializer_class = CountySerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "code"]
    ordering_fields = ["name", "code", "created_at"]
    audit_create_action = "COUNTY_CREATED"
    audit_update_action = "COUNTY_UPDATED"


class OutletViewSet(AdministratorModelViewSet):
    queryset = Outlet.objects.select_related("county").all().order_by("name", "pk")
    serializer_class = OutletSerializer
    filterset_fields = ["county", "is_active"]
    search_fields = ["name", "code", "address", "county__name", "county__code"]
    ordering_fields = ["name", "code", "created_at"]
    audit_create_action = "OUTLET_CREATED"
    audit_update_action = "OUTLET_UPDATED"


class EffectiveAssignmentViewSet(AdministratorModelViewSet):
    subject_fields = ()
    search_fields = ()
    ordering_fields = ["effective_from", "effective_to", "created_at"]

    def _lock_subjects(self, serializer):
        model = serializer.Meta.model
        subjects = {}
        lock_fields = set(self.subject_fields)
        if any(field.name == "outlet" for field in model._meta.fields):
            lock_fields.add("outlet")
        for field_name in lock_fields:
            related_model = model._meta.get_field(field_name).remote_field.model
            related_objects = [
                getattr(serializer.instance, field_name, None),
                serializer.validated_data.get(field_name),
            ]
            for related_object in related_objects:
                if related_object is not None:
                    subjects[(related_model._meta.label_lower, related_object.pk)] = (
                        related_model,
                        related_object.pk,
                    )
                    if field_name == "outlet":
                        subjects[
                            (related_object.county._meta.label_lower, related_object.county.pk)
                        ] = (related_object.county.__class__, related_object.county.pk)

        for related_model, pk in sorted(
            subjects.values(),
            key=lambda item: (item[0]._meta.label_lower, item[1]),
        ):
            related_model.objects.select_for_update().get(pk=pk)

    @transaction.atomic
    def perform_create(self, serializer):
        self._lock_subjects(serializer)
        serializer.validate(serializer.validated_data)
        instance = serializer.save()
        _record_audit(
            self.request,
            instance,
            self.audit_create_action,
            None,
            dict(serializer.data),
            reason=getattr(instance, "reason", ""),
        )

    @transaction.atomic
    def perform_update(self, serializer):
        before = _serializer_snapshot(serializer)
        self._lock_subjects(serializer)
        serializer.validate(serializer.validated_data)
        instance = serializer.save()
        _record_audit(
            self.request,
            instance,
            self.audit_update_action,
            before,
            dict(serializer.data),
            reason=getattr(instance, "reason", ""),
        )


class BrandAmbassadorAssignmentViewSet(EffectiveAssignmentViewSet):
    queryset = BrandAmbassadorAssignment.objects.select_related(
        "ambassador", "outlet__county"
    ).all()
    serializer_class = BrandAmbassadorAssignmentSerializer
    subject_fields = ("ambassador",)
    filterset_fields = ["ambassador", "outlet"]
    search_fields = [
        "ambassador__full_name",
        "ambassador__phone",
        "outlet__name",
        "outlet__county__name",
    ]
    audit_create_action = "AMBASSADOR_OUTLET_ASSIGNED"
    audit_update_action = "AMBASSADOR_OUTLET_ASSIGNMENT_UPDATED"


class DriverAssignmentViewSet(EffectiveAssignmentViewSet):
    queryset = DriverAssignment.objects.select_related(
        "driver", "outlet__county"
    ).all()
    serializer_class = DriverAssignmentSerializer
    subject_fields = ("driver",)
    filterset_fields = ["driver", "outlet"]
    search_fields = [
        "driver__full_name",
        "driver__phone",
        "outlet__name",
        "outlet__county__name",
    ]
    audit_create_action = "DRIVER_OUTLET_ASSIGNED"
    audit_update_action = "DRIVER_OUTLET_ASSIGNMENT_UPDATED"


class VehicleOutletAssignmentViewSet(EffectiveAssignmentViewSet):
    queryset = VehicleOutletAssignment.objects.select_related(
        "vehicle", "outlet__county"
    ).all()
    serializer_class = VehicleOutletAssignmentSerializer
    subject_fields = ("vehicle",)
    filterset_fields = ["vehicle", "outlet"]
    search_fields = [
        "vehicle__registration_number",
        "outlet__name",
        "outlet__county__name",
    ]
    audit_create_action = "VEHICLE_OUTLET_ASSIGNED"
    audit_update_action = "VEHICLE_OUTLET_ASSIGNMENT_UPDATED"


class VehicleDriverAssignmentViewSet(EffectiveAssignmentViewSet):
    queryset = VehicleDriverAssignment.objects.select_related(
        "vehicle", "driver"
    ).all()
    serializer_class = VehicleDriverAssignmentSerializer
    subject_fields = ("vehicle", "driver")
    filterset_fields = ["vehicle", "driver"]
    search_fields = ["vehicle__registration_number", "driver__full_name", "driver__phone"]
    audit_create_action = "VEHICLE_DRIVER_ASSIGNED"
    audit_update_action = "VEHICLE_DRIVER_ASSIGNMENT_UPDATED"


class AssignmentOptionsView(generics.GenericAPIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        outlets = Outlet.objects.filter(
            is_active=True,
            county__is_active=True,
        ).select_related("county").order_by("county__name", "name")
        ambassadors = User.objects.filter(
            role=User.Role.BRAND_AMBASSADOR,
            status=User.Status.ACTIVE,
            is_active=True,
        ).order_by("full_name", "pk")
        drivers = User.objects.filter(
            role=User.Role.DRIVER,
            status=User.Status.ACTIVE,
            is_active=True,
        ).order_by("full_name", "pk")
        vehicles = Vehicle.objects.exclude(
            status=Vehicle.Status.RETIRED
        ).order_by("registration_number")
        return Response(
            {
                "outlets": [
                    {"id": outlet.pk, "label": f"{outlet.county.name} · {outlet.name}"}
                    for outlet in outlets
                ],
                "ambassadors": [
                    {"id": user.pk, "label": f"{user.full_name} · {user.phone}"}
                    for user in ambassadors
                ],
                "drivers": [
                    {"id": user.pk, "label": f"{user.full_name} · {user.phone}"}
                    for user in drivers
                ],
                "vehicles": [
                    {"id": vehicle.pk, "label": vehicle.registration_number}
                    for vehicle in vehicles
                ],
            }
        )
