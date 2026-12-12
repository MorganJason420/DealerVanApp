import json
import os
import time

import reflex as rx

API_BASE = os.environ.get("DEALERVAN_API_URL", "http://localhost:8000").rstrip("/")
ME_URL = f"{API_BASE}/api/v1/accounts/me/"
# How long a confirmed session is trusted before it is checked again.
SESSION_RECHECK_SECONDS = 60
CSRF_URL = f"{API_BASE}/api/v1/accounts/csrf-token/"
LOGIN_URL = f"{API_BASE}/api/v1/accounts/login/"
LOGOUT_URL = f"{API_BASE}/api/v1/accounts/logout/"

ROLE_HOME = {
    "ADMINISTRATOR": "/admin",
    "BRAND_AMBASSADOR": "/ambassador",
    "DRIVER": "/driver",
}

PAGE_SPECS = {
    "admin-dashboard": {
        "route": "/admin",
        "title": "Organisation overview",
        "description": "Live operational indicators from the reporting and operations APIs.",
        "role": "ADMINISTRATOR",
        "resources": {
            "users": {"path": "/api/v1/reports/?report=users", "fields": ["role", "count"]},
            "lines": {"path": "/api/v1/reports/?report=lines", "fields": ["status", "count"]},
            "trips": {"path": "/api/v1/reports/?report=trips", "fields": ["status", "count"]},
            "expenses": {"path": "/api/v1/reports/?report=expenses", "fields": ["category", "total"]},
            "vehicles": {
                "path": "/api/v1/fleet/vehicles/",
                "fields": ["registration_number", "status"],
            },
            "incidents": {
                "path": "/api/v1/fleet/incidents/",
                "fields": ["id", "incident_type", "status", "location", "occurred_at"],
            },
        },
        "table_resource": "incidents",
        "note": "The current APIs do not expose account-status breakdowns, assignment summaries, or recent administrative activity.",
    },
    "admin-users": {
        "route": "/admin/users",
        "title": "User management",
        "description": "Search accounts, review profiles, and manage account access.",
        "role": "ADMINISTRATOR",
        "resources": {},
        "note": "",
    },
    "admin-approvals": {
        "route": "/admin/approvals",
        "title": "Pending approvals",
        "description": "Review and decide requests for account access.",
        "role": "ADMINISTRATOR",
        "resources": {},
        "note": "",
    },
    "admin-counties": {
        "route": "/admin/counties",
        "title": "Counties",
        "description": "Manage county records and control where new outlets and assignments can be created.",
        "role": "ADMINISTRATOR",
        "resources": {
            "counties": {
                "path": "/api/v1/organisation/counties/",
                "fields": ["id", "name", "code", "is_active"],
            }
        },
        "table_resource": "counties",
        "note": "",
    },
    "admin-organisation": {
        "route": "/admin/organisation",
        "title": "Organisation",
        "description": "Manage outlets and effective-dated assignments across the organisation.",
        "role": "ADMINISTRATOR",
        "resources": {
            "counties": {
                "path": "/api/v1/organisation/counties/",
                "fields": ["id", "name", "code", "is_active"],
            },
            "outlets": {
                "path": "/api/v1/organisation/outlets/",
                "fields": ["id", "name", "code", "county", "is_active"],
            },
        },
        "table_resource": "outlets",
        "note": "",
    },
    "admin-lines": {
        "route": "/admin/lines",
        "title": "SIM inventory",
        "description": "Inventory and allocation status returned by the lines API.",
        "role": "ADMINISTRATOR",
        "resources": {
            "lines": {
                "path": "/api/v1/lines/",
                "fields": ["id", "serial_number", "status", "batch", "allocated_to", "updated_at"],
            }
        },
        "table_resource": "lines",
        "note": "",
    },
    "admin-batches": {
        "route": "/admin/batches",
        "title": "SIM batches",
        "description": "Imported line batches.",
        "role": "ADMINISTRATOR",
        "resources": {
            "batches": {
                "path": "/api/v1/lines/batches/",
                "fields": ["id", "name", "reference", "created_at"],
            }
        },
        "table_resource": "batches",
        "note": "",
    },
    "admin-vehicles": {
        "route": "/admin/vehicles",
        "title": "Vehicles",
        "description": "Fleet register and vehicle status.",
        "role": "ADMINISTRATOR",
        "resources": {
            "vehicles": {
                "path": "/api/v1/fleet/vehicles/",
                "fields": ["id", "registration_number", "make", "model", "vehicle_type", "status"],
            }
        },
        "table_resource": "vehicles",
        "note": "Assign vehicles to outlets and drivers from the Organisation page.",
    },
    "admin-maintenance": {
        "route": "/admin/maintenance",
        "title": "Maintenance",
        "description": "Vehicle maintenance records.",
        "role": "ADMINISTRATOR",
        "resources": {
            "maintenance": {
                "path": "/api/v1/fleet/maintenance/",
                "fields": ["id", "vehicle", "record_type", "service_date", "next_service_date", "cost"],
            }
        },
        "table_resource": "maintenance",
        "note": "Maintenance entries are kept as a permanent history and cannot be edited once saved.",
    },
    "admin-compliance": {
        "route": "/admin/compliance",
        "title": "Compliance",
        "description": "Insurance, inspection, and other vehicle compliance records.",
        "role": "ADMINISTRATOR",
        "resources": {
            "compliance": {
                "path": "/api/v1/fleet/compliance/",
                "fields": ["id", "vehicle", "category", "reference", "expiry_date"],
            }
        },
        "table_resource": "compliance",
        "note": "Records expiring within 30 days are highlighted. A vehicle with expired insurance or inspection cannot start new trips.",
    },
    "admin-trips": {
        "route": "/admin/trips",
        "title": "Trip operations",
        "description": "Scheduled, active, completed, and aborted trips.",
        "role": "ADMINISTRATOR",
        "resources": {
            "trips": {
                "path": "/api/v1/trips/",
                "fields": ["id", "reference", "driver", "vehicle", "origin", "destination", "scheduled_date", "status"],
            }
        },
        "table_resource": "trips",
        "note": "Select a trip to see its stops and full status history. Interventions require a reason and are recorded in the history.",
    },
    "admin-incidents": {
        "route": "/admin/incidents",
        "title": "Incidents",
        "description": "Reported fleet incidents and their current status.",
        "role": "ADMINISTRATOR",
        "resources": {
            "incidents": {
                "path": "/api/v1/fleet/incidents/",
                "fields": ["id", "vehicle", "incident_type", "status", "location", "occurred_at"],
            }
        },
        "table_resource": "incidents",
        "note": "Each status change records the action taken and is kept in the incident's history.",
    },
    "admin-expenses": {
        "route": "/admin/expenses",
        "title": "Expenses",
        "description": "Operational expense records.",
        "role": "ADMINISTRATOR",
        "resources": {
            "expenses": {
                "path": "/api/v1/expenses/",
                "fields": ["id", "date", "category", "amount", "vehicle", "outlet", "is_void"],
            }
        },
        "table_resource": "expenses",
        "note": "Expenses cannot be deleted. To correct one, void it and record a replacement; both stay in the history.",
    },
    "admin-documents": {
        "route": "/admin/documents",
        "title": "Documents",
        "description": "Compliance and operational document metadata.",
        "role": "ADMINISTRATOR",
        "resources": {
            "documents": {
                "path": "/api/v1/documents/",
                "fields": ["id", "title", "category", "mime_type", "size", "created_at"],
            }
        },
        "table_resource": "documents",
        "note": "",
    },
    "admin-notifications": {
        "route": "/admin/notifications",
        "title": "Notifications",
        "description": "Notifications for the signed-in administrator.",
        "role": "ADMINISTRATOR",
        "resources": {
            "notifications": {
                "path": "/api/v1/notifications/",
                "fields": ["id", "title", "is_read", "created_at"],
            }
        },
        "table_resource": "notifications",
        "note": "",
    },
    "admin-password": {
        "route": "/admin/password",
        "title": "Change password",
        "description": "Update the password for your Administrator account.",
        "role": "ADMINISTRATOR",
        "resources": {},
    },
    "admin-report-users": {
        "route": "/admin/reports/users",
        "title": "User report",
        "description": "Detailed user accounts with organisation and date filters.",
        "role": "ADMINISTRATOR",
        "export_report": "users",
    },
    "admin-report-lines": {
        "route": "/admin/reports/lines",
        "title": "SIM report",
        "description": "SIM inventory with allocation, batch and registration filters.",
        "role": "ADMINISTRATOR",
        "export_report": "lines",
    },
    "admin-report-registrations": {
        "route": "/admin/reports/registrations",
        "title": "SIM registration report",
        "description": "Registration activity with date, user, batch and organisation filters.",
        "role": "ADMINISTRATOR",
        "export_report": "registrations",
    },
    "admin-report-trips": {
        "route": "/admin/reports/trips",
        "title": "Trip report",
        "description": "Trip details with date, county, outlet, driver, vehicle and trip filters.",
        "role": "ADMINISTRATOR",
        "export_report": "trips",
    },
    "admin-report-expenses": {
        "route": "/admin/reports/expenses",
        "title": "Expense report",
        "description": "Expense details with date, outlet, user and vehicle filters.",
        "role": "ADMINISTRATOR",
        "export_report": "expenses",
    },
    "admin-report-fleet": {
        "route": "/admin/reports/fleet",
        "title": "Fleet report",
        "description": "Vehicle status and assignment details.",
        "role": "ADMINISTRATOR",
        "export_report": "fleet",
    },
    "admin-report-maintenance": {
        "route": "/admin/reports/maintenance",
        "title": "Maintenance report",
        "description": "Service and repair history by vehicle, driver and date.",
        "role": "ADMINISTRATOR",
        "export_report": "maintenance",
    },
    "admin-report-compliance": {
        "route": "/admin/reports/compliance",
        "title": "Compliance report",
        "description": "Insurance, inspection and licensing expiry records.",
        "role": "ADMINISTRATOR",
        "export_report": "compliance",
    },
    "admin-report-incidents": {
        "route": "/admin/reports/incidents",
        "title": "Incident report",
        "description": "Vehicle incident records and their statuses.",
        "role": "ADMINISTRATOR",
        "export_report": "incidents",
    },
    "admin-report-organisation": {
        "route": "/admin/reports/organisation",
        "title": "Organisation activity report",
        "description": "Organisation assignments and recorded field activity.",
        "role": "ADMINISTRATOR",
        "export_report": "organisation",
    },
    "admin-audit": {
        "route": "/admin/audit",
        "title": "Audit log",
        "description": "Read-only administrative audit events.",
        "role": "ADMINISTRATOR",
        "resources": {
            "audit": {
                "path": "/api/v1/audit/",
                "fields": ["id", "action", "actor", "target_table", "target_id", "classification", "success", "created_at"],
            }
        },
        "table_resource": "audit",
        "note": "Audit events are read-only. Check the returned columns for the current audit schema.",
    },
    "ambassador-dashboard": {
        "route": "/ambassador",
        "title": "My operations",
        "description": "Your own allocated lines, field activities, and notifications.",
        "role": "BRAND_AMBASSADOR",
        "resources": {
            "lines": {
                "path": "/api/v1/lines/",
                "fields": ["id", "serial_number", "status", "activated_at"],
            },
            "activities": {
                "path": "/api/v1/activity/field/",
                "fields": ["id", "activity_type", "outcome", "customer_count", "occurred_at"],
            },
            "notifications": {
                "path": "/api/v1/notifications/",
                "fields": ["id", "title", "is_read", "created_at"],
            },
        },
        "table_resource": "lines",
        "note": "",
    },
    "ambassador-lines": {
        "route": "/ambassador/lines",
        "title": "My SIM lines",
        "description": "SIM lines allocated to your account.",
        "role": "BRAND_AMBASSADOR",
        "resources": {
            "lines": {
                "path": "/api/v1/lines/",
                "fields": ["id", "serial_number", "status", "activated_at"],
            }
        },
        "table_resource": "lines",
        "note": "",
    },
    "ambassador-activities": {
        "route": "/ambassador/activities",
        "title": "Field activities",
        "description": "Field activity history for your account.",
        "role": "BRAND_AMBASSADOR",
        "resources": {
            "activities": {
                "path": "/api/v1/activity/field/",
                "fields": ["id", "activity_type", "outcome", "customer_count", "occurred_at"],
            }
        },
        "table_resource": "activities",
        "note": "The API scopes activity history to your account and accepts activity creation; this page currently provides read-only history.",
    },
    "ambassador-summary": {
        "route": "/ambassador/summary",
        "title": "Daily summary",
        "description": "Daily operational summaries for your account.",
        "role": "BRAND_AMBASSADOR",
        "resources": {
            "summary": {
                "path": "/api/v1/activity/summary/",
                "fields": ["id", "date", "outlet", "visits", "distributions", "registrations"],
            }
        },
        "table_resource": "summary",
        "note": "Summary records are scoped to your account.",
    },
    "ambassador-notifications": {
        "route": "/ambassador/notifications",
        "title": "Notifications",
        "description": "Notifications for your account.",
        "role": "BRAND_AMBASSADOR",
        "resources": {
            "notifications": {
                "path": "/api/v1/notifications/",
                "fields": ["id", "title", "is_read", "created_at"],
            }
        },
        "table_resource": "notifications",
        "note": "",
    },
    "ambassador-password": {
        "route": "/ambassador/password",
        "title": "Change password",
        "description": "Update the password for your Brand Ambassador account.",
        "role": "BRAND_AMBASSADOR",
        "resources": {},
    },
    "ambassador-registration": {
        "route": "/ambassador/register-sim",
        "title": "Register a SIM",
        "description": "Register an allocated SIM line.",
        "role": "BRAND_AMBASSADOR",
        "resources": {},
        "note": "",
    },
    "driver-dashboard": {
        "route": "/driver",
        "title": "My trips",
        "description": "Trips, incidents, and notifications for your account.",
        "role": "DRIVER",
        "resources": {
            "trips": {
                "path": "/api/v1/trips/",
                "fields": ["id", "reference", "vehicle", "origin", "destination", "scheduled_date", "status"],
            },
            "incidents": {
                "path": "/api/v1/fleet/incidents/",
                "fields": ["id", "incident_type", "status", "location", "occurred_at"],
            },
            "notifications": {
                "path": "/api/v1/notifications/",
                "fields": ["id", "title", "is_read", "created_at"],
            },
        },
        "table_resource": "trips",
        "note": "The trips API scopes trip lists to the assigned driver; no driver-specific vehicle/profile endpoint is available.",
    },
    "driver-trips": {
        "route": "/driver/trips",
        "title": "Assigned trips",
        "description": "Trips assigned to your account.",
        "role": "DRIVER",
        "resources": {
            "trips": {
                "path": "/api/v1/trips/",
                "fields": ["id", "reference", "vehicle", "origin", "destination", "scheduled_date", "status"],
            }
        },
        "table_resource": "trips",
        "note": "Start a trip with the current odometer reading and complete it when you return. Aborting a trip requires a reason.",
    },
    "driver-incidents": {
        "route": "/driver/incidents",
        "title": "My incidents",
        "description": "Incidents reported by your account.",
        "role": "DRIVER",
        "resources": {
            "incidents": {
                "path": "/api/v1/fleet/incidents/",
                "fields": ["id", "incident_type", "status", "location", "occurred_at"],
            }
        },
        "table_resource": "incidents",
        "note": "You can see the incidents you have reported. Report a new incident from this page.",
    },
    "driver-vehicle": {
        "route": "/driver/vehicle",
        "title": "Assigned vehicle",
        "description": "Vehicle details for your current assignment.",
        "role": "DRIVER",
        "resources": {
            "vehicles": {
                "path": "/api/v1/fleet/vehicles/",
                "fields": ["id", "registration_number", "make", "model", "year", "vehicle_type", "status"],
            }
        },
        "table_resource": "vehicles",
        "note": "Vehicle results are scoped to active assignments for the signed-in Driver.",
    },
    "driver-notifications": {
        "route": "/driver/notifications",
        "title": "Notifications",
        "description": "Notifications for your account.",
        "role": "DRIVER",
        "resources": {
            "notifications": {
                "path": "/api/v1/notifications/",
                "fields": ["id", "title", "is_read", "created_at"],
            }
        },
        "table_resource": "notifications",
        "note": "",
    },
    "driver-password": {
        "route": "/driver/password",
        "title": "Change password",
        "description": "Update the password for your Driver account.",
        "role": "DRIVER",
        "resources": {},
    },
}


