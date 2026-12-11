from common.permissions import IsActiveUser, IsAdministrator
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.accounts.models import User
from apps.audit.models import AuditEvent

from .models import Notification, NotificationDelivery
from .services import create_notification


class NotificationDeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationDelivery
        fields = [
            "id",
            "channel",
            "delivered_at",
            "retry_count",
            "last_error",
            "next_retry_at",
            "created_at",
        ]


class NotificationSerializer(serializers.ModelSerializer):
    deliveries = NotificationDeliverySerializer(many=True, read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "recipient",
            "title",
            "body",
            "data",
            "is_read",
            "read_at",
            "dedupe_key",
            "deliveries",
            "created_at",
        ]
        read_only_fields = fields


class NotificationCreateSerializer(serializers.Serializer):
    recipient = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True, status=User.Status.ACTIVE)
    )
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()
    data = serializers.JSONField(required=False, default=dict)
    dedupe_key = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_title(self, value):
        title = value.strip()
        if not title:
            raise serializers.ValidationError("A notification title is required.")
        return title

    def validate_body(self, value):
        body = value.strip()
        if not body:
            raise serializers.ValidationError("A notification message is required.")
        return body

    def validate_data(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Notification data must be an object.")
        return value

    def validate_dedupe_key(self, value):
        return value.strip()


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsActiveUser]
    filterset_fields = ["is_read"]
    search_fields = ["title", "body"]
    ordering_fields = ["created_at", "read_at"]

    def get_queryset(self):
        return (
            Notification.objects.filter(recipient=self.request.user)
            .prefetch_related("deliveries")
            .order_by("-created_at", "-pk")
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def read(self, request, pk=None):
        notification = self.get_object()
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def read_all(self, request):
        count = self.get_queryset().filter(is_read=False).update(
            is_read=True,
            read_at=timezone.now(),
        )
        return Response({"updated": count})

    @action(detail=True, methods=["get"])
    def delivery_history(self, request, pk=None):
        notification = self.get_object()
        deliveries = notification.deliveries.order_by("-created_at", "-pk")
        return Response(NotificationDeliverySerializer(deliveries, many=True).data)

    @action(
        detail=False,
        methods=["post"],
        permission_classes=[IsAdministrator],
        url_path="create",
    )
    @transaction.atomic
    def create_for_user(self, request):
        serializer = NotificationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        notification, created = create_notification(**values)
        if created:
            AuditEvent.objects.create(
                actor=request.user,
                action="NOTIFICATION_CREATED",
                target_table=notification._meta.label_lower,
                target_id=str(notification.pk),
                before=None,
                after={
                    "recipient": notification.recipient_id,
                    "title": notification.title,
                    "dedupe_key": notification.dedupe_key,
                },
                classification=AuditEvent.Classification.ADMINISTRATION,
                success=True,
            )
        return Response(
            NotificationSerializer(notification).data,
            status=201 if created else 200,
        )


router = DefaultRouter()
router.register("", NotificationViewSet, basename="notification")
urlpatterns = router.urls
