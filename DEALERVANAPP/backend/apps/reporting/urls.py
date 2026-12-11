import csv
from datetime import datetime
from decimal import Decimal
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from common.permissions import IsAdministrator
from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Sum
from django.http import HttpResponse
from django.urls import path
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.expenses.models import Expense
from apps.fleet.models import (
    ComplianceRecord,
    MaintenanceRecord,
    Vehicle,
    VehicleDriverAssignment,
    VehicleIncident,
    VehicleOutletAssignment,
)
from apps.lines.models import Line, LineRegistration
from apps.organisation.models import (
    BrandAmbassadorAssignment,
    DriverAssignment,
)
from apps.reporting.dashboard import DashboardView
from apps.reporting.models import FieldActivity
from apps.trips.models import Trip

REPORT_FIELDS = {
    "users": ["id", "full_name", "phone", "role", "status", "created_at"],
    "lines": ["serial_number", "status", "batch_reference", "allocated_to", "activated_at", "created_at"],
    "registrations": ["serial_number", "batch_reference", "registered_by", "activation_confirmed", "registered_at"],
    "trips": [
        "reference",
        "driver",
        "vehicle",
        "outlet",
        "county",
        "origin",
        "destination",
        "scheduled_date",
        "status",
        "start_odometer",
        "end_odometer",
    ],
    "expenses": [
        "date",
        "category",
        "amount",
        "description",
        "vehicle",
        "outlet",
        "county",
        "created_by",
        "is_void",
        "void_reason",
    ],
    "fleet": [
        "registration_number",
        "make",
        "model",
        "vehicle_type",
        "status",
        "current_odometer",
        "outlet",
        "county",
        "driver",
    ],
    "maintenance": [
        "vehicle",
        "record_type",
        "description",
        "odometer",
        "service_date",
        "next_service_date",
        "cost",
    ],
    "compliance": [
        "vehicle",
        "category",
        "reference",
        "issue_date",
        "expiry_date",
        "expiry_status",
    ],
    "incidents": [
        "vehicle",
        "reported_by",
        "incident_type",
        "occurred_at",
        "location",
        "status",
        "is_serious",
    ],
    "organisation": [
        "activity_type",
        "user",
        "vehicle",
        "outlet",
        "county",
        "effective_from",
        "effective_to",
        "occurred_at",
        "details",
    ],
}

SUMMARY_FIELDS = {
    "users": ["role", "count"],
    "lines": ["status", "count"],
    "registrations": ["line__status", "count"],
    "trips": ["status", "count"],
    "expenses": ["category", "total"],
    "fleet": ["status", "count"],
    "maintenance": ["record_type", "count", "cost"],
    "compliance": ["category", "count"],
    "incidents": ["status", "count"],
    "organisation": ["activity_type", "count"],
}

REPORT_FILTERS = {
    "users": {"county", "outlet", "user"},
    "lines": {"county", "outlet", "user", "batch"},
    "registrations": {"county", "outlet", "user", "batch"},
    "trips": {"county", "outlet", "user", "vehicle", "trip"},
    "expenses": {"county", "outlet", "user", "vehicle"},
    "fleet": {"county", "outlet", "user", "vehicle"},
    "maintenance": {"county", "outlet", "user", "vehicle"},
    "compliance": {"county", "outlet", "user", "vehicle"},
    "incidents": {"county", "outlet", "user", "vehicle"},
    "organisation": {"county", "outlet", "user", "vehicle"},
}
DATE_FILTERS = {"date_from", "date_to"}