def _feature_loader(page_key: str, page_number: int = 1):
    """Return the event that loads a page handled by a feature state, or None."""
    if page_key.startswith("admin-report-"):
        from .report_state import ReportingState

        return ReportingState.load_report(page_key)
    if page_key in (
        "admin-vehicles",
        "admin-maintenance",
        "admin-compliance",
        "driver-vehicle",
    ):
        from .fleet_state import FleetState

        return FleetState.load_page(page_key, page_number)
    if page_key in (
        "admin-lines",
        "admin-batches",
        "ambassador-lines",
        "ambassador-registration",
    ):
        from .line_state import LineState

        return LineState.load_page(page_key, page_number)
    if page_key in ("admin-counties", "admin-organisation"):
        from .organisation_state import OrganisationState

        return OrganisationState.load_page(page_key)
    if page_key in (
        "admin-trips",
        "admin-incidents",
        "driver-trips",
        "driver-incidents",
    ):
        from .operations_state import OperationsState

        return OperationsState.load_page(page_key, page_number)
    if page_key == "admin-expenses":
        from .expense_state import ExpenseState

        return ExpenseState.load_page(page_number)
    if page_key == "admin-documents":
        from .document_state import DocumentState

        return DocumentState.load_page(page_number)
    if page_key in (
        "admin-notifications",
        "ambassador-notifications",
        "driver-notifications",
    ):
        from .notification_state import NotificationState

        return NotificationState.load_page(page_key, page_number)
    if page_key in ("admin-users", "admin-approvals"):
        return PortalState.load_admin_user_directory(page_key, page_number)
    return None


