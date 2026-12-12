import re

from rest_framework import serializers

from apps.accounts.models import User, normalize_phone

from .models import BatchAssignment, Line, LineAllocation, LineBatch, iccid_range, normalize_serial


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


def _person(user):
    if not user:
        return None
    return {"id": user.pk, "full_name": user.full_name, "phone": user.phone, "role": user.role}


class LineBatchSerializer(serializers.ModelSerializer):
    """A box of SIM cards with who holds it and how many are left."""

    holder = serializers.SerializerMethodField()
    deliver_to = serializers.SerializerMethodField()
    counts = serializers.SerializerMethodField()

    class Meta:
        model = LineBatch
        fields = [
            "id",
            "name",
            "reference",
            "box_number",
            "start_serial",
            "end_serial",
            "quantity",
            "activate_by",
            "imported_by",
            "holder",
            "deliver_to",
            "holder_since",
            "counts",
            "notes",
            "created_at",
        ]
        read_only_fields = fields

    def get_holder(self, batch):
        return _person(batch.holder)

    def get_deliver_to(self, batch):
        return _person(batch.deliver_to)

    def get_counts(self, batch):
        total = getattr(batch, "total_count", None)
        if total is None:
            return None
        sold = batch.sold_count
        deactivated = batch.deactivated_count
        return {
            "total": total,
            "sold": sold,
            "deactivated": deactivated,
            "remaining": total - sold - deactivated,
            "in_stock": batch.in_stock_count,
            "allocated": batch.allocated_count,
        }


class LineBatchUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LineBatch
        fields = ["name", "reference", "box_number", "activate_by", "notes"]

    def validate(self, data):
        reference = data.get("reference", self.instance.reference if self.instance else "")
        box_number = data.get("box_number", self.instance.box_number if self.instance else "")
        clash = LineBatch.objects.filter(reference=reference, box_number=box_number)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError({"box_number": "This box is already recorded for that batch."})
        return data


class LineBatchCreateSerializer(serializers.Serializer):
    """Add a box. Give the label's start and end serial, or list the serials."""

    reference = serializers.CharField(max_length=100)
    box_number = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    start_serial = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    end_serial = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    serial_numbers = serializers.ListField(
        child=serializers.CharField(max_length=100), required=False, max_length=5000
    )
    quantity = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=5000)
    activate_by = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, data):
        data["reference"] = data["reference"].strip()
        data["box_number"] = data.get("box_number", "").strip()
        if not data["reference"]:
            raise serializers.ValidationError({"reference": "Enter the batch code from the label."})
        if LineBatch.objects.filter(reference=data["reference"], box_number=data["box_number"]).exists():
            raise serializers.ValidationError({"box_number": "This box has already been added."})

        start = normalize_serial(data.get("start_serial"))
        end = normalize_serial(data.get("end_serial"))
        listed = [normalize_serial(value) for value in data.get("serial_numbers") or []]
        if start or end:
            if not (start and end):
                raise serializers.ValidationError({"end_serial": "Scan both the start and end serial."})
            try:
                serials = iccid_range(start, end)
            except ValueError as exc:
                raise serializers.ValidationError({"start_serial": str(exc)}) from exc
        else:
            serials = [value for value in listed if value]
            if len(set(serials)) != len(serials):
                raise serializers.ValidationError({"serial_numbers": "The list contains duplicate serial numbers."})

        quantity = data.get("quantity")
        if quantity and serials and quantity != len(serials):
            raise serializers.ValidationError(
                {
                    "quantity": (
                        f"The serial range has {len(serials)} SIM cards but the label says {quantity}. "
                        "Check the start and end serial."
                    )
                }
            )
        existing = list(
            Line.objects.filter(serial_number__in=serials).values_list("serial_number", flat=True)[:3]
        )
        if existing:
            raise serializers.ValidationError(
                {"start_serial": f"{len(existing)}+ of these SIM cards are already recorded, e.g. {existing[0]}."}
            )

        name = data.get("name", "").strip()
        if not name:
            name = f"Box {data['box_number']} · {data['reference']}" if data["box_number"] else data["reference"]
        if LineBatch.objects.filter(name=name).exists():
            raise serializers.ValidationError({"name": "A box with this name already exists."})
        data.update(
            {
                "name": name,
                "start_serial": serials[0] if serials and (start or end) else "",
                "end_serial": serials[-1] if serials and (start or end) else "",
                "serials": serials,
                "quantity": len(serials) or (quantity or 0),
            }
        )
        return data


class BatchAssignSerializer(serializers.Serializer):
    holder = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    deliver_to = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")

    @staticmethod
    def _active(user):
        return user.status == User.Status.ACTIVE and user.is_active

    def validate(self, data):
        holder = data["holder"]
        deliver_to = data.get("deliver_to")
        if holder.role not in (User.Role.BRAND_AMBASSADOR, User.Role.DRIVER) or not self._active(holder):
            raise serializers.ValidationError({"holder": "Choose an active Brand Ambassador or Driver."})
        if holder.role == User.Role.DRIVER:
            if not deliver_to:
                raise serializers.ValidationError(
                    {"deliver_to": "Choose the Brand Ambassador the driver is delivering to."}
                )
            if deliver_to.role != User.Role.BRAND_AMBASSADOR or not self._active(deliver_to):
                raise serializers.ValidationError({"deliver_to": "Choose an active Brand Ambassador."})
        else:
            data["deliver_to"] = None
        return data


class BatchAssignmentSerializer(serializers.ModelSerializer):
    holder = serializers.SerializerMethodField()
    deliver_to = serializers.SerializerMethodField()
    assigned_by = serializers.SerializerMethodField()

    class Meta:
        model = BatchAssignment
        fields = [
            "id",
            "holder",
            "purpose",
            "deliver_to",
            "assigned_by",
            "started_at",
            "ended_at",
            "end_reason",
            "reason",
        ]

    def get_holder(self, obj):
        return _person(obj.holder)

    def get_deliver_to(self, obj):
        return _person(obj.deliver_to)

    def get_assigned_by(self, obj):
        return _person(obj.assigned_by)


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
    customer_name = serializers.CharField(max_length=200)
    customer_phone = serializers.CharField(max_length=20)
    activation_confirmed = serializers.BooleanField()

    def validate_serial_number(self, value):
        return normalize_serial(value)

    def validate_customer_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Enter the customer's name.")
        return value

    def validate_customer_phone(self, value):
        phone = normalize_phone(value)
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
            raise serializers.ValidationError("Enter the customer's phone number, e.g. 0712 345 678.")
        return phone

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
