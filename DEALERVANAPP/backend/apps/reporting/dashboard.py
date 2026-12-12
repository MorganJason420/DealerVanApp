"""Live dashboard metrics, computed server-side for the signed-in user's role.

Every figure is an exact database count or sum at request time, so the
frontend never has to piece totals together from paginated list endpoints.
"""

from decimal import Decimal

from common.permissions import IsActiveUser
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.expenses.models import Expense
from apps.fleet.models import Vehicle, VehicleDriverAssignment, VehicleIncident
from apps.lines.models import Line, LineRegistration
from apps.notifications.models import Notification
from apps.reporting.models import FieldActivity
from apps.trips.models import Trip

OPEN_INCIDENT_STATUSES = (
    VehicleIncident.Status.REPORTED,
    VehicleIncident.Status.UNDER_REVIEW,
    VehicleIncident.Status.ACTION_REQUIRED,
)
UPCOMING_TRIP_STATUSES = (Trip.Status.SCHEDULED, Trip.Status.ASSIGNED)


def _money(value) -> str:
    return f"{Decimal(value or 0):.2f}"


def _month_start(now):
    local = timezone.localtime(now)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _administrator_metrics(now) -> dict:
    month_start = _month_start(now)
    users = User.objects.aggregate(
        ambassadors_active=Count(
            "id", filter=Q(role=User.Role.BRAND_AMBASSADOR, status=User.Status.ACTIVE)
        ),
        drivers_active=Count("id", filter=Q(role=User.Role.DRIVER, status=User.Status.ACTIVE)),
        pending_approvals=Count("id", filter=Q(status=User.Status.PENDING)),
    )
    lines = Line.objects.aggregate(
        lines_in_stock=Count("id", filter=Q(status=Line.Status.IN_STOCK)),
        lines_allocated=Count("id", filter=Q(status=Line.Status.ALLOCATED)),
        lines_registered=Count("id", filter=Q(status=Line.Status.REGISTERED)),
        lines_deactivated=Count("id", filter=Q(status=Line.Status.DEACTIVATED)),
    )
    vehicles = Vehicle.objects.aggregate(
        vehicles_active=Count("id", filter=~Q(status=Vehicle.Status.RETIRED)),
        vehicles_available=Count("id", filter=Q(status=Vehicle.Status.AVAILABLE)),
        vehicles_assigned=Count("id", filter=Q(status=Vehicle.Status.ASSIGNED)),
        vehicles_on_trip=Count("id", filter=Q(status=Vehicle.Status.ON_TRIP)),
        vehicles_under_maintenance=Count("id", filter=Q(status=Vehicle.Status.UNDER_MAINTENANCE)),
        vehicles_out_of_service=Count("id", filter=Q(status=Vehicle.Status.OUT_OF_SERVICE)),
    )
    trips = Trip.objects.aggregate(
        trips_in_progress=Count("id", filter=Q(status=Trip.Status.IN_PROGRESS)),
        trips_upcoming=Count("id", filter=Q(status__in=UPCOMING_TRIP_STATUSES)),
        trips_today=Count(
            "id",
            filter=Q(scheduled_date=timezone.localdate(now))
            & ~Q(status__in=(Trip.Status.CANCELLED, Trip.Status.ABORTED)),
        ),
    )
    expenses = Expense.objects.filter(is_void=False).aggregate(
        expenses_total=Sum("amount"),
        expenses_month=Sum("amount", filter=Q(date__gte=month_start.date())),
    )
    return {
        **users,
        **lines,
        "lines_registered_month": LineRegistration.objects.filter(
            registered_at__gte=month_start
        ).count(),
        **vehicles,
        **trips,
        "incidents_open": VehicleIncident.objects.filter(
            status__in=OPEN_INCIDENT_STATUSES
        ).count(),
        "incidents_action_required": VehicleIncident.objects.filter(
            status=VehicleIncident.Status.ACTION_REQUIRED
        ).count(),
        "expenses_month": _money(expenses["expenses_month"]),
        "expenses_total": _money(expenses["expenses_total"]),
    }


def _ambassador_metrics(user, now) -> dict:
    month_start = _month_start(now)
    today_start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    lines = Line.objects.filter(allocated_to=user).aggregate(
        lines_allocated=Count("id", filter=Q(status=Line.Status.ALLOCATED)),
        lines_registered=Count("id", filter=Q(status=Line.Status.REGISTERED)),
    )
    activities = FieldActivity.objects.filter(ambassador=user).aggregate(
        activities_today=Count("id", filter=Q(occurred_at__gte=today_start)),
        activities_month=Count("id", filter=Q(occurred_at__gte=month_start)),
        customers_month=Sum("customer_count", filter=Q(occurred_at__gte=month_start)),
    )
    return {
        **lines,
        "registrations_month": LineRegistration.objects.filter(
            registered_by=user, registered_at__gte=month_start
        ).count(),
        "activities_today": activities["activities_today"],
        "activities_month": activities["activities_month"],
        "customers_month": activities["customers_month"] or 0,
    }


def _driver_metrics(user) -> dict:
    trips = Trip.objects.filter(driver=user).aggregate(
        trips_upcoming=Count("id", filter=Q(status__in=UPCOMING_TRIP_STATUSES)),
        trips_in_progress=Count("id", filter=Q(status=Trip.Status.IN_PROGRESS)),
        trips_completed=Count("id", filter=Q(status=Trip.Status.COMPLETED)),
    )
    incidents = VehicleIncident.objects.filter(reported_by=user).aggregate(
        incidents_open=Count("id", filter=Q(status__in=OPEN_INCIDENT_STATUSES)),
        incidents_total=Count("id"),
    )
    today = timezone.localdate()
    assignment = (
        VehicleDriverAssignment.objects.filter(driver=user, effective_from__lte=today)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
        .select_related("vehicle")
        .order_by("-effective_from", "-pk")
        .first()
    )
    upcoming = (
        Trip.objects.filter(driver=user, status__in=UPCOMING_TRIP_STATUSES)
        .order_by("scheduled_date", "pk")
        .first()
    )
    active = Trip.objects.filter(driver=user, status=Trip.Status.IN_PROGRESS).order_by("pk").first()
    return {
        **trips,
        **incidents,
        "next_trip_reference": upcoming.reference if upcoming else "",
        "next_trip_route": f"{upcoming.origin} → {upcoming.destination}" if upcoming else "",
        "next_trip_date": upcoming.scheduled_date.isoformat() if upcoming else "",
        "active_trip_reference": active.reference if active else "",
        "active_trip_route": f"{active.origin} → {active.destination}" if active else "",
        "vehicle_registration": assignment.vehicle.registration_number if assignment else "",
        "vehicle_status": assignment.vehicle.get_status_display() if assignment else "",
    }


class DashboardView(APIView):
    """GET /api/v1/reports/dashboard/ — metrics for the requesting user's role."""

    permission_classes = [IsActiveUser]

    def get(self, request):
        user = request.user
        now = timezone.now()
        if user.role == User.Role.ADMINISTRATOR:
            metrics = _administrator_metrics(now)
        elif user.role == User.Role.BRAND_AMBASSADOR:
            metrics = _ambassador_metrics(user, now)
        elif user.role == User.Role.DRIVER:
            metrics = _driver_metrics(user)
        else:
            metrics = {}
        metrics["notifications_unread"] = Notification.objects.filter(
            recipient=user, is_read=False
        ).count()
        return Response(
            {
                "role": user.role,
                "generated_at": timezone.localtime(now).isoformat(),
                "metrics": metrics,
            }
        )
