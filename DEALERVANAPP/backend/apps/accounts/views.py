from common.permissions import IsActiveUser, IsAdministrator
from django.contrib.auth import login, logout, update_session_auth_hash
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view
from rest_framework.decorators import permission_classes as drf_permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditEvent
from apps.organisation.models import BrandAmbassadorAssignment, DriverAssignment

from .models import User, normalize_phone
from .serializers import (
    AccountApprovalSerializer,
    AccountHistorySerializer,
    AdministratorPasswordResetSerializer,
    AdminUserCreateSerializer,
    AdminUserFilterSerializer,
    AdminUserSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    RegistrationSerializer,
    UserSerializer,
)


def _record_account_history(
    user,
    action,
    actor=None,
    previous_status=None,
    reason="",
):
    AuditEvent.objects.create(
        actor=actor if actor and actor.is_authenticated else None,
        action=action,
        target_table=User._meta.label_lower,
        target_id=str(user.pk),
        before={"status": previous_status} if previous_status else None,
        after={"status": user.status, "role": user.role},
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


def _administrator_user_queryset():
    today = timezone.localdate()
    current_assignments = (
        BrandAmbassadorAssignment.objects.filter(effective_from__lte=today)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
        .select_related("outlet__county")
        .order_by("-effective_from", "-pk")
    )
    current_driver_assignments = (
        DriverAssignment.objects.filter(effective_from__lte=today)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
        .select_related("outlet__county")
        .order_by("-effective_from", "-pk")
    )
    return User.objects.prefetch_related(
        Prefetch(
            "ambassador_assignments",
            queryset=current_assignments,
            to_attr="_admin_active_ambassador_assignments",
        ),
        Prefetch(
            "driver_assignments",
            queryset=current_driver_assignments,
            to_attr="_admin_active_driver_assignments",
        ),
    )


# Create your views here.
@api_view(['GET'])
@drf_permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf_token_view(request):
    """Return CSRF token for browser-side requests.

    This view ensures the CSRF cookie is set on the client and returns
    the CSRF token value for inclusion in POST/PATCH/DELETE requests.
    """
    token = get_token(request)
    return Response({"csrfToken": token})


class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]

    @transaction.atomic
    def perform_create(self, serializer):
        if serializer.validated_data["role"] == User.Role.ADMINISTRATOR:
            raise ValidationError(
                {"role": "Administrator accounts can only be created by an Administrator."}
            )
        user = serializer.save()
        _record_account_history(user, "ACCOUNT_REGISTERED", self.request.user)


class AdminUserListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = AdminUserSerializer

    def get_queryset(self):
        query_data = {}
        for key in ("search", "role", "status"):
            value = self.request.query_params.get(key)
            if value not in (None, ""):
                query_data[key] = value

        filters = AdminUserFilterSerializer(data=query_data)
        filters.is_valid(raise_exception=True)
        validated = filters.validated_data

        queryset = _administrator_user_queryset().order_by("-created_at", "-pk")
        if validated.get("search"):
            search = validated["search"]
            search_query = Q(full_name__icontains=search) | Q(phone__icontains=search)
            normalized_phone = normalize_phone(search)
            if normalized_phone and normalized_phone != search:
                search_query |= Q(phone__icontains=normalized_phone)
            queryset = queryset.filter(search_query)
        if validated.get("role"):
            queryset = queryset.filter(role=validated["role"])
        if validated.get("status"):
            queryset = queryset.filter(status=validated["status"])
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = AdminUserCreateSerializer(
            data=request.data,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get("reason", "")
        phone = serializer.validated_data["phone"]
        try:
            with transaction.atomic():
                user = serializer.save()
                _record_account_history(
                    user,
                    "ACCOUNT_CREATED_BY_ADMIN",
                    request.user,
                    reason=reason,
                )
        except IntegrityError as exc:
            if User.objects.filter(phone=phone).exists():
                raise ValidationError(
                    {"phone": "A user with this phone number already exists."}
                ) from exc
            raise

        response_data = AdminUserSerializer(user).data
        return Response(
            response_data,
            status=201,
            headers=self.get_success_headers(response_data),
        )


class AdminUserDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = AdminUserSerializer
    queryset = User.objects.all()

    def get_queryset(self):
        return _administrator_user_queryset()


class AdminUserHistoryView(generics.ListAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = AccountHistorySerializer

    def get_queryset(self):
        user_id = self.kwargs["pk"]
        if not User.objects.filter(pk=user_id).exists():
            raise NotFound("User not found.")
        return (
            AuditEvent.objects.filter(
                target_table=User._meta.label_lower,
                target_id=str(user_id),
            )
            .select_related("actor")
            .order_by("-created_at", "-pk")
        )


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, r):
        phone = normalize_phone(r.data.get("phone", ""))
        key = "login:" + phone
        if cache.get(key, 0) >= 5:
            return Response({"detail": "Too many login attempts. Try again later."}, status=429)
        s = LoginSerializer(data=r.data)
        if not s.is_valid():
            cache.set(key, cache.get(key, 0) + 1, 300)
            return Response(s.errors, status=400)
        login(r, s.validated_data["user"])
        cache.delete(key)
        return Response(UserSerializer(s.validated_data["user"]).data)


class _SessionAuthenticationWithoutCsrf(SessionAuthentication):
    """Session auth that skips DRF's CSRF check. Only used for logout."""

    def enforce_csrf(self, request):
        return None


class LogoutView(APIView):
    """End the session. Always succeeds, so a user can never get stuck signed in.

    Logout is deliberately exempt from CSRF and from the signed-in requirement:
    an expired session or a stale CSRF token must not leave the browser holding
    a live session. The worst a forged request can do is sign someone out.
    """

    authentication_classes = [_SessionAuthenticationWithoutCsrf]
    permission_classes = [AllowAny]

    def post(self, r):
        logout(r)
        return Response({"detail": "Logged out."})


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsActiveUser]

    def get_object(self):
        return self.request.user