class ReportRequestSerializer(serializers.Serializer):
    report = serializers.ChoiceField(choices=tuple(REPORT_FIELDS))
    detail = serializers.BooleanField(required=False, default=False)
    export = serializers.ChoiceField(choices=("csv", "xlsx", "pdf"), required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    county = serializers.IntegerField(min_value=1, required=False)
    outlet = serializers.IntegerField(min_value=1, required=False)
    user = serializers.IntegerField(min_value=1, required=False)
    vehicle = serializers.IntegerField(min_value=1, required=False)
    batch = serializers.IntegerField(min_value=1, required=False)
    trip = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")
        if date_from and date_to and date_to < date_from:
            raise serializers.ValidationError(
                {"date_to": "The end date must be on or after the start date."}
            )
        filters = set(attrs) & (DATE_FILTERS | {"county", "outlet", "user", "vehicle", "batch", "trip"})
        allowed = (REPORT_FILTERS[attrs["report"]] | DATE_FILTERS) if attrs["detail"] else set()
        unsupported = filters - allowed
        if unsupported:
            raise serializers.ValidationError(
                {field: "This filter is not supported for the selected report view." for field in sorted(unsupported)}
            )
        return attrs


def _money(value):
    """Format an aggregated amount with two decimals on every database backend."""
    return f"{Decimal(value or 0):.2f}"


def _apply_date_range(queryset, field, params, datetime_field=False):
    date_lookup = f"{field}__date" if datetime_field else field
    if params.get("date_from"):
        queryset = queryset.filter(**{f"{date_lookup}__gte": params["date_from"]})
    if params.get("date_to"):
        queryset = queryset.filter(**{f"{date_lookup}__lte": params["date_to"]})
    return queryset


def _effective_assignment_filter(queryset, vehicle_field, date_field, params, datetime_field=False):
    if not (params.get("county") or params.get("outlet")):
        return queryset
    date_reference = OuterRef(f"{date_field}__date") if datetime_field else OuterRef(date_field)
    assignments = VehicleOutletAssignment.objects.filter(
        vehicle_id=OuterRef(vehicle_field),
        effective_from__lte=date_reference,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=date_reference))
    if params.get("county"):
        assignments = assignments.filter(outlet__county_id=params["county"])
    if params.get("outlet"):
        assignments = assignments.filter(outlet_id=params["outlet"])
    return queryset.annotate(_has_matching_outlet=Exists(assignments)).filter(
        _has_matching_outlet=True
    )


def _active_outlet_ids(params):
    today = timezone.localdate()
    assignments = VehicleOutletAssignment.objects.filter(effective_from__lte=today).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=today)
    )
    if params.get("county"):
        assignments = assignments.filter(outlet__county_id=params["county"])
    if params.get("outlet"):
        assignments = assignments.filter(outlet_id=params["outlet"])
    return assignments.values("outlet_id")


def _active_ambassador_ids(params):
    today = timezone.localdate()
    assignments = BrandAmbassadorAssignment.objects.filter(effective_from__lte=today).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=today)
    )
    if params.get("county"):
        assignments = assignments.filter(outlet__county_id=params["county"])
    if params.get("outlet"):
        assignments = assignments.filter(outlet_id=params["outlet"])
    return assignments.values("ambassador_id")


