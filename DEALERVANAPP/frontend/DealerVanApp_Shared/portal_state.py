import json
import os
import re
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

import reflex as rx

API_BASE = os.environ.get("DEALERVAN_API_URL", "http://localhost:8000").rstrip("/")
ME_URL = f"{API_BASE}/api/v1/accounts/me/"
# How long a confirmed session is trusted before it is checked again.
SESSION_RECHECK_SECONDS = 60
CSRF_URL = f"{API_BASE}/api/v1/accounts/csrf-token/"
LOGIN_URL = f"{API_BASE}/api/v1/accounts/login/"
LOGOUT_URL = f"{API_BASE}/api/v1/accounts/logout/"

DASHBOARD_PAGES = ("admin-dashboard", "ambassador-dashboard", "driver-dashboard")
NOTIFICATIONS_URL = f"{API_BASE}/api/v1/notifications/"
DASHBOARD_URL = f"{API_BASE}/api/v1/reports/dashboard/"
NAIROBI = ZoneInfo("Africa/Nairobi")

_ENUM_VALUE = re.compile(r"^[A-Z]+(_[A-Z]+)*$")
_ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _readable_cell(value: str) -> str:
    """Turn API codes and ISO timestamps into text people read easily.

    ACTION_REQUIRED -> Action required, 2026-12-11T23:00:53+03:00 -> 11 Dec 2026, 23:00.
    Serial numbers, references and plates are left alone.
    """
    if not isinstance(value, str):
        return value
    if _ENUM_VALUE.match(value) and len(value) > 3:
        return value.replace("_", " ").capitalize()
    if _ISO_DATETIME.match(value):
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            return value
        if moment.tzinfo is not None:
            moment = moment.astimezone(NAIROBI)
        return moment.strftime("%-d %b %Y, %H:%M")
    if _ISO_DATE.match(value):
        try:
            return datetime.fromisoformat(value).strftime("%-d %b %Y")
        except ValueError:
            return value
    return value


def _api_write_script(method: str, url: str, body: str = "null", before: str = "") -> str:
    """JavaScript that sends a CSRF-protected request and returns {status, data|message}.

    `body` is a JavaScript expression; `before` runs first and may return early.
    """
    return f"""
    (async () => {{
        try {{
            {before}
            const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
            if (!csrfResponse.ok) {{
                return JSON.stringify({{ status: 'error', message: 'Could not start a secure request. Refresh and try again.' }});
            }}
            const csrf = await csrfResponse.json();
            const payload = {body};
            const response = await fetch({json.dumps(url)}, {{
                method: {json.dumps(method)},
                credentials: 'include',
                headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                body: payload === null ? undefined : JSON.stringify(payload)
            }});
            let data = {{}};
            try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
            if (!response.ok) {{
                const detail = data.detail;
                const messages = detail && typeof detail === 'object'
                    ? Object.values(detail).flat(Infinity)
                    : Object.values(data).flat(Infinity).filter((item) => typeof item === 'string');
                return JSON.stringify({{
                    status: 'error',
                    http: response.status,
                    message: (typeof detail === 'string' && detail) ||
                        (messages.length ? String(messages[0]) : 'Request failed (HTTP ' + response.status + ').')
                }});
            }}
            return JSON.stringify({{ status: 'ok', data }});
        }} catch (error) {{
            return JSON.stringify({{ status: 'error', message: 'Could not reach the server. Check your connection and try again.' }});
        }}
    }})()
    """


USER_ROLE_LABELS = {
    "ADMINISTRATOR": "Administrator",
    "BRAND_AMBASSADOR": "Brand Ambassador",
    "DRIVER": "Driver",
}
USER_STATUS_LABELS = {
    "PENDING": "Pending",
    "ACTIVE": "Active",
    "SUSPENDED": "Suspended",
    "DEACTIVATED": "Deactivated",
    "REJECTED": "Rejected",
}
ROLE_FILTER_OPTIONS = ["All roles", *USER_ROLE_LABELS.values()]
STATUS_FILTER_OPTIONS = ["All statuses", *USER_STATUS_LABELS.values()]
ACCOUNT_HISTORY_LABELS = {
    "ACCOUNT_REGISTERED": "Registered",
    "ACCOUNT_CREATED_BY_ADMIN": "Account created",
    "ACCOUNT_APPROVE": "Approved",
    "ACCOUNT_REJECT": "Rejected",
    "ACCOUNT_SUSPEND": "Suspended",
    "ACCOUNT_REACTIVATE": "Reactivated",
    "ACCOUNT_DEACTIVATE": "Deactivated",
    "ACCOUNT_PASSWORD_CHANGED": "Changed their password",
    "ACCOUNT_PASSWORD_RESET_BY_ADMIN": "Temporary password set",
    "ACCOUNT_PASSWORD_RESET_LINK_CREATED": "Password reset link created",
    "ACCOUNT_PASSWORD_RESET_BY_LINK": "Password reset with a link",
    "ACCOUNT_IMPERSONATION_STARTED": "Administrator signed in as this user",
    "ACCOUNT_IMPERSONATION_ENDED": "Administrator signed out of this user",
}

