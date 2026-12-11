from django.db.models import Q
from rest_framework import serializers

from apps.accounts.models import User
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


class CountySerializer(serializers.ModelSerializer):
    class Meta:
        model = County
        fields = ["id", "name", "code", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class OutletSerializer(serializers.ModelSerializer):
    county_name = serializers.CharField(source="county.name", read_only=True)

    class Meta:
        model = Outlet
        fields = [
            "id",
            "county",
            "county_name",
            "name",
            "code",
            "address",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "county_name", "created_at", "updated_at"]

    def validate(self, attrs):
        county = attrs.get("county", getattr(self.instance, "county", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", True))
        if county and is_active and not county.is_active:
            raise serializers.ValidationError(
                {"county": "An active outlet must belong to an active county."}
            )
        return attrs


class EffectiveAssignmentSerializer(serializers.ModelSerializer):
    overlap_fields = ()
    role = None

    def validate(self, attrs):
        instance = self.instance
        effective_from = attrs.get(
            "effective_from",
            getattr(instance, "effective_from", None),
        )
        effective_to = attrs.get(
            "effective_to",
            getattr(instance, "effective_to", None),
        )
        if effective_from and effective_to and effective_to < effective_from:
            raise serializers.ValidationError(
                {"effective_to": "The end date cannot be before the start date."}
            )

        outlet = attrs.get("outlet", getattr(instance, "outlet", None))
        if outlet and not Outlet.objects.filter(
            pk=outlet.pk,
            is_active=True,
            county__is_active=True,
        ).exists():
            raise serializers.ValidationError(
                {"outlet": "Assignments can only be made to an active outlet in an active county."}
            )

        for field in self.overlap_fields:
            subject = attrs.get(field, getattr(instance, field, None))
            if subject is None:
                continue
            if field in ("ambassador", "driver") and not User.objects.filter(
                pk=subject.pk,
                role=self.role,
                status=User.Status.ACTIVE,
                is_active=True,
            ).exists():
                raise serializers.ValidationError(
                    {field: "Select an active user with the required role."}
                )
            elif field == "vehicle":
                vehicle_is_changing = (
                    instance is None
                    or getattr(instance, f"{field}_id") != subject.pk
                )
                if vehicle_is_changing and subject.status in (
                    Vehicle.Status.UNDER_MAINTENANCE,
                    Vehicle.Status.ON_TRIP,
                    Vehicle.Status.OUT_OF_SERVICE,
                    Vehicle.Status.RETIRED,
                ):
                    raise serializers.ValidationError(
                        {"vehicle": "Vehicles that are unavailable cannot receive new assignments."}
                    )

        if effective_from:
            overlapping = Q(effective_to__isnull=True) | Q(
                effective_to__gte=effective_from
            )
            if effective_to:
                overlapping &= Q(effective_from__lte=effective_to)
            for field in self.overlap_fields:
                subject = attrs.get(field, getattr(instance, field, None))
                if subject is not None:
                    conflicts = self.Meta.model.objects.filter(
                        overlapping,
                        **{field: subject},
                    )
                    if instance:
                        conflicts = conflicts.exclude(pk=instance.pk)
                    if conflicts.exists():
                        raise serializers.ValidationError(
                            "This person or vehicle already has an assignment during the selected dates."
                        )
        return attrs


class BrandAmbassadorAssignmentSerializer(EffectiveAssignmentSerializer):
    ambassador_name = serializers.CharField(source="ambassador.full_name", read_only=True)
    outlet_name = serializers.CharField(source="outlet.name", read_only=True)
    county_name = serializers.CharField(source="outlet.county.name", read_only=True)
    overlap_fields = ("ambassador",)
    role = User.Role.BRAND_AMBASSADOR

    class Meta:
        model = BrandAmbassadorAssignment
        fields = [
            "id",
            "ambassador",
            "ambassador_name",
            "outlet",
            "outlet_name",
            "county_name",
            "effective_from",
            "effective_to",
            "reason",
            "created_at",
        ]
        read_only_fields = ["id", "ambassador_name", "outlet_name", "county_name", "created_at"]


class DriverAssignmentSerializer(EffectiveAssignmentSerializer):
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)
    outlet_name = serializers.CharField(source="outlet.name", read_only=True)
    county_name = serializers.CharField(source="outlet.county.name", read_only=True)
    overlap_fields = ("driver",)
    role = User.Role.DRIVER

    class Meta:
        model = DriverAssignment
        fields = [
            "id",
            "driver",
            "driver_name",
            "outlet",
            "outlet_name",
            "county_name",
            "effective_from",
            "effective_to",
            "reason",
            "created_at",
        ]
        read_only_fields = ["id", "driver_name", "outlet_name", "county_name", "created_at"]


class VehicleOutletAssignmentSerializer(EffectiveAssignmentSerializer):
    vehicle_name = serializers.CharField(source="vehicle.registration_number", read_only=True)
    outlet_name = serializers.CharField(source="outlet.name", read_only=True)
    county_name = serializers.CharField(source="outlet.county.name", read_only=True)
    overlap_fields = ("vehicle",)

    class Meta:
        model = VehicleOutletAssignment
        fields = [
            "id",
            "vehicle",
            "vehicle_name",
            "outlet",
            "outlet_name",
            "county_name",
            "effective_from",
            "effective_to",
            "reason",
            "created_at",
        ]
        read_only_fields = ["id", "vehicle_name", "outlet_name", "county_name", "created_at"]


class VehicleDriverAssignmentSerializer(EffectiveAssignmentSerializer):
    vehicle_name = serializers.CharField(source="vehicle.registration_number", read_only=True)
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)
    overlap_fields = ("vehicle", "driver")
    role = User.Role.DRIVER

    class Meta:
        model = VehicleDriverAssignment
        fields = [
            "id",
            "vehicle",
            "vehicle_name",
            "driver",
            "driver_name",
            "effective_from",
            "effective_to",
            "reason",
            "created_at",
        ]
        read_only_fields = ["id", "vehicle_name", "driver_name", "created_at"]
