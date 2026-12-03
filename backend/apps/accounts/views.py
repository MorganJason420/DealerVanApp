from django.contrib.auth import login, logout
from django.core.cache import cache
from django.shortcuts import render
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsAdministrator
from .models import User, normalize_phone
from .serializers import RegistrationSerializer, LoginSerializer, UserSerializer, PasswordChangeSerializer

# Create your views here.
class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, r):
        phone = normalize_phone(r.data.get("phone", ""))
        key = "login:" + phone
        if cache.get(key, 0) >= 5:
            return Response(
                {"detail": "Too many login attempts. Try again later."}, status=429
            )
        s = LoginSerializer(data=r.data)
        if not s.is_valid():
            cache.set(key, cache.get(key, 0) + 1, 300)
            return Response(s.errors, status=400)
        login(r, s.validated_data["user"])
        cache.delete(key)
        return Response(UserSerializer(s.validated_data["user"]).data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, r):
        logout(r)
        return Response({"detail": "Logged out."})


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, r):
        s = PasswordChangeSerializer(data=r.data, context={"request": r})
        s.is_valid(raise_exception=True)
        u = r.user
        u.set_password(s.validated_data["new_password"])
        u.save(update_fields=["password", "updated_at"])
        return Response({"detail": "Password changed."})


class AccountApprovalView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, r, pk):
        try:
            u = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=404)
        if u.pk == r.user.pk:
            return Response(
                {"detail": "Administrators cannot approve their own requests."},
                status=400,
            )
        action = r.data.get("action")
        mapping = {
            "approve": "ACTIVE",
            "reject": "REJECTED",
            "suspend": "SUSPENDED",
            "reactivate": "ACTIVE",
            "deactivate": "DEACTIVATED",
        }
        if action not in mapping:
            return Response({"detail": "Invalid action."}, status=400)
        u.status = mapping[action]
        u.save(update_fields=["status", "updated_at"])
        return Response(UserSerializer(u).data)
