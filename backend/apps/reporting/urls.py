import csv
from io import BytesIO, StringIO

from apps.accounts.models import User
from apps.expenses.models import Expense
from apps.lines.models import Line
from apps.trips.models import Trip
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.urls import path
from openpyxl import Workbook
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class ReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != "ADMINISTRATOR":
            return Response({"detail": "Organisation-wide reports are restricted to Administrators."}, status=403)

        report = request.query_params.get("report", "users")
        if report == "users":
            data = list(User.objects.values("role").annotate(count=Count("id")))
        elif report == "lines":
            data = list(Line.objects.values("status").annotate(count=Count("id")))
        elif report == "trips":
            data = list(Trip.objects.values("status").annotate(count=Count("id")))
        elif report == "expenses":
            data = list(Expense.objects.filter(is_void=False).values("category").annotate(total=Sum("amount")))
            data = [{"category": row["category"], "total": str(row["total"])} for row in data]
        else:
            return Response({"detail": "Unknown report."}, status=400)

        export = request.query_params.get("export")
        if export == "csv":
            output = StringIO()
            if data:
                writer = csv.DictWriter(output, fieldnames=data[0].keys())
                writer.writeheader()
                writer.writerows(data)
            response = HttpResponse(output.getvalue(), content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="report.csv"'
            return response

        if export == "xlsx":
            workbook = Workbook()
            sheet = workbook.active
            if data:
                sheet.append(list(data[0].keys()))
                for row in data:
                    sheet.append(list(row.values()))
            output = BytesIO()
            workbook.save(output)
            response = HttpResponse(output.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            response["Content-Disposition"] = 'attachment; filename="report.xlsx"'
            return response

        return Response({"report": report, "results": data})


urlpatterns = [path("", ReportView.as_view())]