class PortalState(rx.State):
    authenticated: bool = False
    auth_checked: bool = False
    auth_error: str = ""
    requested_page_key: str = ""
    preloaded_page_key: str = ""
    # When the API last confirmed this session (server-side only).
    _session_confirmed_at: float = 0.0
    user_id: int = 0
    user_full_name: str = ""
    user_phone: str = ""
    user_role: str = ""
    user_status: str = ""
    loading: bool = False
    error_message: str = ""
    success_message: str = ""
    registration_mode: bool = False
    registration_role: str = "DRIVER"
    page_note: str = ""
    sidebar_open: bool = False
    search_text: str = ""
    page_key: str = ""
    columns: list[str] = rx.field(default_factory=list)
    table_rows: list[list[str]] = rx.field(default_factory=list)
    table_grid_columns: str = "repeat(1, minmax(140px, 1fr))"
    total_records: int = 0
    current_page: int = 1
    has_next: bool = False
    stats: list[list[str]] = rx.field(default_factory=list)
    admin_user_rows: list[list[str]] = rx.field(default_factory=list)
    admin_user_total: int = 0
    admin_user_page: int = 1
    admin_user_has_next: bool = False
    admin_user_search: str = ""
    admin_user_role_filter: str = "All roles"
    admin_user_status_filter: str = "All statuses"
    admin_user_page_key: str = "admin-users"
    admin_user_loading: bool = False
    admin_user_error: str = ""
    admin_user_success: str = ""
    admin_current_user_id: str = ""
    admin_selected_user_id: str = ""
    admin_selected_user: dict[str, str] = rx.field(default_factory=dict)
    admin_user_history: list[list[str]] = rx.field(default_factory=list)
    admin_user_profile_loading: bool = False
    admin_user_profile_error: str = ""
    admin_user_profile_success: str = ""
    admin_password_reset_error: str = ""
    admin_create_role: str = "DRIVER"
    # Sign-in/registration/sign-out progress and messages. Kept separate from
    # page-data `loading`/`error_message` so slow dashboard requests never show
    # "Signing in…" or page errors on the sign-in form.
    auth_busy: bool = False
    login_error: str = ""
    # Incremented on sign-out. Page-data scripts echo the value they started
    # with, and results from an older session are ignored.
    session_epoch: int = 0

    def _with_epoch(self, script: str) -> str:
        """Wrap a call_script body so its JSON result carries the current session epoch."""
        return f"""
        (async () => {{
            const raw = await {script.strip()};
            try {{
                const data = JSON.parse(raw);
                data.session_epoch = {self.session_epoch};
                return JSON.stringify(data);
            }} catch (error) {{
                return raw;
            }}
        }})()
        """

    def _is_stale(self, data: dict) -> bool:
        epoch = data.get("session_epoch")
        return epoch is not None and epoch != self.session_epoch

    @rx.var
    def filtered_rows(self) -> list[list[str]]:
        query = self.search_text.strip().lower()
        if not query:
            return self.table_rows
        return [
            row
            for row in self.table_rows
            if query in " ".join(row).lower()
        ]

    @rx.var
    def filtered_count(self) -> int:
        return len(self.filtered_rows)

    @rx.event
    def check_root(self):
        # A silent background check: it must not put the sign-in button into
        # its "Signing in…" state.
        self.auth_busy = False
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(ME_URL)}, {{ credentials: 'include' }});
                if (!response.ok) return JSON.stringify({{ status: 'anonymous' }});
                const user = await response.json();
                return JSON.stringify({{
                    status: 'authenticated',
                    id: user.id,
                    full_name: user.full_name || '',
                    phone: user.phone || '',
                    role: user.role || '',
                    account_status: user.status || ''
                }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: 'Could not reach the Django API. Check the backend and CORS configuration.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_root_check)

    @rx.event
    def handle_root_check(self, result: str):
        self.auth_checked = True
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.login_error = "The authentication response could not be read."
            return

        if data.get("status") == "authenticated":
            role = data.get("role", "")
            if data.get("account_status") == "ACTIVE" and role in ROLE_HOME:
                self._set_user(data)
                return rx.redirect(ROLE_HOME[role])
            self._clear_user()
        elif data.get("status") == "anonymous":
            self._clear_user()
        elif data.get("status") == "error":
            self.login_error = data.get("message", "The session could not be checked.")

    @rx.event
    def login(self):
        self.auth_busy = True
        self.login_error = ""
        self.success_message = ""
        script = f"""
        (async () => {{
            const passwordInput = document.getElementById('login-password');
            try {{
                const phoneInput = document.getElementById('login-phone');
                if (!phoneInput || !phoneInput.value.trim() || !passwordInput || !passwordInput.value) {{
                    return JSON.stringify({{ status: 'error', message: 'Enter your phone number and password.' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token (HTTP ' + csrfResponse.status + ').' }});
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(LOGIN_URL)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                    body: JSON.stringify({{ phone: phoneInput.value.trim(), password: passwordInput.value }})
                }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) {{
                    // Django may nest errors, e.g. {{detail: {{detail: '...'}}}}; show the first readable message.
                    const messages = [data.detail, data.non_field_errors, data]
                        .flatMap((value) => value && typeof value === 'object' ? Object.values(value).flat(Infinity) : [value])
                        .filter((value) => typeof value === 'string' && value.trim());
                    const detail = messages[0] || 'Login failed (HTTP ' + response.status + ').';
                    return JSON.stringify({{ status: 'error', message: detail }});
                }}
                return JSON.stringify({{
                    status: 'authenticated',
                    id: data.id,
                    full_name: data.full_name || '',
                    phone: data.phone || '',
                    role: data.role || '',
                    account_status: data.status || ''
                }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: 'Could not reach the Django API. Check the backend and CORS configuration.' }});
            }} finally {{
                if (passwordInput) passwordInput.value = '';
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_login_result)

    @rx.event
    def toggle_registration(self):
        self.registration_mode = not self.registration_mode
        self.login_error = ""
        self.success_message = ""

    @rx.event
    def set_registration_role(self, role: str):
        self.registration_role = role

    @rx.event
    def register(self):
        self.auth_busy = True
        self.login_error = ""
        self.success_message = ""
        script = f"""
        (async () => {{
            const passwordInput = document.getElementById('register-password');
            const confirmationInput = document.getElementById('register-password-confirmation');
            try {{
                const fullName = document.getElementById('register-name')?.value.trim();
                const phone = document.getElementById('register-phone')?.value.trim();
                const role = {json.dumps(self.registration_role)};
                if (!fullName || !phone || !passwordInput?.value || !confirmationInput?.value) {{
                    return JSON.stringify({{ status: 'error', message: 'Complete every registration field.' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) {{
                    return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token.' }});
                }}
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(API_BASE + "/api/v1/accounts/register/")}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                    body: JSON.stringify({{
                        full_name: fullName,
                        phone,
                        role,
                        password: passwordInput.value,
                        password_confirmation: confirmationInput.value
                    }})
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
                            'Registration failed (HTTP ' + response.status + ').')
                    }});
                }}
                return JSON.stringify({{ status: 'registered' }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }} finally {{
                if (passwordInput) passwordInput.value = '';
                if (confirmationInput) confirmationInput.value = '';
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_registration_result)

    @rx.event
    def handle_registration_result(self, result: str):
        self.auth_busy = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.login_error = "The registration response could not be read."
            return
        if data.get("status") != "registered":
            self.login_error = data.get("message", "Registration failed.")
            return
        self.registration_mode = False
        self.login_error = ""
        self.success_message = (
            "Registration submitted. An Administrator must approve your account before you can sign in."
        )

    @rx.event
    def handle_login_result(self, result: str):
        self.auth_busy = False
        self.auth_checked = True
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.login_error = "The login response could not be read."
            return

        if data.get("status") != "authenticated":
            message = data.get("message")
            self.login_error = message if isinstance(message, str) and message else "Login failed."
            return
        if data.get("account_status") != "ACTIVE":
            self.login_error = "This account is not active."
            return
        role = data.get("role", "")
        if role not in ROLE_HOME:
            self.login_error = "This account does not have a supported application role."
            return

        self._set_user(data)
        self.login_error = ""
        self.error_message = ""
        self.success_message = ""
        return rx.redirect(ROLE_HOME[role])

    @rx.event
    def logout(self):
        if self.auth_busy:
            return
        self.auth_busy = True
        # Retire the current session generation now, so page-data requests that
        # are still in flight cannot write errors or user data after sign-out.
        self.session_epoch += 1
        script = f"""
        (async () => {{
            const options = {{ credentials: 'include' }};
            let logoutStatus = 0;
            try {{
                let token = '';
                try {{
                    const csrfResponse = await fetch({json.dumps(CSRF_URL)}, options);
                    if (csrfResponse.ok) token = (await csrfResponse.json()).csrfToken || '';
                }} catch (error) {{ /* fall through to the session check */ }}
                try {{
                    const response = await fetch({json.dumps(LOGOUT_URL)}, {{
                        ...options,
                        method: 'POST',
                        headers: token ? {{ 'X-CSRFToken': token }} : {{}}
                    }});
                    logoutStatus = response.status;
                }} catch (error) {{ /* fall through to the session check */ }}
                // Trust the session itself, not the logout reply: a 404/403 from the
                // logout call is fine as long as the session is no longer active.
                const me = await fetch({json.dumps(ME_URL)}, options);
                if (me.ok) {{
                    return JSON.stringify({{
                        status: 'still_authenticated',
                        message: 'Sign-out did not complete' +
                            (logoutStatus ? ' (HTTP ' + logoutStatus + ')' : '') + '. Please try again.'
                    }});
                }}
                return JSON.stringify({{ status: 'logged_out' }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'unreachable',
                    message: 'Signed out on this device, but the server could not be reached to confirm it.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_logout_result)

    @rx.event
    def handle_logout_result(self, result: str):
        self.auth_busy = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = {"status": "logged_out"}
        status = data.get("status")
        if status == "still_authenticated":
            return rx.toast.error(data.get("message", "Sign-out did not complete. Please try again."))

        self._clear_user()
        self.loading = False
        self.error_message = ""
        self.success_message = ""
        self.registration_mode = False
        self.auth_checked = True
        self.login_error = data.get("message", "") if status == "unreachable" else ""
        return rx.redirect("/")

    @rx.event
    def check_portal_session(self, page_key: str):
        self.requested_page_key = page_key
        self.auth_error = ""
        # Once signed in, show the page straight away and start loading its
        # data. The session is re-checked afterwards, at most once a minute;
        # if it has ended, the page asks the user to sign in again.
        known_session = (
            self.auth_checked
            and self.authenticated
            and self.user_role == PAGE_SPECS[page_key]["role"]
        )
        self.preloaded_page_key = page_key if known_session else ""
        if known_session:
            events = [self._page_loader(page_key)]
            if time.monotonic() - self._session_confirmed_at > SESSION_RECHECK_SECONDS:
                events.append(PortalState.recheck_session)
            return events
        self.auth_checked = False
        return self._session_check()

    def _page_loader(self, page_key: str):
        loader = _feature_loader(page_key)
        return loader if loader is not None else PortalState.load_page(page_key)

    @rx.event
    def recheck_session(self):
        return self._session_check()

    def _session_check(self):
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(ME_URL)}, {{ credentials: 'include' }});
                if (response.status === 401 || response.status === 403) {{
                    return JSON.stringify({{ status: 'anonymous' }});
                }}
                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Session check failed (HTTP ' + response.status + ').'
                    }});
                }}
                const user = await response.json();
                return JSON.stringify({{
                    status: 'ok', id: user.id, full_name: user.full_name || '',
                    phone: user.phone || '', role: user.role || '',
                    account_status: user.status || ''
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }}
        }})()
        """
        return rx.call_script(self._with_epoch(script), callback=PortalState.handle_portal_session)

    @rx.event
    def handle_portal_session(self, result: str):
        self.auth_checked = True
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self._clear_user()
            self.auth_error = "The session response could not be read."
            return
        if self._is_stale(data):
            return
        if data.get("status") == "error":
            self._clear_user()
            self.auth_error = data.get("message", "The session could not be checked.")
            return
        if data.get("status") != "ok" or data.get("account_status") != "ACTIVE":
            self._clear_user()
            return
        self._set_user(data)
        if self.preloaded_page_key == self.requested_page_key:
            return
        if self.user_role == PAGE_SPECS[self.requested_page_key]["role"]:
            return PortalState.load_page(self.requested_page_key)

    @rx.event
    def load_page(self, page_key: str, page_number: int = 1):
        loader = _feature_loader(page_key, page_number)
        if loader is not None:
            return loader

        spec = PAGE_SPECS[page_key]
        self.page_key = page_key
        self.current_page = max(1, page_number)
        self.search_text = ""
        self.loading = True
        self.error_message = ""
        self.page_note = spec.get("note", "")

        resources = {}
        for name, resource in spec.get("resources", {}).items():
            path = resource["path"]
            if "?" in path:
                path = f"{path}&page_size=50&page={self.current_page}"
            else:
                path = f"{path}?page_size=50&page={self.current_page}"
            resources[name] = {
                "path": path,
                "fields": resource["fields"],
            }

        script = f"""
        (async () => {{
            const expectedRole = {json.dumps(spec["role"])};
            const resourceSpecs = {json.dumps(resources)};
            const apiBase = {json.dumps(API_BASE)};
            try {{
                // Start loading the data while the session is checked.
                let resolveUser;
                const userReady = new Promise((resolve) => {{ resolveUser = resolve; }});
                const dataPromise = (async () => {{
                    const format = (value) => {{
                        if (value === null || value === undefined || value === '') return '—';
                        if (typeof value === 'boolean') return value ? 'Yes' : 'No';
                        if (typeof value === 'object') return value.id !== undefined ? String(value.id) : '—';
                        return String(value);
                    }};
                    const entries = await Promise.all(Object.entries(resourceSpecs).map(async ([name, resource]) => {{
                        try {{
                            const response = await fetch(apiBase + resource.path, {{ credentials: 'include' }});
                            let body = {{}};
                            try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                            if (!response.ok) {{
                                return [name, {{ error: body.detail || ('Request failed (HTTP ' + response.status + ').') }}];
                            }}
                            const sourceRows = Array.isArray(body) ? body : (Array.isArray(body.results) ? body.results : []);
                            return [name, {{
                                rows: sourceRows.map((row) => resource.fields.map((field) => format(row[field]))),
                                count: Number(body.count !== undefined ? body.count : sourceRows.length),
                                has_next: Boolean(body.next)
                            }}];
                        }} catch (error) {{
                            return [name, {{ error: 'Could not reach this API endpoint.' }}];
                        }}
                    }}));
                    const user = await userReady;
                    return JSON.stringify({{
                        status: 'ok',
                        id: user.id,
                        full_name: user.full_name || '',
                        phone: user.phone || '',
                        role: user.role || '',
                        account_status: user.status || '',
                        resources: Object.fromEntries(entries)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const meResponse = await fetch(apiBase + '/api/v1/accounts/me/', {{ credentials: 'include' }});
                if (!meResponse.ok) return JSON.stringify({{ status: 'anonymous' }});
                const user = await meResponse.json();
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== expectedRole) {{
                    return JSON.stringify({{
                        status: 'forbidden',
                        id: user.id,
                        full_name: user.full_name || '',
                        phone: user.phone || '',
                        role: user.role || '',
                        account_status: user.status || ''
                    }});
                }}
                resolveUser(user);
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: 'Could not reach the Django API. Check the backend and CORS configuration.' }});
            }}
        }})()
        """
        return rx.call_script(self._with_epoch(script), callback=PortalState.handle_page_result)

    @rx.event
    def load_admin_user_directory(self, page_key: str, page_number: int = 1):
        if self.admin_user_page_key != page_key:
            self.admin_selected_user_id = ""
            self.admin_selected_user = {}
            self.admin_user_history = []
        self.page_key = page_key
        self.admin_user_page_key = page_key
        self.admin_user_page = max(1, page_number)
        self.admin_user_loading = True
        self.loading = True
        self.admin_user_error = ""
        self.error_message = ""
        self.admin_user_rows = []
        self.admin_user_total = 0
        self.admin_user_has_next = False

        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const pageKey = {json.dumps(page_key)};
            const pageNumber = {json.dumps(self.admin_user_page)};
            const search = {json.dumps(self.admin_user_search.strip())};
            const role = {json.dumps(self.admin_user_role_filter)};
            const status = {json.dumps(self.admin_user_status_filter)};
            try {{
                // Start loading the data while the session is checked.
                let resolveUser;
                const userReady = new Promise((resolve) => {{ resolveUser = resolve; }});
                const dataPromise = (async () => {{
                    const params = new URLSearchParams({{
                        page_size: '50',
                        page: String(pageNumber)
                    }});
                    if (search) params.set('search', search);
                    if (role !== 'All roles') params.set('role', role);
                    if (pageKey === 'admin-approvals') {{
                        params.set('status', 'PENDING');
                    }} else if (status !== 'All statuses') {{
                        params.set('status', status);
                    }}

                    const response = await fetch(
                        apiBase + '/api/v1/accounts/users/?' + params.toString(),
                        {{ credentials: 'include' }}
                    );
                    let body = {{}};
                    try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                    if (!response.ok) {{
                        const detail = body.detail;
                        const errors = detail && typeof detail === 'object' ? detail : body;
                        const firstError = Object.values(errors).flat()[0];
                        const fallback = 'User directory request failed (HTTP ' +
                            response.status + ').';
                        const message = (typeof detail === 'string' && detail) ||
                            (firstError ? String(firstError) : fallback);
                        return JSON.stringify({{
                            status: 'error',
                            message,
                            user: {{
                                id: user.id,
                                full_name: user.full_name || '',
                                phone: user.phone || '',
                                role: user.role || '',
                                account_status: user.status || ''
                            }}
                        }});
                    }}
                    if (!Array.isArray(body.results)) {{
                        return JSON.stringify({{
                            status: 'error',
                            message: 'The user directory returned an unexpected response.'
                        }});
                    }}
                    const user = await userReady;
                    return JSON.stringify({{
                        status: 'ok',
                        user: {{
                            id: user.id,
                            full_name: user.full_name || '',
                            phone: user.phone || '',
                            role: user.role || '',
                            account_status: user.status || ''
                        }},
                        results: body.results,
                        count: Number(body.count || 0),
                        has_next: Boolean(body.next)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const meResponse = await fetch(apiBase + '/api/v1/accounts/me/', {{ credentials: 'include' }});
                if (!meResponse.ok) return JSON.stringify({{ status: 'anonymous' }});
                const user = await meResponse.json();
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== 'ADMINISTRATOR') {{
                    return JSON.stringify({{
                        status: 'forbidden',
                        id: user.id,
                        full_name: user.full_name || '',
                        phone: user.phone || '',
                        role: user.role || '',
                        account_status: user.status || ''
                    }});
                }}
                resolveUser(user);
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }}
        }})()
        """
        return rx.call_script(self._with_epoch(script), callback=PortalState.handle_admin_user_directory_result)

    @rx.event
    def handle_admin_user_directory_result(self, result: str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = None
        if data is not None and self._is_stale(data):
            return
        self.admin_user_loading = False
        self.loading = False
        self.auth_checked = True
        if data is None:
            self.admin_user_error = "The user directory response could not be read."
            return

        if data.get("user"):
            self._set_user(data["user"])
            self.admin_current_user_id = str(data["user"].get("id", ""))

        status = data.get("status")
        if status in ("anonymous", "inactive"):
            self._clear_user()
            return
        if status == "forbidden":
            self._set_user(data)
            self.admin_user_error = "This page is available to Administrators only."
            return
        if status != "ok":
            self.admin_user_error = data.get("message", "The user directory could not be loaded.")
            return

        self._set_user(data["user"])
        self.admin_current_user_id = str(data["user"].get("id", ""))
        self.admin_user_rows = [
            [
                str(user.get("id", "")),
                user.get("full_name", ""),
                user.get("phone", ""),
                user.get("role", ""),
                user.get("status", ""),
                (user.get("organization") or {}).get("county", "—"),
                (user.get("organization") or {}).get("outlet", "—"),
                user.get("created_at", ""),
            ]
            for user in data.get("results", [])
        ]
        self.admin_user_total = int(data.get("count", 0))
        self.admin_user_has_next = bool(data.get("has_next", False))
        self.admin_user_error = ""
        self.sidebar_open = False

    @rx.event
    def set_admin_user_search(self, value: str):
        self.admin_user_search = value

    @rx.event
    def search_admin_users(self):
        self.admin_user_success = ""
        return PortalState.load_admin_user_directory(self.admin_user_page_key, 1)

    @rx.event
    def set_admin_user_role_filter(self, value: str):
        self.admin_user_role_filter = value
        self.admin_user_success = ""
        return PortalState.load_admin_user_directory(self.admin_user_page_key, 1)

    @rx.event
    def set_admin_user_status_filter(self, value: str):
        self.admin_user_status_filter = value
        self.admin_user_success = ""
        return PortalState.load_admin_user_directory(self.admin_user_page_key, 1)

    @rx.event
    def load_admin_user_profile(self, user_id: str):
        self.admin_selected_user_id = user_id
        self.admin_user_profile_loading = True
        self.admin_user_profile_error = ""
        self.admin_user_profile_success = ""
        self.admin_password_reset_error = ""
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const userId = {json.dumps(user_id)};
            try {{
                const profileResponse = await fetch(
                    apiBase + '/api/v1/accounts/users/' + encodeURIComponent(userId) + '/',
                    {{ credentials: 'include' }}
                );
                const profileBody = await profileResponse.json();
                if (!profileResponse.ok) {{
                    const detail = profileBody.detail;
                    const errors = detail && typeof detail === 'object' ? detail : profileBody;
                    const firstError = Object.values(errors).flat()[0];
                    const fallback = 'Profile request failed (HTTP ' +
                        profileResponse.status + ').';
                    const message = (typeof detail === 'string' && detail) ||
                        (firstError ? String(firstError) : fallback);
                    return JSON.stringify({{
                        status: 'error',
                        message
                    }});
                }}
                const historyResponse = await fetch(
                    apiBase + '/api/v1/accounts/users/' + encodeURIComponent(userId) + '/history/?page_size=50',
                    {{ credentials: 'include' }}
                );
                const historyBody = await historyResponse.json();
                if (!historyResponse.ok) {{
                    const detail = historyBody.detail;
                    const errors = detail && typeof detail === 'object' ? detail : historyBody;
                    const firstError = Object.values(errors).flat()[0];
                    const fallback = 'Account history request failed (HTTP ' +
                        historyResponse.status + ').';
                    const message = (typeof detail === 'string' && detail) ||
                        (firstError ? String(firstError) : fallback);
                    return JSON.stringify({{
                        status: 'error',
                        message
                    }});
                }}
                return JSON.stringify({{
                    status: 'ok',
                    profile: profileBody,
                    history: Array.isArray(historyBody.results) ? historyBody.results : []
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_admin_user_profile_result)

    @rx.event
    def handle_admin_user_profile_result(self, result: str):
        self.admin_user_profile_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.admin_user_profile_error = "The profile response could not be read."
            return

        if data.get("status") != "ok":
            self.admin_user_profile_error = data.get("message", "The profile could not be loaded.")
            return

        self._set_admin_user_profile(data.get("profile", {}), data.get("history", []))
        self.admin_user_profile_error = ""

    def _set_admin_user_profile(self, profile: dict, history: list):
        organization = profile.get("organization") or {}
        self.admin_selected_user = {
            "id": str(profile.get("id", "")),
            "full_name": profile.get("full_name", ""),
            "phone": profile.get("phone", ""),
            "role": profile.get("role", ""),
            "status": profile.get("status", ""),
            "county": organization.get("county", "—"),
            "outlet": organization.get("outlet", "—"),
            "created_at": profile.get("created_at", ""),
            "updated_at": profile.get("updated_at", ""),
        }
        self.admin_selected_user_id = self.admin_selected_user["id"]
        self.admin_user_history = [
            [
                event.get("action", ""),
                (event.get("actor") or {}).get("full_name", "System"),
                event.get("created_at", ""),
                event.get("reason", ""),
                event.get("previous_status") or "—",
                event.get("new_status") or "—",
            ]
            for event in history
        ]

    @rx.event
    def set_admin_create_role(self, value: str):
        self.admin_create_role = value

    @rx.event
    def create_admin_user(self):
        self.admin_user_loading = True
        self.admin_user_error = ""
        self.admin_user_success = ""
        script = f"""
        (async () => {{
            const passwordInput = document.getElementById('admin-user-password');
            const confirmationInput = document.getElementById('admin-user-password-confirmation');
            try {{
                const fullName = document.getElementById('admin-user-full-name');
                const phone = document.getElementById('admin-user-phone');
                const reason = document.getElementById('admin-user-create-reason');
                if (!fullName || !phone || !passwordInput || !confirmationInput) {{
                    return JSON.stringify({{ status: 'error', message: 'The create-user form is incomplete.' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Could not obtain a CSRF token (HTTP ' +
                            csrfResponse.status + ').'
                    }});
                }}
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(API_BASE + "/api/v1/accounts/users/")}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrf.csrfToken
                    }},
                    body: JSON.stringify({{
                        full_name: fullName.value.trim(),
                        phone: phone.value.trim(),
                        role: {json.dumps(self.admin_create_role)},
                        password: passwordInput.value,
                        password_confirmation: confirmationInput.value,
                        reason: reason ? reason.value.trim() : ''
                    }})
                }});
                let body = {{}};
                try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                if (!response.ok) {{
                    const detail = body.detail;
                    const errors = detail && typeof detail === 'object' ? detail : body;
                    const firstError = Object.values(errors).flat()[0];
                    const fallback = 'User creation failed (HTTP ' +
                        response.status + ').';
                    const message = (typeof detail === 'string' && detail) ||
                        (firstError ? String(firstError) : fallback);
                    return JSON.stringify({{
                        status: 'error',
                        message
                    }});
                }}
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }} finally {{
                if (passwordInput) passwordInput.value = '';
                if (confirmationInput) confirmationInput.value = '';
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_admin_user_create_result)

    @rx.event
    def handle_admin_user_create_result(self, result: str):
        self.admin_user_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.admin_user_error = "The create-user response could not be read."
            return

        if data.get("status") != "ok":
            self.admin_user_error = data.get("message", "The account could not be created.")
            return

        self.admin_user_success = "Account created as Pending. Approval is required before sign-in."
        return PortalState.load_admin_user_directory(self.admin_user_page_key, 1)

    @rx.event
    def change_admin_user_status(self, user_id: str, action: str):
        self.admin_user_loading = True
        self.admin_user_error = ""
        self.admin_user_success = ""
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const userId = {json.dumps(user_id)};
            const action = {json.dumps(action)};
            try {{
                const reasonInput = document.getElementById('admin-user-action-reason');
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) {{
                    return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token.' }});
                }}
                const csrf = await csrfResponse.json();
                const response = await fetch(
                    apiBase + '/api/v1/accounts/approvals/' + encodeURIComponent(userId) + '/',
                    {{
                        method: 'POST',
                        credentials: 'include',
                        headers: {{
                            'Content-Type': 'application/json',
                            'X-CSRFToken': csrf.csrfToken
                        }},
                        body: JSON.stringify({{
                            action,
                            reason: reasonInput ? reasonInput.value.trim() : ''
                        }})
                    }}
                );
                let body = {{}};
                try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                if (!response.ok) {{
                    const detail = body.detail;
                    const errors = detail && typeof detail === 'object' ? detail : body;
                    const firstError = Object.values(errors).flat()[0];
                    const fallback = 'Account action failed (HTTP ' +
                        response.status + ').';
                    const message = (typeof detail === 'string' && detail) ||
                        (firstError ? String(firstError) : fallback);
                    return JSON.stringify({{
                        status: 'error',
                        message
                    }});
                }}
                const profileResponse = await fetch(
                    apiBase + '/api/v1/accounts/users/' + encodeURIComponent(userId) + '/',
                    {{ credentials: 'include' }}
                );
                const historyResponse = await fetch(
                    apiBase + '/api/v1/accounts/users/' + encodeURIComponent(userId) + '/history/?page_size=50',
                    {{ credentials: 'include' }}
                );
                const profile = profileResponse.ok ? await profileResponse.json() : null;
                const historyBody = historyResponse.ok ? await historyResponse.json() : {{}};
                return JSON.stringify({{
                    status: 'ok',
                    user: body,
                    profile,
                    history: Array.isArray(historyBody.results) ? historyBody.results : [],
                    message: 'Account status updated.'
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=PortalState.handle_admin_user_action_result)

    @rx.event
    def handle_admin_user_action_result(self, result: str):
        self.admin_user_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.admin_user_error = "The account action response could not be read."
            return

        if data.get("status") != "ok":
            self.admin_user_error = data.get("message", "The account action failed.")
            return

        user = data.get("user", {})
        if data.get("profile"):
            self._set_admin_user_profile(data["profile"], data.get("history", []))
        elif str(user.get("id", "")) == self.admin_selected_user_id:
            selected = dict(self.admin_selected_user)
            selected["status"] = user.get("status", selected.get("status", ""))
            selected["updated_at"] = user.get("updated_at", selected.get("updated_at", ""))
            self.admin_selected_user = selected
        self.admin_user_success = data.get("message", "Account status updated.")
        return PortalState.load_admin_user_directory(
            self.admin_user_page_key,
            self.admin_user_page,
        )

    @rx.event
    def reset_selected_user_password(self):
        if not self.admin_selected_user_id:
            self.admin_password_reset_error = "Choose an account before setting a temporary password."
            return
        if self.admin_selected_user_id == self.admin_current_user_id:
            self.admin_password_reset_error = "Use password change for your own account."
            return
        self.admin_user_profile_loading = True
        self.admin_password_reset_error = ""
        self.admin_user_profile_success = ""
        script = f"""
        (async () => {{
            const passwordInput = document.getElementById('admin-reset-password');
            const confirmationInput = document.getElementById('admin-reset-password-confirmation');
            try {{
                const reason = document.getElementById('admin-reset-password-reason')?.value.trim();
                if (!passwordInput?.value || !confirmationInput?.value || !reason) {{
                    return JSON.stringify({{ status: 'error', message: 'Enter the temporary password, confirmation, and reason.' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token.' }});
                const csrf = await csrfResponse.json();
                const response = await fetch(
                    {json.dumps(API_BASE + "/api/v1/accounts/users/" + self.admin_selected_user_id + "/password-reset/")},
                    {{
                        method: 'POST',
                        credentials: 'include',
                        headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                        body: JSON.stringify({{
                            password: passwordInput.value,
                            password_confirmation: confirmationInput.value,
                            reason
                        }})
                    }}
                );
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
                            'Password reset failed (HTTP ' + response.status + ').')
                    }});
                }}
                return JSON.stringify({{ status: 'ok', message: data.detail || 'Temporary password set.' }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }} finally {{
                if (passwordInput) passwordInput.value = '';
                if (confirmationInput) confirmationInput.value = '';
            }}
        }})()
        """
        return rx.call_script(
            script,
            callback=PortalState.handle_selected_user_password_reset,
        )

    @rx.event
    def handle_selected_user_password_reset(self, result: str):
        self.admin_user_profile_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.admin_password_reset_error = "The password reset response could not be read."
            return
        if data.get("status") != "ok":
            self.admin_password_reset_error = data.get("message", "Password reset failed.")
            return
        self.admin_password_reset_error = ""
        self.admin_user_profile_success = data.get("message", "Temporary password set.")

    @rx.event
    def handle_page_result(self, result: str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = None
        if data is not None and self._is_stale(data):
            return
        self.loading = False
        self.auth_checked = True
        if data is None:
            self.error_message = "The API response could not be read."
            return

        status = data.get("status")
        if status in ("anonymous", "inactive"):
            self._clear_user()
            return
        if status == "error":
            self.error_message = data.get("message", "The page data could not be loaded.")
            return
        if status == "forbidden":
            self._set_user(data)
            self.error_message = "This page is not available for your account role."
            return
        if status != "ok":
            self.error_message = "The API returned an unexpected response."
            return

        self._set_user(data)
        spec = PAGE_SPECS[self.page_key]
        selected = spec.get("table_resource")
        resources = data.get("resources", {})
        resource = resources.get(selected, {}) if selected else {}
        if resource.get("error"):
            self.error_message = resource["error"]
            self.table_rows = []
            self.total_records = 0
            self.has_next = False
        else:
            self.error_message = ""
            self.table_rows = resource.get("rows", [])
            self.total_records = int(resource.get("count", len(self.table_rows)))
            self.has_next = bool(resource.get("has_next", False))

        table_spec = spec.get("resources", {}).get(selected, {}) if selected else {}
        self.columns = [
            field.replace("_", " ").title()
            for field in table_spec.get("fields", [])
        ]
        self.table_grid_columns = (
            f"repeat({max(1, len(self.columns))}, minmax(140px, 1fr))"
        )
        self.stats = self._build_dashboard_stats(spec, resources)
        self.sidebar_open = False

    @rx.event
    def set_search(self, value: str):
        self.search_text = value
        self.current_page = 1

    @rx.event
    def toggle_sidebar(self):
        self.sidebar_open = not self.sidebar_open

    def _set_user(self, data: dict):
        user_id = int(data.get("id") or 0)
        if self.user_id and self.user_id != user_id:
            self._clear_data()
        # Only called with a user the API has just confirmed.
        self.auth_checked = True
        self._session_confirmed_at = time.monotonic()
        self.authenticated = True
        self.user_id = user_id
        self.user_full_name = data.get("full_name", "")
        self.user_phone = data.get("phone", "")
        self.user_role = data.get("role", "")
        self.user_status = data.get("account_status", "")

    def _clear_user(self):
        self._session_confirmed_at = 0.0
        self.authenticated = False
        self.user_id = 0
        self.user_full_name = ""
        self.user_phone = ""
        self.user_role = ""
        self.user_status = ""
        self._clear_data()

    def _clear_data(self):
        self.columns = []
        self.table_rows = []
        self.table_grid_columns = "repeat(1, minmax(140px, 1fr))"
        self.total_records = 0
        self.current_page = 1
        self.has_next = False
        self.stats = []
        self.search_text = ""
        self.admin_user_rows = []
        self.admin_user_total = 0
        self.admin_user_page = 1
        self.admin_user_has_next = False
        self.admin_user_search = ""
        self.admin_user_role_filter = "All roles"
        self.admin_user_status_filter = "All statuses"
        self.admin_user_loading = False
        self.admin_user_error = ""
        self.admin_user_success = ""
        self.admin_current_user_id = ""
        self.admin_selected_user_id = ""
        self.admin_selected_user = {}
        self.admin_user_history = []
        self.admin_user_profile_loading = False
        self.admin_user_profile_error = ""
        self.admin_create_role = "DRIVER"
        self.admin_user_page_key = "admin-users"

    def _build_dashboard_stats(self, spec: dict, resources: dict) -> list[list[str]]:
        page_key = next(
            (key for key, candidate in PAGE_SPECS.items() if candidate is spec),
            "",
        )

        def find_count(resource_name: str, label: str, count_index: int = 1):
            resource = resources.get(resource_name, {})
            if resource.get("error"):
                return "Unavailable"
            for row in resource.get("rows", []):
                if len(row) > count_index and row[0] == label:
                    try:
                        return int(row[count_index])
                    except (TypeError, ValueError):
                        return 0
            return 0

        def get_total(resource_name: str):
            if resources.get(resource_name, {}).get("error"):
                return "Unavailable"
            return int(resources.get(resource_name, {}).get("count", 0))

        if page_key == "admin-dashboard":
            expense_total = 0.0
            expenses_unavailable = bool(resources.get("expenses", {}).get("error"))
            for row in resources.get("expenses", {}).get("rows", []):
                if len(row) > 1:
                    try:
                        expense_total += float(row[1])
                    except (TypeError, ValueError):
                        continue
            return [
                ["Brand Ambassadors", str(find_count("users", "BRAND_AMBASSADOR")), "All account statuses"],
                ["SIM lines in stock", str(find_count("lines", "IN_STOCK")), "Live line-status report"],
                ["Registered SIM lines", str(find_count("lines", "REGISTERED")), "Live line-status report"],
                ["Vehicles", str(get_total("vehicles")), "Live fleet register"],
                ["Trips in progress", str(find_count("trips", "IN_PROGRESS")), "Live trip-status report"],
                [
                    "Operational expenses",
                    "Unavailable" if expenses_unavailable else f"KES {expense_total:,.2f}",
                    "Non-void expense totals",
                ],
            ]
        if page_key == "ambassador-dashboard":
            return [
                ["Allocated lines", str(get_total("lines")), "Scoped to your account"],
                ["Field activity records", str(get_total("activities")), "Scoped to your account"],
                ["Notifications", str(get_total("notifications")), "Scoped to your account"],
            ]
        if page_key == "driver-dashboard":
            return [
                ["Assigned trips", str(get_total("trips")), "Scoped to your account"],
                ["Reported incidents", str(get_total("incidents")), "Scoped to your account"],
                ["Notifications", str(get_total("notifications")), "Scoped to your account"],
            ]
        return []