def _build_rows(report, params):
    if report == "users":
        queryset = User.objects.all()
        queryset = _apply_date_range(queryset, "created_at", params, datetime_field=True)
        if params.get("user"):
            queryset = queryset.filter(pk=params["user"])
        if params.get("county") or params.get("outlet"):
            ambassadors = BrandAmbassadorAssignment.objects.filter(ambassador_id=OuterRef("pk"))
            drivers = DriverAssignment.objects.filter(driver_id=OuterRef("pk"))
            if params.get("county"):
                ambassadors = ambassadors.filter(outlet__county_id=params["county"])
                drivers = drivers.filter(outlet__county_id=params["county"])
            if params.get("outlet"):
                ambassadors = ambassadors.filter(outlet_id=params["outlet"])
                drivers = drivers.filter(outlet_id=params["outlet"])
            queryset = queryset.annotate(
                _report_ambassador_match=Exists(ambassadors),
                _report_driver_match=Exists(drivers),
            ).filter(
                Q(_report_ambassador_match=True) | Q(_report_driver_match=True)
            )
        return [
            {
                "id": user.pk,
                "full_name": user.full_name,
                "phone": user.phone,
                "role": user.role,
                "status": user.status,
                "created_at": user.created_at,
            }
            for user in queryset.order_by("pk").distinct()
        ]

    if report == "lines":
        queryset = Line.objects.select_related("batch", "allocated_to")
        queryset = _apply_date_range(queryset, "created_at", params, datetime_field=True)
        if params.get("user"):
            queryset = queryset.filter(allocated_to_id=params["user"])
        if params.get("batch"):
            queryset = queryset.filter(batch_id=params["batch"])
        if params.get("county") or params.get("outlet"):
            queryset = queryset.filter(allocated_to_id__in=_active_ambassador_ids(params))
        return [
            {
                "serial_number": line.serial_number,
                "status": line.status,
                "batch_reference": line.batch.reference,
                "allocated_to": line.allocated_to.full_name if line.allocated_to else "",
                "activated_at": line.activated_at,
                "created_at": line.created_at,
            }
            for line in queryset.order_by("pk").distinct()
        ]

    if report == "registrations":
        queryset = LineRegistration.objects.select_related("line__batch", "registered_by")
        queryset = _apply_date_range(queryset, "registered_at", params, datetime_field=True)
        if params.get("user"):
            queryset = queryset.filter(registered_by_id=params["user"])
        if params.get("batch"):
            queryset = queryset.filter(line__batch_id=params["batch"])
        if params.get("county") or params.get("outlet"):
            assignments = BrandAmbassadorAssignment.objects.filter(
                ambassador_id=OuterRef("registered_by_id"),
                effective_from__lte=OuterRef("registered_at__date"),
            ).filter(
                Q(effective_to__isnull=True)
                | Q(effective_to__gte=OuterRef("registered_at__date"))
            )
            if params.get("county"):
                assignments = assignments.filter(outlet__county_id=params["county"])
            if params.get("outlet"):
                assignments = assignments.filter(outlet_id=params["outlet"])
            queryset = queryset.annotate(_has_assignment=Exists(assignments)).filter(
                _has_assignment=True
            )
        return [
            {
                "serial_number": registration.line.serial_number,
                "batch_reference": registration.line.batch.reference,
                "registered_by": registration.registered_by.full_name,
                "activation_confirmed": registration.activation_confirmed,
                "registered_at": registration.registered_at,
            }
            for registration in queryset.order_by("registered_at", "pk")
        ]

    if report == "trips":
        queryset = Trip.objects.select_related("driver", "vehicle", "outlet__county")
        queryset = _apply_date_range(queryset, "scheduled_date", params)
        if params.get("county"):
            queryset = queryset.filter(outlet__county_id=params["county"])
        if params.get("outlet"):
            queryset = queryset.filter(outlet_id=params["outlet"])
        if params.get("user"):
            queryset = queryset.filter(driver_id=params["user"])
        if params.get("vehicle"):
            queryset = queryset.filter(vehicle_id=params["vehicle"])
        if params.get("trip"):
            queryset = queryset.filter(pk=params["trip"])
        return [
            {
                "reference": trip.reference,
                "driver": trip.driver.full_name,
                "vehicle": trip.vehicle.registration_number,
                "outlet": trip.outlet.name if trip.outlet else "",
                "county": trip.outlet.county.name if trip.outlet else "",
                "origin": trip.origin,
                "destination": trip.destination,
                "scheduled_date": trip.scheduled_date,
                "status": trip.status,
                "start_odometer": trip.start_odometer,
                "end_odometer": trip.end_odometer,
            }
            for trip in queryset.order_by("scheduled_date", "pk")
        ]

    if report == "expenses":
        queryset = Expense.objects.select_related("vehicle", "outlet__county", "created_by")
        queryset = _apply_date_range(queryset, "date", params)
        if params.get("county"):
            queryset = queryset.filter(outlet__county_id=params["county"])
        if params.get("outlet"):
            queryset = queryset.filter(outlet_id=params["outlet"])
        if params.get("user"):
            queryset = queryset.filter(created_by_id=params["user"])
        if params.get("vehicle"):
            queryset = queryset.filter(vehicle_id=params["vehicle"])
        return [
            {
                "date": expense.date,
                "category": expense.category,
                "amount": expense.amount,
                "description": expense.description,
                "vehicle": expense.vehicle.registration_number if expense.vehicle else "",
                "outlet": expense.outlet.name if expense.outlet else "",
                "county": expense.outlet.county.name if expense.outlet else "",
                "created_by": expense.created_by.full_name,
                "is_void": expense.is_void,
                "void_reason": expense.void_reason,
            }
            for expense in queryset.order_by("date", "pk")
        ]

    if report == "fleet":
        queryset = Vehicle.objects.all()
        queryset = _apply_date_range(queryset, "created_at", params, datetime_field=True)
        if params.get("vehicle"):
            queryset = queryset.filter(pk=params["vehicle"])
        if params.get("county") or params.get("outlet"):
            outlet_ids = _active_outlet_ids(params)
            queryset = queryset.filter(
                outlet_assignments__outlet_id__in=outlet_ids,
                outlet_assignments__effective_from__lte=timezone.localdate(),
            ).filter(
                Q(outlet_assignments__effective_to__isnull=True)
                | Q(outlet_assignments__effective_to__gte=timezone.localdate())
            )
        if params.get("user"):
            today = timezone.localdate()
            queryset = queryset.filter(
                driver_assignments__driver_id=params["user"],
                driver_assignments__effective_from__lte=today,
            ).filter(
                Q(driver_assignments__effective_to__isnull=True)
                | Q(driver_assignments__effective_to__gte=today)
            )
        today = timezone.localdate()
        queryset = queryset.prefetch_related(
            Prefetch(
                "outlet_assignments",
                queryset=VehicleOutletAssignment.objects.filter(
                    effective_from__lte=today
                )
                .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
                .select_related("outlet__county"),
                to_attr="_report_outlet_assignments",
            ),
            Prefetch(
                "driver_assignments",
                queryset=VehicleDriverAssignment.objects.filter(
                    effective_from__lte=today
                )
                .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
                .select_related("driver"),
                to_attr="_report_driver_assignments",
            ),
        )
        return [
            {
                "registration_number": vehicle.registration_number,
                "make": vehicle.make,
                "model": vehicle.model,
                "vehicle_type": vehicle.vehicle_type,
                "status": vehicle.status,
                "current_odometer": vehicle.current_odometer,
                "outlet": vehicle._report_outlet_assignments[0].outlet.name
                if vehicle._report_outlet_assignments
                else "",
                "county": vehicle._report_outlet_assignments[0].outlet.county.name
                if vehicle._report_outlet_assignments
                else "",
                "driver": vehicle._report_driver_assignments[0].driver.full_name
                if vehicle._report_driver_assignments
                else "",
            }
            for vehicle in queryset.order_by("registration_number", "pk").distinct()
        ]

    if report in ("maintenance", "compliance", "incidents"):
        if report == "maintenance":
            queryset = MaintenanceRecord.objects.select_related("vehicle").all()
            queryset = _apply_date_range(queryset, "service_date", params)
            date_field = "service_date"
        elif report == "compliance":
            queryset = ComplianceRecord.objects.select_related("vehicle").all()
            queryset = _apply_date_range(queryset, "issue_date", params)
            date_field = "issue_date"
        else:
            queryset = VehicleIncident.objects.select_related("vehicle", "reported_by").all()
            queryset = _apply_date_range(queryset, "occurred_at", params, datetime_field=True)
            date_field = "occurred_at"

        if params.get("vehicle"):
            queryset = queryset.filter(vehicle_id=params["vehicle"])
        if report == "incidents" and params.get("user"):
            queryset = queryset.filter(reported_by_id=params["user"])
        elif params.get("user"):
            assignments = VehicleDriverAssignment.objects.filter(
                vehicle_id=OuterRef("vehicle_id"),
                driver_id=params["user"],
                effective_from__lte=(
                    OuterRef(f"{date_field}__date")
                    if report == "incidents"
                    else OuterRef(date_field)
                ),
            ).filter(
                Q(effective_to__isnull=True)
                | Q(
                    effective_to__gte=(
                        OuterRef(f"{date_field}__date")
                        if report == "incidents"
                        else OuterRef(date_field)
                    )
                )
            )
            queryset = queryset.annotate(_has_driver=Exists(assignments)).filter(_has_driver=True)
        queryset = _effective_assignment_filter(
            queryset,
            "vehicle_id",
            date_field,
            params,
            datetime_field=report == "incidents",
        )

        if report == "maintenance":
            return [
                {
                    "vehicle": item.vehicle.registration_number,
                    "record_type": item.record_type,
                    "description": item.description,
                    "odometer": item.odometer,
                    "service_date": item.service_date,
                    "next_service_date": item.next_service_date,
                    "cost": item.cost,
                }
                for item in queryset.order_by("service_date", "pk")
            ]
        if report == "compliance":
            today = timezone.localdate()
            return [
                {
                    "vehicle": item.vehicle.registration_number,
                    "category": item.category,
                    "reference": item.reference,
                    "issue_date": item.issue_date,
                    "expiry_date": item.expiry_date,
                    "expiry_status": "EXPIRED" if item.expiry_date < today else "CURRENT",
                }
                for item in queryset.order_by("expiry_date", "pk")
            ]
        return [
            {
                "vehicle": item.vehicle.registration_number,
                "reported_by": item.reported_by.full_name,
                "incident_type": item.incident_type,
                "occurred_at": item.occurred_at,
                "location": item.location,
                "status": item.status,
                "is_serious": item.is_serious,
            }
            for item in queryset.order_by("occurred_at", "pk")
        ]

    if report == "organisation":
        rows = []
        assignment_models = (
            (
                BrandAmbassadorAssignment.objects.select_related(
                    "ambassador",
                    "outlet__county",
                ),
                "BRAND_AMBASSADOR_ASSIGNMENT",
                "ambassador",
                None,
            ),
            (
                DriverAssignment.objects.select_related("driver", "outlet__county"),
                "DRIVER_ASSIGNMENT",
                "driver",
                None,
            ),
            (
                VehicleOutletAssignment.objects.select_related(
                    "vehicle",
                    "outlet__county",
                ),
                "VEHICLE_OUTLET_ASSIGNMENT",
                None,
                "vehicle",
            ),
            (
                VehicleDriverAssignment.objects.select_related("vehicle", "driver"),
                "VEHICLE_DRIVER_ASSIGNMENT",
                "driver",
                "vehicle",
            ),
        )
        for queryset, activity_type, user_field, vehicle_field in assignment_models:
            if (params.get("user") and not user_field) or (params.get("vehicle") and not vehicle_field):
                continue
            queryset = _apply_date_range(
                queryset,
                "created_at",
                params,
                datetime_field=True,
            )
            if params.get("user") and user_field:
                queryset = queryset.filter(**{f"{user_field}_id": params["user"]})
            if params.get("vehicle") and vehicle_field:
                queryset = queryset.filter(**{f"{vehicle_field}_id": params["vehicle"]})
            if params.get("outlet") or params.get("county"):
                if queryset.model is VehicleDriverAssignment:
                    outlet_assignments = VehicleOutletAssignment.objects.filter(
                        vehicle_id=OuterRef("vehicle_id"),
                        effective_from__lte=OuterRef("effective_from"),
                    ).filter(
                        Q(effective_to__isnull=True)
                        | Q(effective_to__gte=OuterRef("effective_from"))
                    )
                    if params.get("outlet"):
                        outlet_assignments = outlet_assignments.filter(
                            outlet_id=params["outlet"]
                        )
                    if params.get("county"):
                        outlet_assignments = outlet_assignments.filter(
                            outlet__county_id=params["county"]
                        )
                    queryset = queryset.annotate(
                        _has_matching_outlet=Exists(outlet_assignments)
                    ).filter(_has_matching_outlet=True)
                else:
                    if params.get("outlet"):
                        queryset = queryset.filter(outlet_id=params["outlet"])
                    if params.get("county"):
                        queryset = queryset.filter(outlet__county_id=params["county"])
            for assignment in queryset:
                outlet = getattr(assignment, "outlet", None)
                vehicle = getattr(assignment, "vehicle", None)
                user = (
                    getattr(assignment, user_field)
                    if user_field
                    else None
                )
                rows.append(
                    {
                        "activity_type": activity_type,
                        "user": user.full_name if user else "",
                        "vehicle": vehicle.registration_number if vehicle else "",
                        "outlet": outlet.name if outlet else "",
                        "county": outlet.county.name if outlet else "",
                        "effective_from": assignment.effective_from,
                        "effective_to": assignment.effective_to,
                        "occurred_at": assignment.created_at,
                        "details": assignment.reason,
                    }
                )

        activities = FieldActivity.objects.select_related("ambassador", "outlet__county")
        if params.get("vehicle"):
            activities = activities.none()
        activities = _apply_date_range(
            activities,
            "occurred_at",
            params,
            datetime_field=True,
        )
        if params.get("user"):
            activities = activities.filter(ambassador_id=params["user"])
        if params.get("outlet"):
            activities = activities.filter(outlet_id=params["outlet"])
        if params.get("county"):
            activities = activities.filter(outlet__county_id=params["county"])
        for activity in activities:
            rows.append(
                {
                    "activity_type": f"FIELD_{activity.activity_type}",
                    "user": activity.ambassador.full_name,
                    "vehicle": "",
                    "outlet": activity.outlet.name,
                    "county": activity.outlet.county.name,
                    "effective_from": "",
                    "effective_to": "",
                    "occurred_at": activity.occurred_at,
                    "details": activity.outcome,
                }
            )
        return sorted(rows, key=lambda row: (str(row["occurred_at"]), row["activity_type"]))

    raise serializers.ValidationError({"report": "Unknown report."})


