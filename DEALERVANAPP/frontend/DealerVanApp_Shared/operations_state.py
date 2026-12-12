import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState

TRIPS_URL = f"{API_BASE}/api/v1/trips/"
STOPS_URL = f"{TRIPS_URL}stops/"
INCIDENTS_URL = f"{API_BASE}/api/v1/fleet/incidents/"


def _mutation_script(path: str, body: str, confirmation: str = "") -> str:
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
                method: 'POST',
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


class OperationsState(rx.State):
    page_key: str = "admin-trips"
    loading: bool = False
    error: str = ""
    success: str = ""
    search: str = ""
    page_number: int = 1
    total_records: int = 0
    has_next: bool = False
    records: list[list[str]] = rx.field(default_factory=list)
    driver_options: list[str] = rx.field(default_factory=list)
    vehicle_options: list[str] = rx.field(default_factory=list)
    outlet_options: list[str] = rx.field(default_factory=list)
    selected_trip_id: str = ""
    selected_trip_reference: str = ""
    stop_records: list[list[str]] = rx.field(default_factory=list)
    trip_history_rows: list[list[str]] = rx.field(default_factory=list)
    incident_history_rows: list[list[str]] = rx.field(default_factory=list)
    incident_attachment_rows: list[list[str]] = rx.field(default_factory=list)
    selected_incident_id: str = ""
    selected_incident_vehicle: str = ""

    @rx.event
    def load_page(self, page_key: str, page_number: int = 1):
        self.page_key = page_key
        self.page_number = max(1, page_number)
        self.loading = True
        self.error = ""
        search = self.search.strip()
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const pageKey = {json.dumps(page_key)};
            const expectedRole = pageKey.startsWith('admin-') ? 'ADMINISTRATOR' : 'DRIVER';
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
                    const endpoint = pageKey.indexOf('incident') >= 0
                        ? '/api/v1/fleet/incidents/'
                        : '/api/v1/trips/';
                    const params = new URLSearchParams({{
                        page_size: '50',
                        page: String({json.dumps(self.page_number)})
                    }});
                    if ({json.dumps(search)}) params.set('search', {json.dumps(search)});
                    const data = await fetchJson(endpoint + '?' + params.toString());
                    const recordRows = rows(data).map((row) => {{
                        if (pageKey.indexOf('incident') >= 0) {{
                            return [
                                String(row.id), row.vehicle_registration || '', row.incident_type || '',
                                row.reporter_name || '', row.status || '', row.location || '',
                                row.occurred_at || '', row.description || '', String(Boolean(row.is_serious))
                            ];
                        }}
                        return [
                            String(row.id), row.reference || '', row.driver_name || '',
                            row.vehicle_registration || '', row.outlet_name || '',
                            (row.origin || '') + ' → ' + (row.destination || ''),
                            row.scheduled_date || '', row.status || '',
                            row.start_odometer == null ? '—' : String(row.start_odometer),
                            row.end_odometer == null ? '—' : String(row.end_odometer)
                        ];
                    }});

                    let drivers = [];
                    let vehicles = [];
                    let outlets = [];
                    if (pageKey === 'admin-trips') {{
                        const options = await fetchJson('/api/v1/organisation/assignment-options/');
                        drivers = (options.drivers || []).map((item) =>
                            String(item.id) + ' - ' + item.label
                        );
                        vehicles = (options.vehicles || []).map((item) =>
                            String(item.id) + ' - ' + item.label
                        );
                        outlets = (options.outlets || []).map((item) =>
                            String(item.id) + ' - ' + item.label
                        );
                    }} else if (pageKey === 'driver-incidents') {{
                        const vehicleData = await fetchJson('/api/v1/fleet/vehicles/?page_size=100');
                        vehicles = rows(vehicleData).map((item) =>
                            String(item.id) + ' - ' + item.registration_number
                        );
                    }}
                    return JSON.stringify({{
                        status: 'ok',
                        records: recordRows,
                        drivers: drivers,
                        vehicles: vehicles,
                        outlets: outlets,
                        count: Number(data.count !== undefined ? data.count : recordRows.length),
                        has_next: Boolean(data.next),
                        stops: []
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const user = await fetchJson('/api/v1/accounts/me/');
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== expectedRole) return JSON.stringify({{ status: 'forbidden' }});
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: error.message || 'Operational records could not be loaded.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=OperationsState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The operational response could not be read."
            return
        status = data.get("status")
        if status in ("inactive", "anonymous"):
            self.error = "Your active account session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if status == "forbidden":
            self.error = "These operational records are not available for your role."
            return
        if status != "ok":
            self.error = data.get("message", "Operational records could not be loaded.")
            return
        self.records = data.get("records", [])
        self.driver_options = data.get("drivers", [])
        self.vehicle_options = data.get("vehicles", [])
        self.outlet_options = data.get("outlets", [])
        self.total_records = int(data.get("count", len(self.records)))
        self.has_next = bool(data.get("has_next", False))
        self.error = ""

    @rx.event
    def set_search(self, value: str):
        self.search = value
        self.page_number = 1

    @rx.event
    def create_trip(self):
        self.loading = True
        self.error = ""
        body = """{
            reference: document.getElementById('ops-trip-reference').value.trim(),
            driver: Number(document.getElementById('ops-trip-driver').value.split(' - ')[0]),
            vehicle: Number(document.getElementById('ops-trip-vehicle').value.split(' - ')[0]),
            outlet: Number(document.getElementById('ops-trip-outlet').value.split(' - ')[0]),
            origin: document.getElementById('ops-trip-origin').value.trim(),
            destination: document.getElementById('ops-trip-destination').value.trim(),
            purpose: document.getElementById('ops-trip-purpose').value.trim(),
            scheduled_date: document.getElementById('ops-trip-date').value
        }"""
        confirmation = """if (!payload.driver || !payload.vehicle || !payload.outlet ||
            !payload.reference || !payload.origin || !payload.destination ||
            !payload.purpose || !payload.scheduled_date) {
            return JSON.stringify({ status: 'error', message: 'Complete every trip assignment field.' });
        }
        if (!window.confirm('Create and assign this trip?')) {
            return JSON.stringify({ status: 'cancelled' });
        }"""
        return rx.call_script(
            _mutation_script(TRIPS_URL, body, confirmation),
            callback=OperationsState.handle_mutation_result,
        )

    @rx.event
    def trip_action(self, trip_id: str, action: str):
        if action in ("start", "complete", "abort", "intervene"):
            body = """(() => {
                const reading = window.prompt('Enter the current odometer reading.');
                if (reading === null) return null;
                const value = Number(reading);
                if (!Number.isInteger(value) || value < 0) return null;
                if (actionName === 'abort' || actionName === 'intervene') {
                    const reason = window.prompt('Provide the reason for this trip intervention.');
                    if (!reason || !reason.trim()) return null;
                    return { end_odometer: value, reason: reason.trim() };
                }
                return actionName === 'start'
                    ? { start_odometer: value }
                    : { end_odometer: value };
            })()"""
            body = body.replace("actionName", json.dumps(action))
            if action == "start":
                body = """(() => {
                    const reading = window.prompt('Enter the starting odometer reading.');
                    if (reading === null) return null;
                    const value = Number(reading);
                    return Number.isInteger(value) && value >= 0
                        ? { start_odometer: value } : null;
                })()"""
            path = f"{TRIPS_URL}{trip_id}/{action}/"
            confirmation = (
                "if (!payload) return JSON.stringify({ status: 'cancelled' });"
            )
        else:
            path = f"{TRIPS_URL}{trip_id}/cancel/"
            body = """(() => {
                const reason = window.prompt('Provide a cancellation reason.');
                return reason && reason.trim() ? { reason: reason.trim() } : null;
            })()"""
            confirmation = (
                "if (!payload) return JSON.stringify({ status: 'cancelled' });"
                " if (!window.confirm('Cancel this trip?')) "
                "{ return JSON.stringify({ status: 'cancelled' }); }"
            )
        self.loading = True
        self.error = ""
        return rx.call_script(
            _mutation_script(path, body, confirmation),
            callback=OperationsState.handle_mutation_result,
        )

    @rx.event
    def load_stops(self, trip_id: str, reference: str):
        if self.selected_trip_id != trip_id:
            self.trip_history_rows = []
        self.selected_trip_id = trip_id
        self.selected_trip_reference = reference
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const response = await fetch(
                    {json.dumps(STOPS_URL + "?trip=" + trip_id)},
                    {{ credentials: 'include' }}
                );
                const data = await response.json();
                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: (data.detail && String(data.detail)) ||
                            'Could not load trip stops (HTTP ' + response.status + ').'
                    }});
                }}
                const rows = Array.isArray(data) ? data :
                    (Array.isArray(data.results) ? data.results : []);
                return JSON.stringify({{
                    status: 'ok',
                    stops: rows.map((row) => [
                        String(row.id), String(row.sequence), row.location || '',
                        row.notes || '', row.actual_arrival || '', row.actual_departure || ''
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error', message: 'Could not reach the Django API for trip stops.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=OperationsState.handle_stops_result)

    @rx.event
    def load_trip_history(self, trip_id: str, reference: str):
        if self.selected_trip_id != trip_id:
            self.stop_records = []
        self.selected_trip_id = trip_id
        self.selected_trip_reference = reference
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const response = await fetch(
                    {json.dumps(TRIPS_URL + trip_id + "/history/")},
                    {{ credentials: 'include' }}
                );
                const data = await response.json();
                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: (data.detail && String(data.detail)) ||
                            'Could not load trip history (HTTP ' + response.status + ').'
                    }});
                }}
                return JSON.stringify({{
                    status: 'ok',
                    history: (Array.isArray(data) ? data : []).map((row) => [
                        row.action || '', row.from_status || '—', row.to_status || '',
                        row.reason || '', row.actor_name || '', row.occurred_at || ''
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error', message: 'Could not reach the Django API for trip history.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=OperationsState.handle_trip_history_result)

    @rx.event
    def handle_trip_history_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The trip history response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Trip history could not be loaded.")
            return
        self.trip_history_rows = data.get("history", [])
        self.error = ""
        return OperationsState.load_stops(
            self.selected_trip_id,
            self.selected_trip_reference,
        )

    @rx.event
    def load_incident_history(self, incident_id: str, vehicle: str):
        self.selected_incident_id = incident_id
        self.selected_incident_vehicle = vehicle
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const response = await fetch(
                    {json.dumps(INCIDENTS_URL + incident_id + "/history/")},
                    {{ credentials: 'include' }}
                );
                const data = await response.json();
                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: (data.detail && String(data.detail)) ||
                            'Could not load incident history (HTTP ' + response.status + ').'
                    }});
                }}
                return JSON.stringify({{
                    status: 'ok',
                    history: (Array.isArray(data) ? data : []).map((row) => [
                        row.status || '', row.action || '', row.actor_name || '',
                        row.created_at || ''
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error', message: 'Could not reach the Django API for incident history.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=OperationsState.handle_incident_history_result)

    @rx.event
    def load_incident_attachments(self, incident_id: str, vehicle: str):
        self.selected_incident_id = incident_id
        self.selected_incident_vehicle = vehicle
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const response = await fetch(
                    {json.dumps(INCIDENTS_URL + incident_id + "/attachments/")},
                    {{ credentials: 'include' }}
                );
                const data = await response.json();
                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: (data.detail && String(data.detail)) ||
                            'Could not load incident attachments (HTTP ' + response.status + ').'
                    }});
                }}
                return JSON.stringify({{
                    status: 'ok',
                    attachments: (Array.isArray(data) ? data : []).map((row) => [
                        String(row.id), row.title || '', row.filename || '',
                        row.category || '', String(row.size || 0), row.mime_type || '',
                        row.created_at || ''
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API for incident attachments.'
                }});
            }}
        }})()
        """
        return rx.call_script(
            script,
            callback=OperationsState.handle_incident_attachments_result,
        )

    @rx.event
    def handle_incident_attachments_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The incident attachments response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Incident attachments could not be loaded.")
            return
        self.incident_attachment_rows = data.get("attachments", [])
        self.error = ""

    @rx.event
    def download_incident_attachment(self, document_id: str, filename: str):
        self.loading = True
        self.error = ""
        path = f"{INCIDENTS_URL}{self.selected_incident_id}/attachments/{document_id}/download/"
        script = f"""
        (async () => {{
            try {{
                const response = await fetch(
                    {json.dumps(path)},
                    {{ credentials: 'include' }}
                );
                if (!response.ok) {{
                    let data = {{}};
                    try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                    return JSON.stringify({{
                        status: 'error',
                        message: (data.detail && String(data.detail)) ||
                            'Attachment download failed (HTTP ' + response.status + ').'
                    }});
                }}
                const blob = await response.blob();
                const url = URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = {json.dumps(filename)};
                document.body.appendChild(link);
                link.click();
                link.remove();
                URL.revokeObjectURL(url);
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not download the incident attachment.'
                }});
            }}
        }})()
        """
        return rx.call_script(
            script,
            callback=OperationsState.handle_attachment_download_result,
        )

    @rx.event
    def handle_attachment_download_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The attachment download response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Attachment download failed.")
            return
        self.error = ""
        self.success = "Incident attachment downloaded."

    @rx.event
    def handle_incident_history_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The incident history response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Incident history could not be loaded.")
            return
        self.incident_history_rows = data.get("history", [])
        self.error = ""

    @rx.event
    def handle_stops_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The trip-stop response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Trip stops could not be loaded.")
            return
        self.stop_records = data.get("stops", [])
        self.error = ""

    @rx.event
    def create_stop(self):
        self.loading = True
        self.error = ""
        path = STOPS_URL
        body = (
            "{ trip: "
            + json.dumps(int(self.selected_trip_id) if self.selected_trip_id.isdigit() else 0)
            + ", sequence: Number(document.getElementById('ops-stop-sequence').value), "
            + "location: document.getElementById('ops-stop-location').value.trim(), "
            + "notes: document.getElementById('ops-stop-notes').value.trim() }"
        )
        confirmation = """if (!payload.trip || !payload.sequence || !payload.location) {
            return JSON.stringify({ status: 'error', message: 'Enter a sequence and stop location.' });
        }"""
        return rx.call_script(
            _mutation_script(path, body, confirmation),
            callback=OperationsState.handle_mutation_result,
        )

    @rx.event
    def stop_action(self, stop_id: str, action: str):
        self.loading = True
        self.error = ""
        return rx.call_script(
            _mutation_script(
                f"{STOPS_URL}{stop_id}/{action}/",
                "{}",
                "if (!window.confirm('Record this stop event?')) "
                "{ return JSON.stringify({ status: 'cancelled' }); }",
            ),
            callback=OperationsState.handle_mutation_result,
        )

    @rx.event
    def report_incident(self):
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const vehicleValue = document.getElementById('ops-incident-vehicle').value;
                const localTime = document.getElementById('ops-incident-time').value;
                const payload = {{
                    vehicle: Number(vehicleValue.split(' - ')[0]),
                    incident_type: document.getElementById('ops-incident-type').value,
                    description: document.getElementById('ops-incident-description').value.trim(),
                    occurred_at: localTime ? new Date(localTime).toISOString() : '',
                    location: document.getElementById('ops-incident-location').value.trim(),
                    is_serious: document.getElementById('ops-incident-serious').checked
                }};
                if (!payload.vehicle || !payload.description || !payload.location || !localTime) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Complete the vehicle, time, location, and description.'
                    }});
                }}
                if (!window.confirm('Submit this incident report?')) {{
                    return JSON.stringify({{ status: 'cancelled' }});
                }}
                const csrfResponse = await fetch(
                    {json.dumps(CSRF_URL)},
                    {{ credentials: 'include' }}
                );
                if (!csrfResponse.ok) {{
                    return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token.' }});
                }}
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(INCIDENTS_URL)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrf.csrfToken
                    }},
                    body: JSON.stringify(payload)
                }});
                const incident = await response.json();
                if (!response.ok) {{
                    const messages = Object.values(incident).flat(Infinity);
                    return JSON.stringify({{
                        status: 'error',
                        message: messages.length ? String(messages[0]) :
                            'Incident report failed (HTTP ' + response.status + ').'
                    }});
                }}
                const file = document.getElementById('ops-incident-file').files[0];
                if (file) {{
                    const form = new FormData();
                    form.append('file', file);
                    form.append('title', file.name);
                    const upload = await fetch(
                        {json.dumps(INCIDENTS_URL)} + incident.id + '/attachments/upload/',
                        {{
                            method: 'POST',
                            credentials: 'include',
                            headers: {{ 'X-CSRFToken': csrf.csrfToken }},
                            body: form
                        }}
                    );
                    if (!upload.ok) {{
                        let errorData = {{}};
                        try {{ errorData = await upload.json(); }} catch (error) {{ errorData = {{}}; }}
                        const message = errorData.file || errorData.detail ||
                            'Attachment upload failed (HTTP ' + upload.status + ').';
                        return JSON.stringify({{
                            status: 'error',
                            message: 'The incident was reported, but its attachment failed: ' +
                                String(Array.isArray(message) ? message[0] : message)
                        }});
                    }}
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
        return rx.call_script(
            script,
            callback=OperationsState.handle_mutation_result,
        )

    @rx.event
    def update_incident_status(self, incident_id: str):
        self.loading = True
        self.error = ""
        body = """(() => {
            const status = window.prompt(
                'Enter next status: UNDER_REVIEW, ACTION_REQUIRED, RESOLVED, or CLOSED.'
            );
            if (!status || !status.trim()) return null;
            const action = window.prompt('Describe the action taken.');
            if (!action || !action.trim()) return null;
            return { status: status.trim().toUpperCase(), action: action.trim() };
        })()"""
        confirmation = (
            "if (!payload) return JSON.stringify({ status: 'cancelled' });"
            " if (!window.confirm('Save this incident status update?')) "
            "{ return JSON.stringify({ status: 'cancelled' }); }"
        )
        return rx.call_script(
            _mutation_script(
                f"{INCIDENTS_URL}{incident_id}/set-status/",
                body,
                confirmation,
            ),
            callback=OperationsState.handle_mutation_result,
        )

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The operational response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The operation failed.")
            return
        self.success = "The operation completed successfully."
        self.error = ""
        if self.selected_trip_id and "trips" in self.page_key:
            return [
                OperationsState.load_page(self.page_key, self.page_number),
                OperationsState.load_stops(
                    self.selected_trip_id,
                    self.selected_trip_reference,
                ),
            ]
        return OperationsState.load_page(self.page_key, self.page_number)
