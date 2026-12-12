import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState, _readable_cell

COUNTIES_URL = f"{API_BASE}/api/v1/organisation/counties/"
OUTLETS_URL = f"{API_BASE}/api/v1/organisation/outlets/"
ASSIGNMENT_ENDPOINTS = {
    "Brand Ambassador to Outlet": "ambassador-assignments",
    "Driver to Outlet": "driver-assignments",
    "Vehicle to Outlet": "vehicle-outlet-assignments",
    "Vehicle to Driver": "vehicle-driver-assignments",
}


def _mutation_script(path: str, method: str, body: str, confirm: str = "") -> str:
    return f"""
    (async () => {{
        try {{
            const payload = {body};
            {confirm}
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
                const values = detail && typeof detail === 'object'
                    ? Object.values(detail).flat()
                    : Object.values(data).flat();
                return JSON.stringify({{
                    status: 'error',
                    message: (typeof detail === 'string' && detail) ||
                        (values.length ? String(values[0]) :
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


class OrganisationState(rx.State):
    page_key: str = "admin-organisation"
    loading: bool = False
    error: str = ""
    success: str = ""
    search: str = ""
    status_filter: str = "All statuses"
    county_filter: str = "All counties"
    counties: list[list[str]] = rx.field(default_factory=list)
    outlets: list[list[str]] = rx.field(default_factory=list)
    assignments: list[list[str]] = rx.field(default_factory=list)
    county_options: list[str] = rx.field(default_factory=list)
    outlet_options: list[str] = rx.field(default_factory=list)
    ambassador_options: list[str] = rx.field(default_factory=list)
    driver_options: list[str] = rx.field(default_factory=list)
    vehicle_options: list[str] = rx.field(default_factory=list)
    county_filter_options: list[str] = rx.field(default_factory=list)

    county_edit_id: str = ""
    county_active: str = "Active"
    outlet_edit_id: str = ""
    outlet_county: str = ""
    outlet_active: str = "Active"
    assignment_type: str = "Brand Ambassador to Outlet"
    assignment_id: str = ""
    assignment_subject: str = ""
    assignment_target: str = ""
    assignment_subject_options: list[str] = rx.field(default_factory=list)
    assignment_target_options: list[str] = rx.field(default_factory=list)

    detail_title: str = ""
    detail_loading: bool = False
    detail_error: str = ""
    detail_rows: list[list[str]] = rx.field(default_factory=list)

    @rx.event
    def load_page(self, page_key: str):
        self.page_key = page_key
        self.loading = True
        self.error = ""
        self.detail_error = ""
        search = self.search.strip()
        status_filter = self.status_filter
        county_filter = self.county_filter
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const pageKey = {json.dumps(page_key)};
            const search = {json.dumps(search)};
            const statusFilter = {json.dumps(status_filter)};
            const countyFilter = {json.dumps(county_filter)};
            const getAll = async (path) => {{
                const rows = [];
                let url = apiBase + path;
                while (url) {{
                    const response = await fetch(url, {{ credentials: 'include' }});
                    let body = {{}};
                    try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
                    if (!response.ok) {{
                        const detail = body.detail;
                        const values = detail && typeof detail === 'object'
                            ? Object.values(detail).flat()
                            : Object.values(body).flat();
                        throw new Error((typeof detail === 'string' && detail) ||
                            (values.length ? String(values[0]) :
                            'Request failed (HTTP ' + response.status + ').'));
                    }}
                    if (Array.isArray(body)) {{
                        rows.push(...body);
                        url = '';
                    }} else {{
                        rows.push(...(Array.isArray(body.results) ? body.results : []));
                        url = body.next || '';
                    }}
                }}
                return rows;
            }};
            try {{
                // Start loading the data while the session is checked.
                const dataPromise = (async () => {{
                    const params = new URLSearchParams({{ page_size: '200' }});
                    if (search) params.set('search', search);
                    if (statusFilter !== 'All statuses') {{
                        params.set('is_active', statusFilter === 'Active' ? 'true' : 'false');
                    }}
                    const countyParams = new URLSearchParams(params);
                    if (countyFilter !== 'All counties') {{
                        countyParams.set('county', countyFilter.split(' - ')[0]);
                    }}
                    const countyRows = await getAll('/api/v1/organisation/counties/?' + params.toString());
                    const outletRows = pageKey === 'admin-organisation'
                        ? await getAll('/api/v1/organisation/outlets/?' + countyParams.toString())
                        : [];
                    const allCounties = await getAll('/api/v1/organisation/counties/?page_size=200');
                    const assignmentGroups = pageKey === 'admin-organisation'
                        ? await Promise.all([
                            getAll('/api/v1/organisation/ambassador-assignments/?page_size=200'),
                            getAll('/api/v1/organisation/driver-assignments/?page_size=200'),
                            getAll('/api/v1/organisation/vehicle-outlet-assignments/?page_size=200'),
                            getAll('/api/v1/organisation/vehicle-driver-assignments/?page_size=200')
                        ])
                        : [[], [], [], []];
                    const optionsResponse = pageKey === 'admin-organisation'
                        ? await fetch(apiBase + '/api/v1/organisation/assignment-options/', {{
                            credentials: 'include'
                        }})
                        : null;
                    let options = {{}};
                    if (optionsResponse) {{
                        options = await optionsResponse.json();
                        if (!optionsResponse.ok) {{
                            throw new Error(options.detail || 'Could not load assignment options.');
                        }}
                    }}
                    const countyData = countyRows.map((row) => [
                        String(row.id), row.name, row.code, row.is_active ? 'Active' : 'Inactive'
                    ]);
                    const outletData = outletRows.map((row) => [
                        String(row.id), row.name, row.code, row.county_name || '',
                        String(row.county), row.is_active ? 'Active' : 'Inactive', row.address || ''
                    ]);
                    const countyOptions = allCounties.map((row) =>
                        String(row.id) + ' - ' + row.name + (row.is_active ? '' : ' (Inactive)')
                    );
                    const optionRows = (rows) => (rows || []).map((row) =>
                        String(row.id) + ' - ' + row.label
                    );
                    const assignmentSpecs = [
                        ['Brand Ambassador to Outlet', 'Brand Ambassador to Outlet', assignmentGroups[0],
                            'ambassador', 'ambassador_name', 'outlet', 'outlet_name'],
                        ['Driver to Outlet', 'Driver to Outlet', assignmentGroups[1],
                            'driver', 'driver_name', 'outlet', 'outlet_name'],
                        ['Vehicle to Outlet', 'Vehicle to Outlet', assignmentGroups[2],
                            'vehicle', 'vehicle_name', 'outlet', 'outlet_name'],
                        ['Vehicle to Driver', 'Vehicle to Driver', assignmentGroups[3],
                            'vehicle', 'vehicle_name', 'driver', 'driver_name']
                    ];
                    const assignmentData = assignmentSpecs.flatMap((spec) =>
                        spec[2].map((row) => [
                            spec[0], String(row.id),
                            String(row[spec[3]]), String(row[spec[5]]),
                            spec[1], row[spec[4]] || '', row[spec[6]] || '',
                            row.effective_from || '', row.effective_to || '', row.reason || ''
                        ])
                    );
                    return JSON.stringify({{
                        status: 'ok',
                        counties: countyData,
                        outlets: outletData,
                        assignments: assignmentData,
                        county_options: countyOptions,
                        outlet_options: optionRows(options.outlets),
                        ambassador_options: optionRows(options.ambassadors),
                        driver_options: optionRows(options.drivers),
                        vehicle_options: optionRows(options.vehicles)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const meResponse = await fetch(apiBase + '/api/v1/accounts/me/', {{
                    credentials: 'include'
                }});
                if (!meResponse.ok) {{
                    return JSON.stringify({{ status: 'anonymous' }});
                }}
                const user = await meResponse.json();
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== 'ADMINISTRATOR') return JSON.stringify({{ status: 'forbidden' }});
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: error.message || 'The organisation data could not be loaded.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=OrganisationState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The organisation response could not be read."
            return
        status = data.get("status")
        if status in ("anonymous", "inactive"):
            self.error = "Your active administrator session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if status == "forbidden":
            self.error = "Organisation management is restricted to Administrators."
            return
        if status != "ok":
            self.error = data.get("message", "The organisation data could not be loaded.")
            return

        self.counties = data.get("counties", [])
        self.outlets = data.get("outlets", [])
        # Columns 10 and 11 are display copies of the dates; 7 and 8 stay ISO for editing.
        self.assignments = [
            [*row, _readable_cell(row[7]), _readable_cell(row[8])]
            for row in data.get("assignments", [])
        ]
        self.county_options = data.get("county_options", [])
        self.outlet_options = data.get("outlet_options", [])
        self.ambassador_options = data.get("ambassador_options", [])
        self.driver_options = data.get("driver_options", [])
        self.vehicle_options = data.get("vehicle_options", [])
        self.county_filter_options = ["All counties"] + self.county_options
        self.error = ""
        self._set_assignment_options()

    @rx.event
    def set_search(self, value: str):
        self.search = value

    @rx.event
    def set_status_filter(self, value: str):
        self.status_filter = value

    @rx.event
    def set_county_filter(self, value: str):
        self.county_filter = value

    @rx.event
    def set_county_active(self, value: str):
        self.county_active = value

    @rx.event
    def set_outlet_county(self, value: str):
        self.outlet_county = value

    @rx.event
    def set_outlet_active(self, value: str):
        self.outlet_active = value

    @rx.event
    def set_assignment_type(self, value: str):
        self.assignment_type = value
        self.assignment_id = ""
        self.assignment_subject = ""
        self.assignment_target = ""
        self._set_assignment_options()

    def _set_assignment_options(self):
        if self.assignment_type == "Brand Ambassador to Outlet":
            self.assignment_subject_options = self.ambassador_options
            self.assignment_target_options = self.outlet_options
        elif self.assignment_type == "Driver to Outlet":
            self.assignment_subject_options = self.driver_options
            self.assignment_target_options = self.outlet_options
        elif self.assignment_type == "Vehicle to Outlet":
            self.assignment_subject_options = self.vehicle_options
            self.assignment_target_options = self.outlet_options
        else:
            self.assignment_subject_options = self.vehicle_options
            self.assignment_target_options = self.driver_options

    @rx.event
    def set_assignment_subject(self, value: str):
        self.assignment_subject = value

    @rx.event
    def set_assignment_target(self, value: str):
        self.assignment_target = value

    @rx.event
    def edit_county(self, county_id: str, name: str, code: str, is_active: str):
        self.county_edit_id = county_id
        self.county_active = is_active
        return rx.call_script(
            "document.getElementById('org-county-name').value = "
            + json.dumps(name)
            + "; document.getElementById('org-county-code').value = "
            + json.dumps(code)
            + ";"
        )

    @rx.event
    def clear_county_form(self):
        self.county_edit_id = ""
        self.county_active = "Active"
        return rx.call_script(
            "document.getElementById('org-county-name').value = ''; "
            "document.getElementById('org-county-code').value = '';"
        )

    @rx.event
    def save_county(self):
        self.loading = True
        self.error = ""
        method = "PATCH" if self.county_edit_id else "POST"
        path = COUNTIES_URL + (self.county_edit_id + "/" if self.county_edit_id else "")
        body = f"""{{
            name: document.getElementById('org-county-name').value.trim(),
            code: document.getElementById('org-county-code').value.trim(),
            is_active: {str(self.county_active == "Active").lower()}
        }}"""
        confirm = """if (!payload.is_active && !window.confirm(
                'Deactivate this county? Its historical records will remain.'
            )) return JSON.stringify({ status: 'cancelled' });"""
        script = _mutation_script(path, method, body, confirm)
        return rx.call_script(script, callback=OrganisationState.handle_mutation_result)

    @rx.event
    def edit_outlet(
        self,
        outlet_id: str,
        name: str,
        code: str,
        address: str,
        county_id: str,
        is_active: str,
    ):
        self.outlet_edit_id = outlet_id
        self.outlet_county = next(
            (
                option
                for option in self.county_options
                if option.split(" - ")[0] == county_id
            ),
            "",
        )
        self.outlet_active = is_active
        return rx.call_script(
            "document.getElementById('org-outlet-name').value = "
            + json.dumps(name)
            + "; document.getElementById('org-outlet-code').value = "
            + json.dumps(code)
            + "; document.getElementById('org-outlet-address').value = "
            + json.dumps(address)
            + ";"
        )

    @rx.event
    def clear_outlet_form(self):
        self.outlet_edit_id = ""
        self.outlet_county = ""
        self.outlet_active = "Active"
        return rx.call_script(
            "document.getElementById('org-outlet-name').value = ''; "
            "document.getElementById('org-outlet-code').value = ''; "
            "document.getElementById('org-outlet-address').value = '';"
        )

    @rx.event
    def save_outlet(self):
        self.loading = True
        self.error = ""
        method = "PATCH" if self.outlet_edit_id else "POST"
        path = OUTLETS_URL + (self.outlet_edit_id + "/" if self.outlet_edit_id else "")
        county_id = self.outlet_county.split(" - ")[0] if self.outlet_county else ""
        body = f"""{{
            "county": {json.dumps(county_id)},
            "name": document.getElementById('org-outlet-name').value.trim(),
            "code": document.getElementById('org-outlet-code').value.trim(),
            "address": document.getElementById('org-outlet-address').value.trim(),
            "is_active": {str(self.outlet_active == "Active").lower()}
        }}"""
        confirm = """if (!payload.is_active && !window.confirm(
                'Deactivate this outlet? Its assignments and historical records will remain.'
            )) return JSON.stringify({ status: 'cancelled' });"""
        script = _mutation_script(path, method, body, confirm)
        return rx.call_script(script, callback=OrganisationState.handle_mutation_result)

    @rx.event
    def edit_assignment(
        self,
        assignment_type: str,
        assignment_id: str,
        subject_id: str,
        target_id: str,
        subject_label: str,
        target_label: str,
        effective_from: str,
        effective_to: str,
        reason: str,
    ):
        self.assignment_type = assignment_type
        self.assignment_id = assignment_id
        self.assignment_subject = f"{subject_id} - {subject_label}"
        self.assignment_target = f"{target_id} - {target_label}"
        self._set_assignment_options()
        return rx.call_script(
            "document.getElementById('org-assignment-start').value = "
            + json.dumps(effective_from)
            + "; document.getElementById('org-assignment-end').value = "
            + json.dumps(effective_to)
            + "; document.getElementById('org-assignment-reason').value = "
            + json.dumps(reason)
            + ";"
        )

    @rx.event
    def clear_assignment_form(self):
        self.assignment_id = ""
        self.assignment_subject = ""
        self.assignment_target = ""
        return rx.call_script(
            "document.getElementById('org-assignment-start').value = ''; "
            "document.getElementById('org-assignment-end').value = ''; "
            "document.getElementById('org-assignment-reason').value = '';"
        )

    @rx.event
    def save_assignment(self):
        self.loading = True
        self.error = ""
        endpoint = ASSIGNMENT_ENDPOINTS.get(self.assignment_type)
        if not endpoint:
            self.loading = False
            self.error = "Select a valid assignment type."
            return
        path = f"{API_BASE}/api/v1/organisation/{endpoint}/"
        method = "POST"
        payload_fields = ""
        if not self.assignment_id:
            subject_id = self.assignment_subject.split(" - ")[0]
            target_id = self.assignment_target.split(" - ")[0]
            field_map = {
                "Brand Ambassador to Outlet": ("ambassador", "outlet"),
                "Driver to Outlet": ("driver", "outlet"),
                "Vehicle to Outlet": ("vehicle", "outlet"),
                "Vehicle to Driver": ("vehicle", "driver"),
            }
            subject_field, target_field = field_map[self.assignment_type]
            payload_fields = f"""
                {json.dumps(subject_field)}: {json.dumps(subject_id)},
                {json.dumps(target_field)}: {json.dumps(target_id)},
            """
        else:
            method = "PATCH"
            path += self.assignment_id + "/"

        body = f"""{{
            {payload_fields}
            effective_from: document.getElementById('org-assignment-start').value,
            effective_to: document.getElementById('org-assignment-end').value || null,
            reason: document.getElementById('org-assignment-reason').value.trim()
        }}"""
        confirm = """if (!window.confirm(
            'Save this effective-dated assignment change? Assignment history will be audited.'
        )) return JSON.stringify({ status: 'cancelled' });"""
        script = _mutation_script(path, method, body, confirm)
        return rx.call_script(script, callback=OrganisationState.handle_mutation_result)

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The save response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The change could not be saved.")
            return
        self.error = ""
        self.success = "Changes saved successfully."
        if self.page_key == "admin-counties":
            self.county_edit_id = ""
        elif self.page_key == "admin-organisation":
            self.outlet_edit_id = ""
            self.assignment_id = ""
        return OrganisationState.load_page(self.page_key)

    @rx.event
    def load_detail(self, record_type: str, record_id: str):
        self.detail_loading = True
        self.detail_error = ""
        endpoint = "counties" if record_type == "county" else "outlets"
        path = f"{API_BASE}/api/v1/organisation/{endpoint}/{record_id}/"
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(path)}, {{ credentials: 'include' }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: data.detail || 'Could not load record details.'
                    }});
                }}
                const fields = {json.dumps(record_type)} === 'county'
                    ? [['County', data.name], ['Code', data.code],
                        ['Status', data.is_active ? 'Active' : 'Inactive']]
                    : [['Outlet', data.name], ['Code', data.code],
                        ['County', data.county_name], ['Address', data.address || '—'],
                        ['Status', data.is_active ? 'Active' : 'Inactive']];
                return JSON.stringify({{
                    status: 'ok',
                    title: fields[0][1] || 'Record details',
                    rows: fields
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the organisation API.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=OrganisationState.handle_detail_result)

    @rx.event
    def handle_detail_result(self, result: str):
        self.detail_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.detail_error = "The detail response could not be read."
            return
        if data.get("status") != "ok":
            self.detail_error = data.get("message", "Could not load record details.")
            return
        self.detail_title = data.get("title", "Record details")
        self.detail_rows = data.get("rows", [])
        self.detail_error = ""