def _summary_rows(report):
    if report == "users":
        return list(User.objects.values("role").annotate(count=Count("id")).order_by("role"))
    if report == "lines":
        return list(Line.objects.values("status").annotate(count=Count("id")).order_by("status"))
    if report == "trips":
        return list(Trip.objects.values("status").annotate(count=Count("id")).order_by("status"))
    if report == "expenses":
        rows = Expense.objects.filter(is_void=False).values("category").annotate(total=Sum("amount"))
        return [{"category": row["category"], "total": _money(row["total"])} for row in rows.order_by("category")]
    if report == "fleet":
        return list(Vehicle.objects.values("status").annotate(count=Count("id")).order_by("status"))
    if report == "maintenance":
        return [
            {"record_type": row["record_type"], "count": row["count"], "cost": _money(row["cost"])}
            for row in MaintenanceRecord.objects.values("record_type")
            .annotate(count=Count("id"), cost=Sum("cost"))
            .order_by("record_type")
        ]
    if report == "compliance":
        return list(
            ComplianceRecord.objects.values("category")
            .annotate(count=Count("id"))
            .order_by("category")
        )
    if report == "incidents":
        return list(
            VehicleIncident.objects.values("status")
            .annotate(count=Count("id"))
            .order_by("status")
        )
    if report == "registrations":
        return list(
            LineRegistration.objects.values("line__status")
            .annotate(count=Count("id"))
            .order_by("line__status")
        )
    return [
        {"activity_type": activity_type, "count": count}
        for activity_type, count in (
            ("BRAND_AMBASSADOR_ASSIGNMENT", BrandAmbassadorAssignment.objects.count()),
            ("DRIVER_ASSIGNMENT", DriverAssignment.objects.count()),
            ("VEHICLE_OUTLET_ASSIGNMENT", VehicleOutletAssignment.objects.count()),
            ("VEHICLE_DRIVER_ASSIGNMENT", VehicleDriverAssignment.objects.count()),
            ("FIELD_ACTIVITY", FieldActivity.objects.count()),
        )
    ]


