from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User, normalize_phone


class RegistrationSerializer(serializers.Serializer):
    phone = serializers.CharField()
    full_name = serializers.CharField(max_length=200)
    role = serializers.ChoiceField(choices=User.Role.choices)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_phone(self, v):
        phone = normalize_phone(v)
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
