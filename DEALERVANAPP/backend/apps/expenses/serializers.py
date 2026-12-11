import re
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from apps.fleet.models import VehicleOutletAssignment
from apps.organisation.models import Outlet

from .models import AirtimeTransaction, Expense, FuelTransaction


class FuelTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FuelTransaction
        fields = ["liters", "price_per_liter", "odometer"]


class AirtimeTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AirtimeTransaction
        fields = ["recipient_phone", "network"]


class ExpenseSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    vehicle_registration = serializers.CharField(
        source="vehicle.registration_number",
        read_only=True,
        allow_null=True,
    )
    outlet_name = serializers.CharField(
        source="outlet.name",
        read_only=True,
        allow_null=True,
    )
    fuel_liters = serializers.DecimalField(
        max_digits=10,
        decimal_places=3,
        min_value=Decimal("0.001"),
        required=False,
        write_only=True,
    )
    fuel_price_per_liter = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        write_only=True,
    )
    fuel_odometer = serializers.IntegerField(min_value=0, required=False, allow_null=True, write_only=True)
    airtime_recipient_phone = serializers.CharField(max_length=20, required=False, write_only=True)
    airtime_network = serializers.CharField(max_length=50, required=False, write_only=True)
    fuel_details = FuelTransactionSerializer(read_only=True)
    airtime_details = AirtimeTransactionSerializer(read_only=True)

    class Meta:
        model = Expense
        fields = [
            "id",
            "amount",
            "date",
            "category",
            "description",
            "vehicle",
            "outlet",
            "receipt",
            "created_by",
            "is_void",
            "void_reason",
            "replaced_by",
            "created_at",
            "updated_at",
            "vehicle_registration",
            "outlet_name",
            "fuel_liters",
            "fuel_price_per_liter",
            "fuel_odometer",
            "airtime_recipient_phone",
            "airtime_network",
            "fuel_details",
            "airtime_details",
        ]
        read_only_fields = [
            "created_by",
            "is_void",
            "void_reason",
            "replaced_by",
            "created_at",
            "updated_at",
            "fuel_details",
            "airtime_details",
        ]

    def validate(self, attrs):
        category = attrs.get("category", getattr(self.instance, "category", None))
        date = attrs.get("date", getattr(self.instance, "date", timezone.localdate()))
        vehicle = attrs.get("vehicle", getattr(self.instance, "vehicle", None))
        outlet = attrs.get("outlet", getattr(self.instance, "outlet", None))
        amount = attrs.get("amount", getattr(self.instance, "amount", None))

        if date and date > timezone.localdate():
            raise serializers.ValidationError({"date": "An expense date cannot be in the future."})

        if category in (
            Expense.Category.FUEL,
            Expense.Category.MAINTENANCE,
            Expense.Category.COMPLIANCE,
        ):
            if not vehicle:
                raise serializers.ValidationError({"vehicle": "Select a vehicle for this expense category."})
            if not outlet:
                raise serializers.ValidationError({"outlet": "Select the outlet responsible for this expense."})
        if outlet and not Outlet.objects.filter(pk=outlet.pk).exists():
            raise serializers.ValidationError({"outlet": "Select a valid outlet."})
        if vehicle and outlet and date:
            is_assigned = VehicleOutletAssignment.objects.filter(
                vehicle=vehicle,
                outlet=outlet,
                effective_from__lte=date,
            ).filter(
                Q(effective_to__isnull=True) | Q(effective_to__gte=date)
            ).exists()
            if not is_assigned:
                raise serializers.ValidationError(
                    {"outlet": "The vehicle must be assigned to this outlet on the expense date."}
                )

        if category == Expense.Category.FUEL:
            liters = attrs.get("fuel_liters")
            price = attrs.get("fuel_price_per_liter")
            if liters is None or price is None:
                raise serializers.ValidationError(
                    {"fuel_liters": "Fuel expenses require liters and price per liter."}
                )
            expected_amount = (liters * price).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
            if amount is not None and amount != expected_amount:
                raise serializers.ValidationError(
                    {"amount": "Fuel amount must equal liters multiplied by price per liter."}
                )
        elif category == Expense.Category.AIRTIME:
            phone = attrs.get("airtime_recipient_phone", "").strip()
            network = attrs.get("airtime_network", "").strip()
            if not phone or not re.fullmatch(r"\+?[1-9][0-9]{7,14}", phone):
                raise serializers.ValidationError(
                    {"airtime_recipient_phone": "Enter a valid international recipient phone number."}
                )
            if not network:
                raise serializers.ValidationError({"airtime_network": "Provide the mobile network."})
            attrs["airtime_recipient_phone"] = phone
            attrs["airtime_network"] = network
        return attrs

    def create(self, validated_data):
        fuel_liters = validated_data.pop("fuel_liters", None)
        fuel_price = validated_data.pop("fuel_price_per_liter", None)
        fuel_odometer = validated_data.pop("fuel_odometer", None)
        airtime_phone = validated_data.pop("airtime_recipient_phone", None)
        airtime_network = validated_data.pop("airtime_network", None)
        expense = Expense.objects.create(**validated_data)
        if expense.category == Expense.Category.FUEL:
            FuelTransaction.objects.create(
                expense=expense,
                liters=fuel_liters,
                price_per_liter=fuel_price,
                odometer=fuel_odometer,
            )
        elif expense.category == Expense.Category.AIRTIME:
            AirtimeTransaction.objects.create(
                expense=expense,
                recipient_phone=airtime_phone,
                network=airtime_network,
            )
        return expense


class ExpenseReplacementSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, allow_blank=False)
    replacement = ExpenseSerializer()

    def validate_reason(self, value):
        reason = value.strip()
        if not reason:
            raise serializers.ValidationError("Provide a reason for replacing the expense.")
        return reason