def _safe_cell(value):
    if isinstance(value, datetime) and timezone.is_aware(value):
        return value.isoformat()
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _export_response(report, export, fields, rows):
    filename = f"dealervan-{report}.{export}"
    if export == "csv":
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(
            {key: _safe_cell(row.get(key, "")) for key in fields}
            for row in rows
        )
        response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
    elif export == "xlsx":
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = report[:31]
        sheet.append(fields)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        for row in rows:
            sheet.append([_safe_cell(row.get(key, "")) for key in fields])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        output = BytesIO()
        workbook.save(output)
        response = HttpResponse(
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        output = BytesIO()
        styles = getSampleStyleSheet()
        table_data = [[Paragraph(escape(str(field)), styles["Heading5"]) for field in fields]]
        for row in rows:
            table_data.append(
                [
                    Paragraph(
                        escape(str(_safe_cell(row.get(field, "")) or "")).replace("\n", "<br/>"),
                        styles["BodyText"],
                    )
                    for field in fields
                ]
            )
        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        SimpleDocTemplate(
            output,
            pagesize=landscape(letter),
            rightMargin=0.35 * inch,
            leftMargin=0.35 * inch,
            topMargin=0.4 * inch,
            bottomMargin=0.4 * inch,
            title=f"DealerVan {report.title()} report",
        ).build(
            [
                Paragraph(f"DealerVan - {escape(report.title())} report", styles["Title"]),
                table,
            ]
        )
        response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class ReportView(APIView):
    permission_classes = (IsAdministrator,)

    def get(self, request):
        serializer = ReportRequestSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        report = params["report"]
        detail = params["detail"]
        if detail:
            fields = REPORT_FIELDS[report]
            rows = _build_rows(report, params)
        else:
            rows = _summary_rows(report)
            fields = list(rows[0]) if rows else SUMMARY_FIELDS[report]

        export = params.get("export")
        if export:
            return _export_response(report, export, fields, rows)
        return Response(
            {
                "report": report,
                "detail": detail,
                "fields": fields,
                "count": len(rows),
                "results": rows,
            }
        )


urlpatterns = [
    path("", ReportView.as_view()),
    path("dashboard/", DashboardView.as_view()),
]
