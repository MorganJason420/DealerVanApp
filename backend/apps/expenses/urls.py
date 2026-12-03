from common.permissions import IsAdministrator
from rest_framework import serializers, viewsets
from rest_framework.routers import DefaultRouter

from .models import Expense


class ExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        fields = "__all__"
        read_only_fields = ["created_by", "is_void", "replaced_by", "created_at", "updated_at"]


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.all()
    serializer_class = ExpenseSerializer
    permission_classes = [IsAdministrator]

    def perform_create(self, s):
        s.save(created_by=self.request.user)


router = DefaultRouter()
router.register("", ExpenseViewSet, basename="expense")
urlpatterns = router.urls
