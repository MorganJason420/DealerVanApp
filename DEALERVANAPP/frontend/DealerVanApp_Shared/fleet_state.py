import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState

VEHICLES_URL = f"{API_BASE}/api/v1/fleet/vehicles/"
MAINTENANCE_URL = f"{API_BASE}/api/v1/fleet/maintenance/"
COMPLIANCE_URL = f"{API_BASE}/api/v1/fleet/compliance/"


def _mutation_script(path: str, method: str, body: str, confirmation: str = "") -> str:
    return f"""
    (async () => {{
        try {{
            const payload = {body};
            {confirmation}
            const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
            if (!csrfResponse.ok) {{
                return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token.' }});
            }}
            const csrf = await csrfResponse.json();
            const response = await fetch({json.dumps(path)}, {{
                method: {json.dumps(method)},
                credentials: 'include',
                headers: {{
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf.csrfToken
                }},
                body: JSON.stringify(payload)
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
            return JSON.stringify({{ status: 'ok' }});
        }} catch (error) {{
            return JSON.stringify({{
                status: 'error',
                message: 'Could not reach the Django API. Check the backend and CORS configuration.'
            }});
        }}
    }})()
    """


class FleetState(rx.State):
    page_key: str = "admin-vehicles"
    loading: bool = False
    error: str = ""
    success: str = ""
    search: str = ""
    status_filter: str = "All statuses"
    category_filter: str = "All categories"
    page_number: int = 1
    total_records: int = 0
    has_next: bool = False
    records: list[list[str]] = rx.field(default_factory=list)
    vehicle_options: list[str] = rx.field(default_factory=list)
    expiring_records: list[list[str]] = rx.field(default_factory=list)
    vehicle_edit_id: str = ""
    status_vehicle_id: str = ""
    status_vehicle_name: str = ""
    selected_status: str = "AVAILABLE"
    history_vehicle_name: str = ""
    history_loading: bool = False
    history_error: str = ""
    history_status_rows: list[list[str]] = rx.field(default_factory=list)
    history_assignment_rows: list[list[str]] = rx.field(default_factory=list)
    history_maintenance_rows: list[list[str]] = rx.field(default_factory=list)
    history_compliance_rows: list[list[str]] = rx.field(default_factory=list)

    @rx.event
    def load_page(self, page_key: str, page_number: int = 1):
        self.page_key = page_key
        self.page_number = max(1, page_number)
        self.loading = True
        self.error = ""
        search = self.search.strip()
        status_filter = self.status_filter
        category_filter = self.category_filter
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const pageKey = {json.dumps(page_key)};
            const expectedRole = pageKey === 'driver-vehicle' ? 'DRIVER' : 'ADMINISTRATOR';
            const fetchJson = async (path) => {{
                const response = await fetch(apiBase + path, {{ credentials: 'include' }});
                let body = {{}};
                try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                if (!response.ok) {{
                    const detail = body.detail;
                    const messages = detail && typeof detail === 'object'
                        ? Object.values(detail).flat(Infinity)
                        : Object.values(body).flat(Infinity);
                    throw new Error((typeof detail === 'string' && detail) ||
                        (messages.length ? String(messages[0]) :
                        'Request failed (HTTP ' + response.status + ').'));
                }}
                return body;
            }};
            const rows = (data) => Array.isArray(data)
                ? data
                : (Array.isArray(data.results) ? data.results : []);
            try {{
                // Start loading the data while the session is checked.
                const dataPromise = (async () => {{
                    const params = new URLSearchParams({{
                        page_size: '50',
                        page: String({json.dumps(self.page_number)})
                    }});
                    if ({json.dumps(search)}) params.set('search', {json.dumps(search)});
                    let endpoint = '';
                    if (pageKey === 'admin-vehicles' || pageKey === 'driver-vehicle') {{
                        endpoint = '/api/v1/fleet/vehicles/?' + params.toString();
                        if (pageKey === 'admin-vehicles' &&
                            {json.dumps(status_filter)} !== 'All statuses') {{
                            params.set('status', {json.dumps(status_filter)});
                            endpoint = '/api/v1/fleet/vehicles/?' + params.toString();
                        }}
                    }} else if (pageKey === 'admin-maintenance') {{
                        endpoint = '/api/v1/fleet/maintenance/?' + params.toString();
                    }} else {{
                        endpoint = '/api/v1/fleet/compliance/?' + params.toString();
                        if ({json.dumps(category_filter)} !== 'All categories') {{
                            params.set('category', {json.dumps(category_filter)});
                            endpoint = '/api/v1/fleet/compliance/?' + params.toString();
                        }}
                    }}
                    const needsVehicles = pageKey === 'admin-maintenance' || pageKey === 'admin-compliance';
                    const needsAlerts = pageKey === 'admin-vehicles' || pageKey === 'admin-compliance';
                    const [recordData, vehicleData, alertResult] = await Promise.all([
                        fetchJson(endpoint),
                        needsVehicles ? fetchJson('/api/v1/fleet/vehicles/?page_size=200') : {{ results: [] }},
                        needsAlerts ? fetchJson('/api/v1/fleet/compliance/expiring/?days=30') : [],
                    ]);
                    const alertData = rows(alertResult);
                    const vehicleRows = rows(vehicleData);
                    const vehicleNames = Object.fromEntries(vehicleRows.map((vehicle) => [
                        String(vehicle.id), vehicle.registration_number
                    ]));
                    const recordRows = rows(recordData);
                    const mapped = recordRows.map((row) => {{
                        if (pageKey === 'admin-vehicles' || pageKey === 'driver-vehicle') {{
                            return [
                                String(row.id), row.registration_number || '', row.make || '',
                                row.model || '', String(row.year || ''), row.vehicle_type || '',
                                row.status || '', row.notes || ''
                            ];
                        }}
                        if (pageKey === 'admin-maintenance') {{
                            return [
                                String(row.id), row.vehicle_registration || vehicleNames[String(row.vehicle)] || '',
                                row.record_type || '', row.service_date || '', row.next_service_date || '—',
                                String(row.cost || '0'), row.odometer == null ? '—' : String(row.odometer),
                                row.description || ''
                            ];
                        }}
                        return [
                            String(row.id), row.vehicle_registration || vehicleNames[String(row.vehicle)] || '',
                            row.category || '', row.reference || '—', row.issue_date || '',
                            row.expiry_date || '', row.notes || ''
                        ];
                    }});
                    const options = vehicleRows.map((vehicle) =>
                        String(vehicle.id) + ' - ' + vehicle.registration_number
                    );
                    const alertRows = rows(alertData).map((row) => [
                        row.vehicle_registration || vehicleNames[String(row.vehicle)] || '',
                        row.category || '',
                        row.reference || '—',
                        row.expiry_date || ''
                    ]);
                    return JSON.stringify({{
                        status: 'ok',
                        records: mapped,
                        vehicle_options: options,
                        expiring_records: alertRows,
                        count: Number(recordData.count !== undefined ? recordData.count : mapped.length),
                        has_next: Boolean(recordData.next)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const meResponse = await fetch(apiBase + '/api/v1/accounts/me/', {{
                    credentials: 'include'
                }});
                if (!meResponse.ok) return JSON.stringify({{ status: 'anonymous' }});
                const user = await meResponse.json();
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== expectedRole) return JSON.stringify({{ status: 'forbidden' }});
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: error.message || 'Fleet data could not be loaded.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=FleetState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The fleet response could not be read."
            return
        status = data.get("status")
        if status in ("anonymous", "inactive"):
            self.error = "Your active account session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if status == "forbidden":
            self.error = "Fleet information is not available for your account role."
            return
        if status != "ok":
            self.error = data.get("message", "Fleet data could not be loaded.")
            return
        self.records = data.get("records", [])
        self.vehicle_options = data.get("vehicle_options", [])
        self.expiring_records = data.get("expiring_records", [])
        self.total_records = int(data.get("count", len(self.records)))
        self.has_next = bool(data.get("has_next", False))
        self.error = ""

    @rx.event
    def set_search(self, value: str):
        self.search = value
        self.page_number = 1

    @rx.event
    def set_status_filter(self, value: str):
        self.status_filter = value
        self.page_number = 1

    @rx.event
    def set_category_filter(self, value: str):
        self.category_filter = value
        self.page_number = 1

    @rx.event
    def edit_vehicle(self, vehicle_id: str, registration: str, make: str, model: str, year: str, vehicle_type: str, notes: str):
        self.vehicle_edit_id = vehicle_id
        return rx.call_script(
            "document.getElementById('fleet-registration').value = "
            + json.dumps(registration)
            + "; document.getElementById('fleet-make').value = "
            + json.dumps(make)
            + "; document.getElementById('fleet-model').value = "
            + json.dumps(model)
            + "; document.getElementById('fleet-year').value = "
            + json.dumps(year)
            + "; document.getElementById('fleet-type').value = "
            + json.dumps(vehicle_type)
            + "; document.getElementById('fleet-notes').value = "
            + json.dumps(notes)
            + ";"
        )

    @rx.event
    def clear_vehicle_form(self):
        self.vehicle_edit_id = ""
        return rx.call_script(
            "['fleet-registration','fleet-make','fleet-model','fleet-year','fleet-type','fleet-notes']"
            ".forEach((id) => { const field = document.getElementById(id); if (field) field.value = ''; });"
        )

    @rx.event
    def save_vehicle(self):
        self.loading = True
        self.error = ""
        method = "PATCH" if self.vehicle_edit_id else "POST"
        path = VEHICLES_URL + (self.vehicle_edit_id + "/" if self.vehicle_edit_id else "")
        body = """{
            registration_number: document.getElementById('fleet-registration').value.trim(),
            make: document.getElementById('fleet-make').value.trim(),
            model: document.getElementById('fleet-model').value.trim(),
            year: Number(document.getElementById('fleet-year').value),
            vehicle_type: document.getElementById('fleet-type').value.trim(),
            notes: document.getElementById('fleet-notes').value.trim()
        }"""
        return rx.call_script(
            _mutation_script(path, method, body),
            callback=FleetState.handle_mutation_result,
        )

    @rx.event
    def select_vehicle_status(self, vehicle_id: str, registration: str, current_status: str):
        self.status_vehicle_id = vehicle_id
        self.status_vehicle_name = registration
        self.selected_status = current_status
        return rx.call_script(
            "document.getElementById('fleet-status-reason').value = '';"
        )

    @rx.event
    def set_selected_status(self, value: str):
        self.selected_status = value

    @rx.event
    def save_vehicle_status(self):
        if not self.status_vehicle_id:
            self.error = "Select a vehicle before changing its status."
            return
        self.loading = True
        self.error = ""
        body = (
            "{ status: "
            + json.dumps(self.selected_status)
            + ", reason: document.getElementById('fleet-status-reason').value.trim() }"
        )
        confirmation = (
            "if (!window.confirm('Change ' + "
            + json.dumps(self.status_vehicle_name)
            + " + ' to ' + "
            + json.dumps(self.selected_status)
            + " + '?')) { return JSON.stringify({ status: 'cancelled' }); }"
        )
        return rx.call_script(
            _mutation_script(
                VEHICLES_URL + self.status_vehicle_id + "/set-status/",
                "POST",
                body,
                confirmation,
            ),
            callback=FleetState.handle_mutation_result,
        )

    @rx.event
    def create_maintenance(self):
        self.loading = True
        self.error = ""
        body = """{
            vehicle: Number(document.getElementById('fleet-maintenance-vehicle').value.split(' - ')[0]),
            record_type: document.getElementById('fleet-maintenance-type').value,
            description: document.getElementById('fleet-maintenance-description').value.trim(),
            odometer: document.getElementById('fleet-maintenance-odometer').value
                ? Number(document.getElementById('fleet-maintenance-odometer').value) : null,
            service_date: document.getElementById('fleet-service-date').value,
            next_service_date: document.getElementById('fleet-next-service-date').value || null,
            cost: document.getElementById('fleet-maintenance-cost').value
        }"""
        confirmation = """if (!payload.vehicle || !payload.description || !payload.service_date) {
                return JSON.stringify({ status: 'error', message: 'Choose a vehicle and enter a description and service date.' });
            }"""
        return rx.call_script(
            _mutation_script(MAINTENANCE_URL, "POST", body, confirmation),
            callback=FleetState.handle_mutation_result,
        )

    @rx.event
    def create_compliance(self):
        self.loading = True
        self.error = ""
        body = """{
            vehicle: Number(document.getElementById('fleet-compliance-vehicle').value.split(' - ')[0]),
            category: document.getElementById('fleet-compliance-category').value,
            reference: document.getElementById('fleet-compliance-reference').value.trim(),
            issue_date: document.getElementById('fleet-compliance-issue-date').value,
            expiry_date: document.getElementById('fleet-compliance-expiry-date').value,
            notes: document.getElementById('fleet-compliance-notes').value.trim()
        }"""
        confirmation = """if (!payload.vehicle || !payload.issue_date || !payload.expiry_date) {
                return JSON.stringify({ status: 'error', message: 'Choose a vehicle and enter issue and expiry dates.' });
            }"""
        return rx.call_script(
            _mutation_script(COMPLIANCE_URL, "POST", body, confirmation),
            callback=FleetState.handle_mutation_result,
        )

    @rx.event
    def load_history(self, vehicle_id: str, registration: str):
        self.history_vehicle_name = registration
        self.history_loading = True
        self.history_error = ""
        script = f"""
        (async () => {{
            try {{
                const response = await fetch(
                    {json.dumps(VEHICLES_URL + vehicle_id + "/history/")},
                    {{ credentials: 'include' }}
                );
                const data = await response.json();
                if (!response.ok) {{
                    const detail = data.detail;
                    return JSON.stringify({{
                        status: 'error',
                        message: (typeof detail === 'string' && detail) ||
                            'Could not load vehicle history (HTTP ' + response.status + ').'
                    }});
                }}
                return JSON.stringify({{
                    status: 'ok',
                    statuses: (data.status_history || []).map((row) => [
                        row.status || '', row.reason || '', row.actor_name || '', row.occurred_at || ''
                    ]),
                    assignments: [
                        ...(data.outlet_assignments || []).map((row) => [
                            'Outlet', row.outlet || '', row.effective_from || '', row.effective_to || 'Current', row.reason || ''
                        ]),
                        ...(data.driver_assignments || []).map((row) => [
                            'Driver', row.driver || '', row.effective_from || '', row.effective_to || 'Current', row.reason || ''
                        ])
                    ],
                    maintenance: (data.maintenance_records || []).map((row) => [
                        row.record_type || '', row.service_date || '', row.next_service_date || '—',
                        String(row.cost || '0'), row.description || ''
                    ]),
                    compliance: (data.compliance_records || []).map((row) => [
                        row.category || '', row.reference || '—', row.issue_date || '', row.expiry_date || ''
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API to load vehicle history.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=FleetState.handle_history_result)

    @rx.event
    def handle_history_result(self, result: str):
        self.history_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.history_error = "The vehicle history response could not be read."
            return
        if data.get("status") != "ok":
            self.history_error = data.get("message", "Could not load vehicle history.")
            return
        self.history_status_rows = data.get("statuses", [])
        self.history_assignment_rows = data.get("assignments", [])
        self.history_maintenance_rows = data.get("maintenance", [])
        self.history_compliance_rows = data.get("compliance", [])
        self.history_error = ""

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The fleet operation response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The fleet operation failed.")
            return
        self.error = ""
        self.success = "Fleet changes saved successfully."
        self.vehicle_edit_id = ""
        self.status_vehicle_id = ""
        self.history_vehicle_name = ""
        return FleetState.load_page(self.page_key, self.page_number)
