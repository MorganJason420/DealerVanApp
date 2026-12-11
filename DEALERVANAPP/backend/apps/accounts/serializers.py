import re

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.audit.models import AuditEvent

from .models import User, normalize_phone


class AdminUserFilterSerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, max_length=200)
    role = serializers.ChoiceField(required=False, choices=User.Role.choices)
    status = serializers.ChoiceField(required=False, choices=User.Status.choices)


class AccountApprovalSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=[
            ("approve", "Approve"),
            ("reject", "Reject"),
            ("suspend", "Suspend"),
            ("reactivate", "Reactivate"),
            ("deactivate", "Deactivate"),
        ]
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class AdminUserSerializer(serializers.ModelSerializer):
    organization = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "phone",
            "role",
            "status",
            "created_at",
            "updated_at",
            "organization",
        ]
        read_only_fields = fields

    def get_organization(self, user):
        if user.role == User.Role.BRAND_AMBASSADOR:
            assignments = getattr(user, "_admin_active_ambassador_assignments", [])
        elif user.role == User.Role.DRIVER:
            assignments = getattr(user, "_admin_active_driver_assignments", [])
        else:
            assignments = []

        if not assignments:
            return None

        assignment = assignments[0]
        return {
            "county": assignment.outlet.county.name,
            "outlet": assignment.outlet.name,
            "effective_from": assignment.effective_from.isoformat(),
            "effective_to": (
                assignment.effective_to.isoformat()
                if assignment.effective_to
                else None
            ),
        }


class AccountHistoryActorSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "full_name", "role"]


class AccountHistorySerializer(serializers.ModelSerializer):
    actor = AccountHistoryActorSerializer(read_only=True)
    previous_status = serializers.SerializerMethodField()
    new_status = serializers.SerializerMethodField()

    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "action",
            "actor",
            "created_at",
            "reason",
            "previous_status",
            "new_status",
        ]
        read_only_fields = fields

    def get_previous_status(self, event):
        return (event.before or {}).get("status")

    def get_new_status(self, event):
        return (event.after or {}).get("status")


class RegistrationSerializer(serializers.Serializer):
    phone = serializers.CharField()
    full_name = serializers.CharField(max_length=200)
    role = serializers.ChoiceField(choices=User.Role.choices)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_phone(self, v):
        phone = normalize_phone(v)
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
            raise serializers.ValidationError(
                "Enter a valid international phone number."
            )
        if User.objects.filter(phone=phone).exists():
            raise serializers.ValidationError("A user with this phone number already exists.")
        return phone

    def validate(self, data):
        if data["password"] != data["password_confirmation"]:
            raise serializers.ValidationError({"password_confirmation": "Passwords do not match."})
        minimum = 12 if data["role"] == "ADMINISTRATOR" else 8
        if len(data["password"]) < minimum:
            raise serializers.ValidationError({"password": f"Password must be at least {minimum} characters."})
        try:
            validate_password(data["password"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return data

    def create(self, data):
        data.pop("password_confirmation")
        return User.objects.create_user(status=User.Status.PENDING, **data)


class AdminUserCreateSerializer(RegistrationSerializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def create(self, data):
        data.pop("reason", None)
        return super().create(data)


class LoginSerializer(serializers.Serializer):
    phone = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        user = authenticate(phone=normalize_phone(data["phone"]), password=data["password"])
        if not user:
            raise serializers.ValidationError("Invalid phone number or password.")
        if user.status != User.Status.ACTIVE:
            raise serializers.ValidationError("This account is not active.")
        data["user"] = user
        return data


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "phone", "full_name", "role", "status", "created_at", "updated_at"]
        read_only_fields = fields


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    confirmation = serializers.CharField(write_only=True)

    def validate(self, data):
        u = self.context["request"].user
        if not u.check_password(data["current_password"]):
            raise serializers.ValidationError({"current_password": "Incorrect password."})
        if data["new_password"] != data["confirmation"]:
            raise serializers.ValidationError({"confirmation": "Passwords do not match."})
        minimum = 12 if u.role == "ADMINISTRATOR" else 8
        if len(data["new_password"]) < minimum:
            raise serializers.ValidationError({"new_password": f"Password must be at least {minimum} characters."})
        return data


class AdministratorPasswordResetSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)
    reason = serializers.CharField(max_length=500)

    def validate(self, data):
        user = self.context["user"]
        if data["password"] != data["password_confirmation"]:
            raise serializers.ValidationError(
                {"password_confirmation": "Passwords do not match."}
            )
        minimum = 12 if user.role == User.Role.ADMINISTRATOR else 8
        if len(data["password"]) < minimum:
            raise serializers.ValidationError(
                {"password": f"Password must be at least {minimum} characters."}
            )
        try:
            validate_password(data["password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        if not data["reason"].strip():
            raise serializers.ValidationError(
                {"reason": "A reason is required for password recovery."}
            )
        return data


class PasswordResetLinkConfirmSerializer(serializers.Serializer):
    """Set a new password from a one-time reset link an Administrator shared."""

    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, data):
        user = self.context["user"]
        if data["password"] != data["password_confirmation"]:
            raise serializers.ValidationError(
                {"password_confirmation": "Passwords do not match."}
            )
        minimum = 12 if user.role == User.Role.ADMINISTRATOR else 8
        if len(data["password"]) < minimum:
            raise serializers.ValidationError(
                {"password": f"Password must be at least {minimum} characters."}
            )
        try:
            validate_password(data["password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return data
