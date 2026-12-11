from common.permissions import IsAdministrator
from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.audit.models import AuditEvent

from .models import Expense
from .serializers import ExpenseReplacementSerializer, ExpenseSerializer


def _record_expense_audit(actor, expense, action_name, before, after, reason=""):
    AuditEvent.objects.create(
        actor=actor,
        action=action_name,
        target_table=expense._meta.label_lower,
        target_id=str(expense.pk),
        before=before,
        after=after,
        reason=reason,
        classification=AuditEvent.Classification.ADMINISTRATION,
        success=True,
    )


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.select_related(
        "vehicle",
        "outlet",
        "created_by",
        "replaced_by",
    ).prefetch_related("fuel_details", "airtime_details")
    serializer_class = ExpenseSerializer
    permission_classes = [IsAdministrator]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = {
        "category": ["exact"],
        "date": ["exact", "gte", "lte"],
        "vehicle": ["exact"],
        "outlet": ["exact"],
        "is_void": ["exact"],
    }
    search_fields = ["description", "category", "vehicle__registration_number", "outlet__name"]
    ordering_fields = ["date", "amount", "category", "created_at"]

    @transaction.atomic
    def perform_create(self, serializer):
        expense = serializer.save(created_by=self.request.user)
        _record_expense_audit(
            self.request.user,
            expense,
            "EXPENSE_CREATED",
            None,
            dict(ExpenseSerializer(expense).data),
        )

    @action(detail=True, methods=["post"], url_path="void-replace")
    @transaction.atomic
    def void_replace(self, request, pk=None):
        request_serializer = ExpenseReplacementSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        reason = request_serializer.validated_data["reason"]
        replacement_data = request_serializer.validated_data["replacement"]

        expense = Expense.objects.select_for_update().get(pk=self.get_object().pk)
        if expense.is_void:
            raise serializers.ValidationError("A voided expense cannot be replaced again.")
        before = dict(ExpenseSerializer(expense).data)
        replacement = ExpenseSerializer().create(
            {**replacement_data, "created_by": request.user}
        )
        expense.is_void = True
        expense.void_reason = reason
        expense.replaced_by = replacement
        expense.save(
            update_fields=["is_void", "void_reason", "replaced_by", "updated_at"]
        )
        _record_expense_audit(
            request.user,
            expense,
            "EXPENSE_VOIDED_AND_REPLACED",
            before,
            {
                "is_void": expense.is_void,
                "void_reason": expense.void_reason,
                "replaced_by": replacement.pk,
            },
            reason,
        )
        _record_expense_audit(
            request.user,
            replacement,
            "EXPENSE_REPLACEMENT_CREATED",
            None,
            dict(ExpenseSerializer(replacement).data),
            reason,
        )
        return Response(
            {
                "original": ExpenseSerializer(expense).data,
                "replacement": ExpenseSerializer(replacement).data,
            },
            status=201,
        )


router = DefaultRouter()
router.register("", ExpenseViewSet, basename="expense")
urlpatterns = router.urls