class PasswordChangeView(APIView):
    permission_classes = [IsActiveUser]

    def post(self, r):
        s = PasswordChangeSerializer(data=r.data, context={"request": r})
        s.is_valid(raise_exception=True)
        u = r.user
        with transaction.atomic():
            u.set_password(s.validated_data["new_password"])
            u.save(update_fields=["password", "updated_at"])
            AuditEvent.objects.create(
                actor=u,
                action="ACCOUNT_PASSWORD_CHANGED",
                target_table=User._meta.label_lower,
                target_id=str(u.pk),
                before={"status": u.status, "role": u.role},
                after={"status": u.status, "role": u.role},
                classification=AuditEvent.Classification.ADMINISTRATION,
                success=True,
            )
        update_session_auth_hash(r, u)
        return Response({"detail": "Password changed."})


class AdministratorPasswordResetView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        with transaction.atomic():
            try:
                user = User.objects.select_for_update().get(pk=pk)
            except User.DoesNotExist as exc:
                raise NotFound("User not found.") from exc
            if user.pk == request.user.pk:
                raise ValidationError(
                    {"detail": "Use the authenticated password-change workflow for your own account."}
                )
            serializer = AdministratorPasswordResetSerializer(
                data=request.data,
                context={"user": user},
            )
            serializer.is_valid(raise_exception=True)
            user.set_password(serializer.validated_data["password"])
            user.save(update_fields=["password", "updated_at"])
            AuditEvent.objects.create(
                actor=request.user,
                action="ACCOUNT_PASSWORD_RESET_BY_ADMIN",
                target_table=User._meta.label_lower,
                target_id=str(user.pk),
                before={"status": user.status, "role": user.role},
                after={"status": user.status, "role": user.role},
                reason=serializer.validated_data["reason"].strip(),
                classification=AuditEvent.Classification.ADMINISTRATION,
                success=True,
            )
        return Response(
            {"detail": "Temporary password set. Share it through a verified private channel."}
        )


class AccountApprovalView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, r, pk):
        serializer = AccountApprovalSerializer(data=r.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        mapping = {
            "approve": "ACTIVE",
            "reject": "REJECTED",
            "suspend": "SUSPENDED",
            "reactivate": "ACTIVE",
            "deactivate": "DEACTIVATED",
        }
        with transaction.atomic():
            try:
                u = User.objects.select_for_update().get(pk=pk)
            except User.DoesNotExist:
                return Response({"detail": "User not found."}, status=404)
            if u.pk == r.user.pk:
                return Response(
                    {"detail": "Administrators cannot approve their own requests."},
                    status=400,
                )
            previous_status = u.status
            u.status = mapping[action]
            u.save(update_fields=["status", "updated_at"])
            _record_account_history(
                u,
                f"ACCOUNT_{action.upper()}",
                r.user,
                previous_status=previous_status,
                reason=serializer.validated_data.get("reason", ""),
            )
        return Response(UserSerializer(u).data)