# What each account action dialog says: title, explanation, confirm label, destructive?
USER_ACTION_COPY = {
    "approve": ("Approve {name}?", "They can sign in straight away as a {role}.", "Approve", False),
    "reject": ("Reject {name}?", "They won't be able to sign in. You can reactivate them later.", "Reject", True),
    "suspend": ("Suspend {name}?", "They are signed out and can't sign in until reactivated.", "Suspend", True),
    "deactivate": (
        "Deactivate {name}?",
        "Use this when someone leaves. Their records stay intact and you can reactivate them later.",
        "Deactivate",
        True,
    ),
    "reactivate": ("Reactivate {name}?", "They can sign in again as a {role}.", "Reactivate", False),
    "impersonate": (
        "Log in as {name}?",
        (
            "You'll see DealerVan exactly as this {role} does, and anything you do is done as them. "
            "This is recorded in the audit log. Use the banner at the top to return to your account."
        ),
        "Log in as user",
        False,
    ),
    "delete": (
        "Delete {name}?",
        (
            "This permanently removes the account. Users linked to SIM lines, trips, expenses or "
            "other records can't be deleted; deactivate them instead."
        ),
        "Delete user",
        True,
    ),
}


def _initials(name: str) -> str:
    parts = [part for part in (name or "").replace("_", " ").split() if part]
    return "".join(part[0] for part in parts[:2]).upper() or "?"


