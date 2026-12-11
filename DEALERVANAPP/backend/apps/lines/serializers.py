from rest_framework import serializers

from apps.accounts.models import User

from .models import Line, LineAllocation, LineBatch


class LineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Line
        fields = "__all__"
        read_only_fields = ["status", "allocated_to", "activated_at", "deactivated_at"]

    def validate_serial_number(self, value):
        serial_number = value.strip().upper()
        queryset = Line.objects.filter(serial_number=serial_number)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A line with this serial number already exists.")
        return serial_number


class LineBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = LineBatch
        fields = ["id", "name", "reference", "imported_by", "notes", "created_at"]
        read_only_fields = ["imported_by", "created_at"]


class BulkLineCreateSerializer(serializers.Serializer):
    batch = serializers.PrimaryKeyRelatedField(queryset=LineBatch.objects.all())
    serial_numbers = serializers.ListField(
        child=serializers.CharField(max_length=100, allow_blank=False),
        allow_empty=False,
        max_length=1000,
    )

    def validate_serial_numbers(self, values):
        serial_numbers = [value.strip().upper() for value in values]
        if any(not value for value in serial_numbers):
            raise serializers.ValidationError("Serial numbers cannot be blank.")
        if len(set(serial_numbers)) != len(serial_numbers):
            raise serializers.ValidationError("The list contains duplicate serial numbers.")
        if Line.objects.filter(serial_number__in=serial_numbers).exists():
            raise serializers.ValidationError("One or more serial numbers already exist.")
        return serial_numbers


class AmbassadorInputSerializer(serializers.Serializer):
    ambassador = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def validate_ambassador(self, ambassador):
        if (
            ambassador.role != User.Role.BRAND_AMBASSADOR
            or ambassador.status != User.Status.ACTIVE
            or not ambassador.is_active
        ):
            raise serializers.ValidationError("Select an active Brand Ambassador.")
        return ambassador


class BulkAllocationSerializer(AmbassadorInputSerializer):
    line_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=500,
    )

    def validate_line_ids(self, line_ids):
        if len(set(line_ids)) != len(line_ids):
            raise serializers.ValidationError("A line may only appear once in a bulk allocation.")
        return line_ids


class RegistrationSerializer(serializers.Serializer):
    serial_number = serializers.CharField(max_length=100)
    customer_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    customer_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    activation_confirmed = serializers.BooleanField()

    def validate_serial_number(self, value):
        return value.strip().upper()

    def validate_activation_confirmed(self, value):
        if not value:
            raise serializers.ValidationError("Confirm that the SIM has been activated before registration.")
        return value


class LineAllocationHistorySerializer(serializers.ModelSerializer):
    ambassador_name = serializers.CharField(source="ambassador.full_name", read_only=True)
    allocated_by_name = serializers.CharField(source="allocated_by.full_name", read_only=True)

    class Meta:
        model = LineAllocation
        fields = [
            "id",
            "ambassador",
            "ambassador_name",
            "allocated_by",
            "allocated_by_name",
            "effective_from",
            "effective_to",
            "reason",
            "created_at",
        ]
