import json
from urllib.parse import urlencode

import reflex as rx

from .portal_state import API_BASE

REPORTS_BY_PAGE = {
    "admin-report-users": "users",
    "admin-report-lines": "lines",
    "admin-report-registrations": "registrations",
    "admin-report-trips": "trips",
    "admin-report-expenses": "expenses",
    "admin-report-fleet": "fleet",
    "admin-report-maintenance": "maintenance",
    "admin-report-compliance": "compliance",
    "admin-report-incidents": "incidents",
    "admin-report-organisation": "organisation",
}


class ReportingState(rx.State):
    page_key: str = ""
    report: str = ""
    loading: bool = False
    error: str = ""
    fields: list[str] = rx.field(default_factory=list)
    rows: list[list[str]] = rx.field(default_factory=list)
    applied_filters: dict[str, str] = rx.field(default_factory=dict)
    has_applied_report: bool = False
    count: int = 0
    date_from: str = ""
    date_to: str = ""
    county: str = ""
    outlet: str = ""
    user: str = ""
    vehicle: str = ""
    batch: str = ""
    trip: str = ""

    @rx.event
    def load_report(self, page_key: str):
        if page_key not in REPORTS_BY_PAGE:
            self.error = "Unknown report."
            return
        if self.page_key != page_key:
            self.date_from = ""
            self.date_to = ""
            self.county = ""
            self.outlet = ""
            self.user = ""
            self.vehicle = ""
            self.batch = ""
            self.trip = ""
        self.page_key = page_key
        self.report = REPORTS_BY_PAGE[page_key]
        self.applied_filters = {}
        self.has_applied_report = False
        self.loading = True
        self.error = ""
        return ReportingState.fetch_report()

    @rx.event
    def fetch_report(self):
        self.loading = True
        self.error = ""
        filters = {
            "report": self.report,
            "detail": "true",
        }
        for key in ("date_from", "date_to", "county", "outlet", "user", "vehicle", "batch", "trip"):
            value = getattr(self, key).strip()
            if value:
                filters[key] = value
        path = f"/api/v1/reports/?{urlencode(filters)}"
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            try {{
                const response = await fetch(apiBase + {json.dumps(path)}, {{
                    credentials: 'include'
                }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) {{
                    const detail = data.detail;
                    const messages = detail && typeof detail === 'object'
                        ? Object.values(detail).flat(Infinity)
                        : Object.values(data).flat(Infinity);
                    return JSON.stringify({{
                        status: 'error',
                        message: (typeof detail === 'string' && detail) ||
                            (messages.length ? String(messages[0]) :
                            'Request failed (HTTP ' + response.status + ').')
                    }});
                }}
                const fields = Array.isArray(data.fields) ? data.fields : [];
                const rows = Array.isArray(data.results) ? data.results : [];
                const format = (value) => {{
                    if (value === null || value === undefined || value === '') return '—';
                    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
                    if (typeof value === 'object') return value.id !== undefined ? String(value.id) : '—';
                    return String(value);
                }};
                return JSON.stringify({{
                    status: 'ok',
                    fields,
                    rows: rows.map((row) => fields.map((field) => format(row[field]))),
                    count: Number(data.count || 0),
                    filters: {json.dumps(filters)}
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=ReportingState.handle_report_result)

    @rx.event
    def handle_report_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The report response could not be read."
            self.rows = []
            self.count = 0
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The report could not be loaded.")
            self.rows = []
            self.count = 0
            return
        self.error = ""
        self.fields = data.get("fields", [])
        self.rows = data.get("rows", [])
        self.count = data.get("count", len(self.rows))
        self.applied_filters = data.get("filters", {})
        self.has_applied_report = True

    @rx.var
    def table_grid_columns(self) -> str:
        return f"repeat({max(len(self.fields), 1)}, minmax(130px, 1fr))"

    @rx.var
    def csv_url(self) -> str:
        return self._export_url("csv")

    @rx.var
    def xlsx_url(self) -> str:
        return self._export_url("xlsx")

    @rx.var
    def pdf_url(self) -> str:
        return self._export_url("pdf")

    def _export_url(self, export: str) -> str:
        params = dict(self.applied_filters)
        params["export"] = export
        return f"{API_BASE}/api/v1/reports/?{urlencode(params)}"

    @rx.event
    def set_date_from(self, value: str):
        self.date_from = value

    @rx.event
    def set_date_to(self, value: str):
        self.date_to = value

    @rx.event
    def set_county(self, value: str):
        self.county = value

    @rx.event
    def set_outlet(self, value: str):
        self.outlet = value

    @rx.event
    def set_user(self, value: str):
        self.user = value

    @rx.event
    def set_vehicle(self, value: str):
        self.vehicle = value

    @rx.event
    def set_batch(self, value: str):
        self.batch = value

    @rx.event
    def set_trip(self, value: str):
        self.trip = value
