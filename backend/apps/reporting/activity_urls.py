from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.routers import DefaultRouter

from .models import DailyActivitySummary, FieldActivity


class FieldActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = FieldActivity
        fields = "__all__"
        read_only_fields = ["ambassador", "created_at"]


class FieldActivityViewSet(viewsets.ModelViewSet):
    queryset = FieldActivity.objects.all()
    serializer_class = FieldActivitySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == "ADMINISTRATOR":
            return super().get_queryset()
        if user.role == "BRAND_AMBASSADOR":
            return super().get_queryset().filter(ambassador=user)
        return super().get_queryset().none()

    def perform_create(self, serializer):
        from rest_framework.exceptions import PermissionDenied

        if self.request.user.role != "BRAND_AMBASSADOR":
            raise PermissionDenied("Only Brand Ambassadors may create field activities.")
        serializer.save(ambassador=self.request.user)


class DailySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyActivitySummary
        fields = "__all__"
        read_only_fields = ["ambassador"]


class DailySummaryViewSet(viewsets.ModelViewSet):
    queryset = DailyActivitySummary.objects.all()
    serializer_class = DailySummarySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == "ADMINISTRATOR":
            return super().get_queryset()
        if user.role == "BRAND_AMBASSADOR":
            return super().get_queryset().filter(ambassador=user)
        return super().get_queryset().none()

    def perform_create(self, serializer):
        from rest_framework.exceptions import PermissionDenied

        if self.request.user.role != "BRAND_AMBASSADOR":
            raise PermissionDenied("Only Brand Ambassadors may create daily summaries.")
        serializer.save(ambassador=self.request.user)


router = DefaultRouter()
router.register("field", FieldActivityViewSet, basename="field-activity")
router.register("summary", DailySummaryViewSet, basename="daily-summary")
urlpatterns = router.urls