ROLE_PREFIX = {
    "ADMINISTRATOR": "/admin",
    "BRAND_AMBASSADOR": "/ambassador",
    "DRIVER": "/driver",
}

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
            "incidents": {
                "path": "/api/v1/fleet/incidents/",
                "fields": ["id", "incident_type", "status", "location", "occurred_at"],
            },
        },
        "table_resource": "incidents",
        "note": "",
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
        "title": "SIM boxes",
        "description": "Boxes of SIM cards: who has them and how many are left.",
        "role": "ADMINISTRATOR",
        "resources": {},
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
    "admin-settings": {
        "route": "/admin/settings",
        "title": "Settings",
        "description": "Your profile, security and notification preferences.",
        "role": "ADMINISTRATOR",
        "resources": {},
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
        },
        "table_resource": "lines",
        "note": "",
    },
    "ambassador-lines": {
        "route": "/ambassador/lines",
        "title": "My boxes & SIMs",
        "description": "Your boxes, how many cards are left, and every SIM given to you.",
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
    "ambassador-settings": {
        "route": "/ambassador/settings",
        "title": "Settings",
        "description": "Your profile, security and notification preferences.",
        "role": "BRAND_AMBASSADOR",
        "resources": {},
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
        "title": "Sell a SIM",
        "description": "Scan the SIM, add the customer's name and phone, and mark it sold.",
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
        },
        "table_resource": "trips",
        "note": "",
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
    "driver-batches": {
        "route": "/driver/boxes",
        "title": "Boxes to deliver",
        "description": "SIM boxes you are delivering to Brand Ambassadors.",
        "role": "DRIVER",
        "resources": {},
        "note": "",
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
    "driver-settings": {
        "route": "/driver/settings",
        "title": "Settings",
        "description": "Your profile, security and notification preferences.",
        "role": "DRIVER",
        "resources": {},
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
    """Return the event(s) that load a page handled by a feature state, or None."""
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
    if page_key in ("admin-batches", "driver-batches"):
        from .batch_state import BoxState

        return BoxState.load(page_key)
    if page_key in (
        "admin-lines",
        "ambassador-lines",
        "ambassador-registration",
    ):
        from .batch_state import BoxState
        from .line_state import LineState

        events = [LineState.load_page(page_key, page_number)]
        if page_key != "admin-lines":
            events.append(BoxState.load(page_key))
        return events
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
    registration_role: str = "Driver"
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
    dashboard_metrics: dict[str, str] = rx.field(default_factory=dict)
    dashboard_loading: bool = False
    dashboard_error: str = ""
    dashboard_updated_at: str = ""
    greeting_period: str = "Welcome back"
    notifications: list[dict[str, str]] = rx.field(default_factory=list)
    notifications_unread: int = 0
    notifications_error: str = ""
    admin_user_rows: list[dict[str, str]] = rx.field(default_factory=list)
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
    admin_user_history: list[dict[str, str]] = rx.field(default_factory=list)
    admin_user_profile_loading: bool = False
    admin_user_profile_error: str = ""
    admin_user_profile_success: str = ""
    admin_password_reset_error: str = ""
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
    admin_create_role: str = "Driver"
    impersonator_name: str = ""
    user_profile_open: bool = False
    create_user_open: bool = False
    user_dialog_kind: str = ""
    user_dialog_user_id: str = ""
    user_dialog_user_name: str = ""
    user_dialog_user_role: str = ""
    user_dialog_title: str = ""
    user_dialog_text: str = ""
    user_dialog_confirm: str = ""
    user_dialog_danger: bool = False
    user_dialog_busy: bool = False
    user_dialog_error: str = ""
    reset_link_open: bool = False
    reset_link_loading: bool = False
    reset_link_error: str = ""
    reset_link_url: str = ""
    reset_link_name: str = ""
    reset_link_hours: str = "24"
    reset_link_whatsapp: str = ""
    reset_link_sms: str = ""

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
                const role = {json.dumps(self._role_code(self.registration_role) or "DRIVER")};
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
            loader = self._page_loader(page_key)
            events = list(loader) if isinstance(loader, list) else [loader]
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
                    account_status: user.status || '',
                    impersonator: user.impersonator ? (user.impersonator.full_name || 'an Administrator') : ''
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
            return [
                PortalState.load_page(self.requested_page_key),
                PortalState.load_notifications,
            ]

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
        page_size = 8 if page_key in DASHBOARD_PAGES else 50
        for name, resource in spec.get("resources", {}).items():
            path = resource["path"]
            if "?" in path:
                path = f"{path}&page_size={page_size}&page={self.current_page}"
            else:
                path = f"{path}?page_size={page_size}&page={self.current_page}"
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
            const role = {json.dumps(self._role_code(self.admin_user_role_filter))};
            const status = {json.dumps(self._status_code(self.admin_user_status_filter))};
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
                    if (role) params.set('role', role);
                    if (pageKey === 'admin-approvals') {{
                        params.set('status', 'PENDING');
                    }} else if (status) {{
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
                            account_status: user.status || '',
                            impersonator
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
                const impersonator = user.impersonator ? (user.impersonator.full_name || 'an Administrator') : '';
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
        return rx.call_script(
            self._with_epoch(script), callback=PortalState.handle_admin_user_directory_result
        )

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
        self.admin_user_rows = [self._user_row(user) for user in data.get("results", [])]
        self.admin_user_total = int(data.get("count", 0))
        self.admin_user_has_next = bool(data.get("has_next", False))
        self.admin_user_error = ""
        self.sidebar_open = False

    @rx.event
    def set_admin_user_search(self, value: str):
        self.admin_user_search = value

    @rx.event
    def admin_user_search_key(self, key: str):
        if key == "Enter":
            return PortalState.search_admin_users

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
        row = self._user_row(profile)
        row.update(
            {
                "county": organization.get("county") or "Not assigned",
                "outlet": organization.get("outlet") or "Not assigned",
                "created_at": _readable_cell(profile.get("created_at", "")),
                "updated_at": _readable_cell(profile.get("updated_at", "")),
            }
        )
        self.admin_selected_user = row
        self.admin_selected_user_id = row["id"]
        history_rows = []
        for event in history:
            action = event.get("action", "")
            previous = USER_STATUS_LABELS.get(event.get("previous_status") or "", "")
            new = USER_STATUS_LABELS.get(event.get("new_status") or "", "")
            history_rows.append(
                {
                    "action": ACCOUNT_HISTORY_LABELS.get(action, _readable_cell(action)),
                    "actor": (event.get("actor") or {}).get("full_name") or "System",
                    "when": _readable_cell(event.get("created_at", "")),
                    "reason": event.get("reason") or "",
                    "change": f"{previous} → {new}" if previous and new and previous != new else "",
                }
            )
        self.admin_user_history = history_rows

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
                        role: {json.dumps(self._role_code(self.admin_create_role) or "DRIVER")},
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

        self.admin_user_success = ""
        self.create_user_open = False
        return [
            rx.toast.success(
                "Account created as Pending. Approve it before they can sign in.",
                position="top-center",
            ),
            PortalState.load_admin_user_directory(self.admin_user_page_key, 1),
        ]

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


    # ----- User administration ----------------------------------------------------

    @staticmethod
    def _role_code(label: str) -> str:
        for code, text in USER_ROLE_LABELS.items():
            if label in (code, text):
                return code
        return ""

    @staticmethod
    def _status_code(label: str) -> str:
        for code, text in USER_STATUS_LABELS.items():
            if label in (code, text):
                return code
        return ""

    @staticmethod
    def _user_row(user: dict) -> dict[str, str]:
        organization = user.get("organization") or {}
        outlet = organization.get("outlet") or ""
        county = organization.get("county") or ""
        role = user.get("role", "")
        status = user.get("status", "")
        return {
            "id": str(user.get("id", "")),
            "full_name": user.get("full_name", "") or "Unnamed",
            "phone": user.get("phone", ""),
            "initials": _initials(user.get("full_name", "")),
            "role": role,
            "role_label": USER_ROLE_LABELS.get(role, _readable_cell(role)),
            "status": status,
            "status_label": USER_STATUS_LABELS.get(status, _readable_cell(status)),
            "assignment": " · ".join(part for part in (outlet, county) if part) or "Not assigned",
            "joined": _readable_cell(str(user.get("created_at", ""))[:10]),
        }

    @rx.event
    def set_create_user_open(self, value: bool):
        self.create_user_open = value
        if value:
            self.admin_user_error = ""

    @rx.event
    def open_user_profile(self, user_id: str):
        self.user_profile_open = True
        self.admin_selected_user = {}
        self.admin_user_history = []
        return PortalState.load_admin_user_profile(user_id)

    @rx.event
    def set_user_profile_open(self, value: bool):
        self.user_profile_open = value

    @rx.event
    def open_user_action(self, user_id: str, full_name: str, role_label: str, action: str):
        title, text, confirm, danger = USER_ACTION_COPY[action]
        role = role_label or "user"
        self.user_dialog_kind = action
        self.user_dialog_user_id = user_id
        self.user_dialog_user_name = full_name
        self.user_dialog_user_role = role_label
        self.user_dialog_title = title.format(name=full_name, role=role)
        self.user_dialog_text = text.format(name=full_name, role=role)
        self.user_dialog_confirm = confirm
        self.user_dialog_danger = danger
        self.user_dialog_busy = False
        self.user_dialog_error = ""

    @rx.event
    def deactivate_instead(self):
        return PortalState.open_user_action(
            self.user_dialog_user_id, self.user_dialog_user_name, self.user_dialog_user_role, "deactivate"
        )

    @rx.event
    def set_user_dialog_open(self, value: bool):
        if not value and not self.user_dialog_busy:
            self.user_dialog_kind = ""

    @rx.event
    def confirm_user_action(self):
        kind = self.user_dialog_kind
        user_id = self.user_dialog_user_id
        if not kind or not user_id:
            return
        self.user_dialog_busy = True
        self.user_dialog_error = ""
        reason = "(document.getElementById('user-action-reason')?.value || '').trim()"
        users = f"{API_BASE}/api/v1/accounts/users/{user_id}/"
        if kind == "delete":
            script = _api_write_script("DELETE", users, f"{{ reason: {reason} }}")
        elif kind == "impersonate":
            script = _api_write_script("POST", users + "impersonate/", f"{{ reason: {reason} }}")
        else:
            script = _api_write_script(
                "POST",
                f"{API_BASE}/api/v1/accounts/approvals/{user_id}/",
                f"{{ action: {json.dumps(kind)}, reason: {reason} }}",
            )
        return rx.call_script(script, callback=PortalState.handle_user_action_result)

    @rx.event
    def handle_user_action_result(self, result: str):
        self.user_dialog_busy = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = {"status": "error", "message": "The response could not be read."}
        if data.get("status") != "ok":
            self.user_dialog_error = data.get("message", "That didn't work. Try again.")
            return
        kind = self.user_dialog_kind
        user_id = self.user_dialog_user_id
        name = self.user_dialog_user_name
        self.user_dialog_kind = ""

        if kind == "impersonate":
            user = data.get("data") or {}
            self._set_user(
                {
                    "id": user.get("id"),
                    "full_name": user.get("full_name", ""),
                    "phone": user.get("phone", ""),
                    "role": user.get("role", ""),
                    "account_status": user.get("status", ""),
                    "impersonator": (user.get("impersonator") or {}).get("full_name", "an Administrator"),
                }
            )
            return rx.redirect(ROLE_HOME.get(self.user_role, "/"))

        done = {
            "delete": f"{name} was deleted.",
            "approve": f"{name} was approved and can now sign in.",
            "reject": f"{name} was rejected.",
            "suspend": f"{name} was suspended.",
            "deactivate": f"{name} was deactivated.",
            "reactivate": f"{name} was reactivated.",
        }.get(kind, "Done.")
        events = [
            rx.toast.success(done, position="top-center"),
            PortalState.load_admin_user_directory(self.admin_user_page_key, self.admin_user_page),
        ]
        if kind == "delete":
            if self.admin_selected_user_id == user_id:
                self.user_profile_open = False
                self.admin_selected_user_id = ""
                self.admin_selected_user = {}
        elif self.user_profile_open and self.admin_selected_user_id == user_id:
            events.append(PortalState.load_admin_user_profile(user_id))
        return events

    @rx.event
    def create_reset_link(self, user_id: str, full_name: str):
        self.reset_link_open = True
        self.reset_link_loading = True
        self.reset_link_error = ""
        self.reset_link_url = ""
        self.reset_link_name = full_name
        script = _api_write_script(
            "POST", f"{API_BASE}/api/v1/accounts/users/{user_id}/reset-link/"
        ).replace(
            "return JSON.stringify({ status: 'ok', data });",
            "data.origin = window.location.origin; return JSON.stringify({ status: 'ok', data });",
        )
        return rx.call_script(script, callback=PortalState.handle_reset_link)

    @rx.event
    def handle_reset_link(self, result: str):
        self.reset_link_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = {"status": "error", "message": "The response could not be read."}
        if data.get("status") != "ok":
            self.reset_link_error = data.get("message", "The reset link could not be created.")
            return
        link = data.get("data") or {}
        url = (
            f"{link.get('origin', '')}/reset-password?"
            + urlencode({"uid": link.get("uid", ""), "token": link.get("token", "")})
        )
        hours = str(link.get("expires_in_hours", 24))
        first_name = (link.get("full_name") or self.reset_link_name or "").split(" ")[0]
        message = (
            f"Hi {first_name}, use this link to set a new DealerVan password. "
            f"It works once and expires in {hours} hours: {url}"
        )
        phone_digits = re.sub(r"\D", "", link.get("phone", ""))
        self.reset_link_url = url
        self.reset_link_hours = hours
        self.reset_link_whatsapp = f"https://wa.me/{phone_digits}?text={quote(message)}"
        self.reset_link_sms = f"sms:{link.get('phone', '')}?body={quote(message)}"
        self.reset_link_error = ""
        if self.user_profile_open and self.admin_selected_user_id:
            return PortalState.load_admin_user_profile(self.admin_selected_user_id)

    @rx.event
    def set_reset_link_open(self, value: bool):
        self.reset_link_open = value

    @rx.event
    def copy_reset_link(self):
        return [
            rx.set_clipboard(self.reset_link_url),
            rx.toast.success("Link copied. Paste it in a private message.", position="top-center"),
        ]

    @rx.event
    def stop_impersonating(self):
        self.loading = True
        script = _api_write_script("POST", f"{API_BASE}/api/v1/accounts/impersonate/stop/")
        return rx.call_script(script, callback=PortalState.handle_stop_impersonating)

    @rx.event
    def handle_stop_impersonating(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = {"status": "error", "message": "The response could not be read."}
        if data.get("status") != "ok":
            if data.get("http") in (401, 403):
                self._clear_user()
                return rx.redirect("/")
            return rx.toast.error(data.get("message", "Couldn't return to your account."), position="top-center")
        user = data.get("data") or {}
        self._set_user(
            {
                "id": user.get("id"),
                "full_name": user.get("full_name", ""),
                "phone": user.get("phone", ""),
                "role": user.get("role", ""),
                "account_status": user.get("status", ""),
                "impersonator": "",
            }
        )
        return rx.redirect("/admin/users")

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
            self.table_rows = [[_readable_cell(cell) for cell in row] for row in resource.get("rows", [])]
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
        self.sidebar_open = False
        if self.page_key in DASHBOARD_PAGES:
            return PortalState.load_dashboard_metrics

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
        if "impersonator" in data:
            self.impersonator_name = data.get("impersonator") or ""

    def _clear_user(self):
        self._session_confirmed_at = 0.0
        self.authenticated = False
        self.user_id = 0
        self.user_full_name = ""
        self.user_phone = ""
        self.user_role = ""
        self.user_status = ""
        self.impersonator_name = ""
        self._clear_data()

    def _clear_data(self):
        self.columns = []
        self.table_rows = []
        self.table_grid_columns = "repeat(1, minmax(140px, 1fr))"
        self.total_records = 0
        self.current_page = 1
        self.has_next = False
        self.dashboard_metrics = {}
        self.dashboard_error = ""
        self.dashboard_updated_at = ""
        self.notifications = []
        self.notifications_unread = 0
        self.notifications_error = ""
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
        self.admin_create_role = "Driver"
        self.admin_user_page_key = "admin-users"
        self.user_profile_open = False
        self.create_user_open = False
        self.user_dialog_kind = ""
        self.reset_link_open = False

    # ----- Greeting -------------------------------------------------------------

    @rx.var
    def first_name(self) -> str:
        parts = self.user_full_name.split()
        return parts[0] if parts else "there"

    @rx.var
    def user_initials(self) -> str:
        parts = [part for part in self.user_full_name.split() if part]
        if not parts:
            return "?"
        return "".join(part[0] for part in parts[:2]).upper()

    @rx.var
    def role_prefix(self) -> str:
        return ROLE_PREFIX.get(self.user_role, "/")

    # ----- Live dashboard metrics ----------------------------------------------

    def _metric(self, key: str) -> int:
        try:
            return int(self.dashboard_metrics.get(key, "0") or 0)
        except ValueError:
            return 0

    @staticmethod
    def _plural(count: int, singular: str, plural: str = "") -> str:
        return f"{count:,} {singular if count == 1 else (plural or singular + 's')}"

    @staticmethod
    def _kes(value: str, compact: bool = False) -> str:
        try:
            amount = Decimal(value or "0")
        except (InvalidOperation, ValueError):
            amount = Decimal(0)
        if compact and amount >= 1_000_000:
            return f"KES {amount / 1_000_000:,.1f}M"
        if compact and amount >= 10_000:
            return f"KES {amount / 1_000:,.0f}K"
        return f"KES {amount:,.2f}"

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def dashboard_ready(self) -> bool:
        return bool(self.dashboard_metrics)

    @rx.var(cache=False)
    def today_label(self) -> str:
        return datetime.now(NAIROBI).strftime("%A, %-d %B")

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def attention_items(self) -> list[dict[str, str]]:
        """Things the user should act on, most urgent first. Empty means all clear."""
        if not self.dashboard_metrics:
            return []
        m = self._metric
        items: list[dict[str, str]] = []

        def add(tone, icon, title, detail, action, href):
            items.append(
                {"tone": tone, "icon": icon, "title": title, "detail": detail, "action": action, "href": href}
            )

        if self.user_role == "ADMINISTRATOR":
            if m("incidents_action_required"):
                add(
                    "critical", "octagon-alert",
                    self._plural(m("incidents_action_required"), "incident needs action", "incidents need action"),
                    f"{m('incidents_open'):,} open in total",
                    "Review incidents", "/admin/incidents",
                )
            elif m("incidents_open"):
                add(
                    "serious", "triangle-alert",
                    self._plural(m("incidents_open"), "open incident"),
                    "Reported or under review",
                    "Review incidents", "/admin/incidents",
                )
            if m("pending_approvals"):
                add(
                    "warning", "user-round-check",
                    self._plural(m("pending_approvals"), "account waiting for approval", "accounts waiting for approval"),
                    "New Brand Ambassadors and Drivers can't sign in until approved",
                    "Review accounts", "/admin/approvals",
                )
            if m("vehicles_out_of_service"):
                add(
                    "serious", "circle-off",
                    self._plural(m("vehicles_out_of_service"), "vehicle out of service", "vehicles out of service"),
                    "Not available for trips",
                    "Open fleet", "/admin/vehicles",
                )
            if m("vehicles_under_maintenance"):
                add(
                    "info", "wrench",
                    self._plural(m("vehicles_under_maintenance"), "vehicle in maintenance", "vehicles in maintenance"),
                    "Check service records and return dates",
                    "Open maintenance", "/admin/maintenance",
                )
            if m("lines_in_stock") == 0:
                add(
                    "warning", "package-open",
                    "No SIM lines in stock",
                    "Add a box of SIM cards before giving more out",
                    "Add a box", "/admin/batches",
                )
        elif self.user_role == "BRAND_AMBASSADOR":
            if m("lines_allocated"):
                add(
                    "warning", "scan-line",
                    self._plural(m("lines_allocated"), "SIM card left to sell", "SIM cards left to sell"),
                    "In your boxes and not yet sold to a customer",
                    "Sell a SIM", "/ambassador/register-sim",
                )
            if m("activities_today") == 0:
                add(
                    "info", "clipboard-list",
                    "No field activity logged today",
                    "Record your visits and distributions as you go",
                    "Log activity", "/ambassador/activities",
                )
            if m("notifications_unread"):
                add(
                    "info", "bell",
                    self._plural(m("notifications_unread"), "unread notification"),
                    "Messages from your administrators",
                    "Read now", "/ambassador/notifications",
                )
        elif self.user_role == "DRIVER":
            if m("incidents_open"):
                add(
                    "serious", "triangle-alert",
                    self._plural(m("incidents_open"), "open incident"),
                    "Follow up with your administrator if anything has changed",
                    "My incidents", "/driver/incidents",
                )
            if m("notifications_unread"):
                add(
                    "info", "bell",
                    self._plural(m("notifications_unread"), "unread notification"),
                    "Messages from your administrators",
                    "Read now", "/driver/notifications",
                )
        return items

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def kpis(self) -> list[dict[str, str]]:
        """The handful of headline figures shown in one row."""
        if not self.dashboard_metrics:
            return []
        m = self._metric
        d = self.dashboard_metrics

        def kpi(label, value, detail, href):
            return {"label": label, "value": value, "detail": detail, "href": href}

        if self.user_role == "ADMINISTRATOR":
            return [
                kpi(
                    "Field team",
                    f"{m('ambassadors_active') + m('drivers_active'):,}",
                    f"{self._plural(m('ambassadors_active'), 'ambassador')} · {self._plural(m('drivers_active'), 'driver')}",
                    "/admin/users",
                ),
                kpi(
                    "Trips today",
                    f"{m('trips_today'):,}",
                    f"{m('trips_in_progress'):,} on the road now",
                    "/admin/trips",
                ),
                kpi(
                    "SIMs registered this month",
                    f"{m('lines_registered_month'):,}",
                    f"{m('lines_registered'):,} registered in total",
                    "/admin/reports/registrations",
                ),
                kpi(
                    "Spend this month",
                    self._kes(d.get("expenses_month", "0"), compact=True),
                    f"{self._kes(d.get('expenses_total', '0'), compact=True)} all time",
                    "/admin/expenses",
                ),
            ]
        if self.user_role == "BRAND_AMBASSADOR":
            return [
                kpi(
                    "Registered this month",
                    f"{m('registrations_month'):,}",
                    f"{m('lines_registered'):,} in total",
                    "/ambassador/register-sim",
                ),
                kpi(
                    "Activities today",
                    f"{m('activities_today'):,}",
                    f"{m('activities_month'):,} this month",
                    "/ambassador/activities",
                ),
                kpi(
                    "Customers reached",
                    f"{m('customers_month'):,}",
                    "This month",
                    "/ambassador/activities",
                ),
            ]
        if self.user_role == "DRIVER":
            return [
                kpi("Upcoming trips", f"{m('trips_upcoming'):,}", "Scheduled or assigned", "/driver/trips"),
                kpi("Completed trips", f"{m('trips_completed'):,}", "All time", "/driver/trips"),
                kpi(
                    "Incidents reported",
                    f"{m('incidents_total'):,}",
                    f"{m('incidents_open'):,} still open",
                    "/driver/incidents",
                ),
            ]
        return []

    def _segments(self, parts: list[tuple[str, str, str]]) -> list[dict[str, str]]:
        """Parts of one whole for a segmented bar: name, metric key, colour class."""
        values = [(name, self._metric(key), tone) for name, key, tone in parts]
        total = sum(value for _, value, _ in values)
        segments = []
        for name, value, tone in values:
            share = (value / total * 100) if total else 0
            segments.append(
                {
                    "name": name,
                    "value": f"{value:,}",
                    "share": f"{share:.0f}%" if total else "—",
                    "width": f"{share:.4f}%",
                    "tone": tone,
                    "show": "true" if value else "false",
                    "label": f"{name}: {value:,} ({share:.0f}%)" if total else f"{name}: 0",
                }
            )
        return segments

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def sim_segments(self) -> list[dict[str, str]]:
        if self.user_role == "ADMINISTRATOR":
            return self._segments(
                [
                    ("In stock", "lines_in_stock", "ord-1"),
                    ("Allocated", "lines_allocated", "ord-2"),
                    ("Registered", "lines_registered", "ord-3"),
                    ("Deactivated", "lines_deactivated", "muted"),
                ]
            )
        if self.user_role == "BRAND_AMBASSADOR":
            return self._segments(
                [
                    ("Waiting to register", "lines_allocated", "ord-2"),
                    ("Registered", "lines_registered", "ord-3"),
                ]
            )
        return []

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def sim_total(self) -> str:
        keys = (
            ("lines_in_stock", "lines_allocated", "lines_registered", "lines_deactivated")
            if self.user_role == "ADMINISTRATOR"
            else ("lines_allocated", "lines_registered")
        )
        return f"{sum(self._metric(key) for key in keys):,}"

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def fleet_segments(self) -> list[dict[str, str]]:
        if self.user_role != "ADMINISTRATOR":
            return []
        return self._segments(
            [
                ("Available", "vehicles_available", "cat-1"),
                ("Assigned", "vehicles_assigned", "cat-2"),
                ("On a trip", "vehicles_on_trip", "cat-3"),
                ("In maintenance", "vehicles_under_maintenance", "cat-4"),
                ("Out of service", "vehicles_out_of_service", "cat-5"),
            ]
        )

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def fleet_total(self) -> str:
        return f"{self._metric('vehicles_active'):,}"

    @rx.var(deps=["dashboard_metrics", "user_role"], auto_deps=False)
    def driver_vehicle(self) -> dict[str, str]:
        d = self.dashboard_metrics
        return {
            "registration": d.get("vehicle_registration", ""),
            "status": d.get("vehicle_status", ""),
            "next_reference": d.get("next_trip_reference", ""),
            "next_route": d.get("next_trip_route", ""),
            "next_date": self._friendly_date(d.get("next_trip_date", "")),
            "active_reference": d.get("active_trip_reference", ""),
            "active_route": d.get("active_trip_route", ""),
        }

    @staticmethod
    def _friendly_date(value: str) -> str:
        if not value:
            return ""
        try:
            day = datetime.fromisoformat(value).date()
        except ValueError:
            return value
        today = datetime.now(NAIROBI).date()
        delta = (day - today).days
        if delta == 0:
            return "Today"
        if delta == 1:
            return "Tomorrow"
        if delta == -1:
            return "Yesterday"
        return day.strftime("%a %-d %b")

    @rx.event
    def load_dashboard_metrics(self):
        if self.page_key not in DASHBOARD_PAGES:
            return
        self.dashboard_loading = True
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(DASHBOARD_URL)}, {{ credentials: 'include' }});
                let body = {{}};
                try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                if (!response.ok) {{
                    return JSON.stringify({{ status: 'error', message: body.detail || ('Dashboard request failed (HTTP ' + response.status + ').') }});
                }}
                return JSON.stringify({{ status: 'ok', data: body }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: 'Could not reach the dashboard API.' }});
            }}
        }})()
        """
        return rx.call_script(self._with_epoch(script), callback=PortalState.handle_dashboard_metrics)

    @rx.event
    def handle_dashboard_metrics(self, result: str):
        try:
            payload = json.loads(result)
        except json.JSONDecodeError:
            self.dashboard_loading = False
            self.dashboard_error = "The dashboard response could not be read."
            return
        if self._is_stale(payload):
            return
        self.dashboard_loading = False
        if payload.get("status") != "ok":
            # Keep the last good figures visible, but say they could not be refreshed.
            self.dashboard_error = payload.get("message", "The dashboard could not be refreshed.")
            return
        data = payload.get("data", {})
        if data.get("role") != self.user_role:
            return
        metrics = data.get("metrics", {})
        self.dashboard_metrics = {key: str(val) for key, val in metrics.items()}
        if "notifications_unread" in metrics:
            self.notifications_unread = int(metrics["notifications_unread"])
        self.dashboard_error = ""
        generated = self._parse_time(data.get("generated_at", ""))
        if generated:
            self.dashboard_updated_at = generated.strftime("%H:%M")
            hour = generated.hour
            self.greeting_period = (
                "Good morning" if 5 <= hour < 12 else "Good afternoon" if 12 <= hour < 17 else "Good evening"
            )

    @rx.event
    def poll_live_data(self, _value: str = ""):
        """Runs every minute while a portal page is open."""
        if not self.authenticated:
            return
        events = [PortalState.load_notifications]
        if self.page_key in DASHBOARD_PAGES:
            events.append(PortalState.load_dashboard_metrics)
        return events

    # ----- In-app notifications --------------------------------------------------

    @rx.event
    def load_notifications(self):
        script = f"""
        (async () => {{
            const base = {json.dumps(NOTIFICATIONS_URL)};
            try {{
                const [latest, unread] = await Promise.all([
                    fetch(base + '?page_size=8', {{ credentials: 'include' }}),
                    fetch(base + '?is_read=false&page_size=1', {{ credentials: 'include' }}),
                ]);
                if (!latest.ok || !unread.ok) {{
                    return JSON.stringify({{ status: 'error', message: 'Notifications could not be loaded.' }});
                }}
                const latestBody = await latest.json();
                const unreadBody = await unread.json();
                const rows = Array.isArray(latestBody) ? latestBody : (latestBody.results || []);
                return JSON.stringify({{
                    status: 'ok',
                    unread: Number(unreadBody.count !== undefined ? unreadBody.count : 0),
                    items: rows.map((row) => ({{
                        id: String(row.id),
                        title: row.title || '',
                        body: row.body || '',
                        is_read: row.is_read ? 'true' : 'false',
                        created_at: row.created_at || ''
                    }}))
                }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: 'Could not reach the notifications API.' }});
            }}
        }})()
        """
        return rx.call_script(self._with_epoch(script), callback=PortalState.handle_notifications)

    @rx.event
    def handle_notifications(self, result: str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.notifications_error = "Notifications could not be read."
            return
        if self._is_stale(data):
            return
        if data.get("status") != "ok":
            self.notifications_error = data.get("message", "Notifications could not be loaded.")
            return
        self.notifications_error = ""
        self.notifications_unread = int(data.get("unread", 0))
        items = []
        for item in data.get("items", []):
            items.append({**item, "when": self._relative_time(item.get("created_at", ""))})
        self.notifications = items

    def _notification_action_script(self, path: str) -> str:
        return f"""
        (async () => {{
            try {{
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) return JSON.stringify({{ status: 'error' }});
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(NOTIFICATIONS_URL)} + {json.dumps(path)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'X-CSRFToken': csrf.csrfToken }}
                }});
                return JSON.stringify({{ status: response.ok ? 'ok' : 'error' }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error' }});
            }}
        }})()
        """

    @rx.event
    def mark_notification_read(self, notification_id: str):
        if not str(notification_id).isdigit():
            return
        return rx.call_script(
            self._notification_action_script(f"{notification_id}/read/"),
            callback=PortalState.handle_notification_action,
        )

    @rx.event
    def mark_all_notifications_read(self):
        return rx.call_script(
            self._notification_action_script("read_all/"),
            callback=PortalState.handle_notification_action,
        )

    @rx.event
    def handle_notification_action(self, result: str):
        try:
            ok = json.loads(result).get("status") == "ok"
        except json.JSONDecodeError:
            ok = False
        if not ok:
            self.notifications_error = "The notification could not be updated."
        events = [PortalState.load_notifications]
        if self.page_key in DASHBOARD_PAGES:
            events.append(PortalState.load_dashboard_metrics)
        return events

    # ----- Helpers ------------------------------------------------------------------

    @staticmethod
    def _parse_time(value: str):
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=NAIROBI)
        return parsed.astimezone(NAIROBI)

    @classmethod
    def _relative_time(cls, value: str) -> str:
        moment = cls._parse_time(value)
        if moment is None:
            return ""
        seconds = int((datetime.now(NAIROBI) - moment).total_seconds())
        if seconds < 60:
            return "Just now"
        if seconds < 3600:
            return f"{seconds // 60} min ago"
        if seconds < 86400:
            hours = seconds // 3600
            return f"{hours} hour{'s' if hours != 1 else ''} ago"
        if seconds < 7 * 86400:
            days = seconds // 86400
            return f"{days} day{'s' if days != 1 else ''} ago"
        return moment.strftime("%d %b %Y")
