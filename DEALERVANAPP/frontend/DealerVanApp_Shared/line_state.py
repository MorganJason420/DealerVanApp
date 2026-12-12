import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState, _api_write_script

LINES_URL = f"{API_BASE}/api/v1/lines/"
BATCHES_URL = f"{LINES_URL}batches/"
USERS_URL = f"{API_BASE}/api/v1/accounts/users/"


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


class LineState(rx.State):
    page_key: str = "admin-lines"
    loading: bool = False
    error: str = ""
    success: str = ""
    search: str = ""
    status_filter: str = "All statuses"
    inventory_batch_filter: str = "All boxes"
    page_number: int = 1
    total_records: int = 0
    has_next: bool = False
    lines: list[list[str]] = rx.field(default_factory=list)
    batches: list[list[str]] = rx.field(default_factory=list)
    batch_options: list[str] = rx.field(default_factory=list)
    batch_filter_options: list[str] = rx.field(default_factory=lambda: ["All boxes"])
    ambassador_options: list[str] = rx.field(default_factory=list)
    selected_batch: str = ""
    selected_line_id: str = ""
    selected_line_serial: str = ""
    selected_line_action: str = "allocate"
    selected_ambassador: str = ""
    selected_line_ids: list[str] = rx.field(default_factory=list)
    bulk_ambassador: str = ""
    history_serial: str = ""
    history_rows: list[list[str]] = rx.field(default_factory=list)
    history_loading: bool = False
    history_error: str = ""
    registration_serial: str = ""
    scanner_active: bool = False
    scanner_message: str = ""

    @rx.event
    def load_page(self, page_key: str, page_number: int = 1):
        self.page_key = page_key
        self.page_number = max(1, page_number)
        self.loading = True
        self.error = ""
        search = self.search.strip()
        status_filter = self.status_filter
        batch_filter = self.inventory_batch_filter
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const pageKey = {json.dumps(page_key)};
            const pageNumber = {json.dumps(self.page_number)};
            const search = {json.dumps(search)};
            const statusFilter = {json.dumps(status_filter)};
            const batchFilter = {json.dumps(batch_filter)};
            const expectedRole = pageKey.startsWith('admin-')
                ? 'ADMINISTRATOR'
                : 'BRAND_AMBASSADOR';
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
            try {{
                // Start loading the data while the session is checked.
                const dataPromise = (async () => {{
                    let lineData = {{ results: [], count: 0, next: null }};
                    let batchData = {{ results: [] }};
                    let userData = {{ results: [] }};
                    if (pageKey !== 'admin-batches') {{
                        const params = new URLSearchParams({{
                            page_size: '50',
                            page: String(pageNumber)
                        }});
                        if (search) params.set('search', search);
                        const statusCodes = {{
                            'In stock': 'IN_STOCK', 'Allocated': 'ALLOCATED', 'Not sold yet': 'ALLOCATED',
                            'Sold': 'REGISTERED', 'Deactivated': 'DEACTIVATED'
                        }};
                        if (statusCodes[statusFilter] &&
                            (pageKey === 'admin-lines' || pageKey === 'ambassador-lines')) {{
                            params.set('status', statusCodes[statusFilter]);
                        }}
                        if (batchFilter !== 'All boxes' &&
                            (pageKey === 'admin-lines' || pageKey === 'ambassador-lines')) {{
                            params.set('batch', batchFilter.split(' - ')[0]);
                        }}
                        if (pageKey === 'ambassador-registration') params.set('status', 'ALLOCATED');
                        lineData = await fetchJson('/api/v1/lines/?' + params.toString());
                    }}
                    if (pageKey !== 'admin-batches') {{
                        const batchParams = new URLSearchParams({{ page_size: '200' }});
                        batchData = await fetchJson('/api/v1/lines/batches/?' + batchParams.toString());
                    }}
                    if (pageKey === 'admin-lines') {{
                        userData = await fetchJson(
                            '/api/v1/accounts/users/?role=BRAND_AMBASSADOR&status=ACTIVE&page_size=100'
                        );
                    }}

                    const batchRows = Array.isArray(batchData)
                        ? batchData
                        : (Array.isArray(batchData.results) ? batchData.results : []);
                    const userRows = Array.isArray(userData)
                        ? userData
                        : (Array.isArray(userData.results) ? userData.results : []);
                    const batchNames = Object.fromEntries(batchRows.map((row) => [
                        String(row.id), row.name
                    ]));
                    const ambassadorNames = Object.fromEntries(userRows.map((row) => [
                        String(row.id), row.full_name + ' (' + row.phone + ')'
                    ]));
                    const lineRows = (Array.isArray(lineData)
                        ? lineData
                        : (Array.isArray(lineData.results) ? lineData.results : [])).map((row) => [
                        String(row.id),
                        row.serial_number || '',
                        row.status || '',
                        batchNames[String(row.batch)] || String(row.batch || '—'),
                        ambassadorNames[String(row.allocated_to)] || String(row.allocated_to || '—'),
                        row.activated_at ? new Date(row.activated_at).toLocaleString('en-KE', {{
                            day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
                        }}) : '—',
                        row.updated_at ? new Date(row.updated_at).toLocaleString('en-KE', {{
                            day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
                        }}) : '',
                        ({{
                            IN_STOCK: 'In stock',
                            ALLOCATED: pageKey.startsWith('ambassador-') ? 'Not sold yet' : 'Allocated',
                            REGISTERED: 'Sold',
                            DEACTIVATED: 'Deactivated'
                        }})[row.status] || row.status || ''
                    ]);
                    const batches = batchRows.map((row) => [
                        String(row.id), row.name || '', row.reference || '',
                        row.notes || '', row.created_at || ''
                    ]);
                    const batchOptions = batchRows.map((row) => String(row.id) + ' - ' + row.name);
                    const ambassadorOptions = userRows.map((row) =>
                        String(row.id) + ' - ' + row.full_name + ' (' + row.phone + ')'
                    );
                    return JSON.stringify({{
                        status: 'ok',
                        lines: lineRows,
                        batches: batches,
                        batch_options: batchOptions,
                        ambassador_options: ambassadorOptions,
                        count: Number(lineData.count !== undefined ? lineData.count : lineRows.length),
                        has_next: Boolean(lineData.next)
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
                    message: error.message || 'The SIM data could not be loaded.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=LineState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The SIM response could not be read."
            return
        status = data.get("status")
        if status in ("anonymous", "inactive"):
            self.error = "Your active account session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if status == "forbidden":
            self.error = "SIM management is not available for your account role."
            return
        if status != "ok":
            self.error = data.get("message", "The SIM data could not be loaded.")
            return
        self.lines = data.get("lines", [])
        self.batches = data.get("batches", [])
        self.batch_options = data.get("batch_options", [])
        self.batch_filter_options = ["All boxes"] + self.batch_options
        self.ambassador_options = data.get("ambassador_options", [])
        if self.inventory_batch_filter not in self.batch_filter_options:
            self.inventory_batch_filter = "All boxes"
        self.total_records = int(data.get("count", len(self.lines)))
        self.has_next = bool(data.get("has_next", False))
        if self.batch_options and self.selected_batch not in self.batch_options:
            self.selected_batch = self.batch_options[0]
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
    def set_inventory_batch_filter(self, value: str):
        self.inventory_batch_filter = value
        self.page_number = 1

    @rx.event
    def set_selected_batch(self, value: str):
        self.selected_batch = value

    @rx.event
    def set_selected_ambassador(self, value: str):
        self.selected_ambassador = value

    @rx.event
    def set_bulk_ambassador(self, value: str):
        self.bulk_ambassador = value

    @rx.event
    def toggle_line_selection(self, line_id: str):
        if line_id in self.selected_line_ids:
            self.selected_line_ids.remove(line_id)
        else:
            self.selected_line_ids.append(line_id)

    @rx.event
    def clear_line_selection(self):
        self.selected_line_ids = []

    @rx.event
    def set_registration_serial(self, value: str):
        self.registration_serial = value

    @rx.event
    def select_line_action(self, line_id: str, serial: str, action: str):
        self.selected_line_id = line_id
        self.selected_line_serial = serial
        self.selected_line_action = action
        self.selected_ambassador = ""
        return rx.call_script(
            "document.getElementById('line-action-reason').value = '';"
        )

    @rx.event
    def clear_line_action(self):
        self.selected_line_id = ""
        self.selected_line_serial = ""
        self.selected_ambassador = ""
        return rx.call_script("document.getElementById('line-action-reason').value = '';")

    @rx.event
    def create_lines(self):
        self.loading = True
        self.error = ""
        path = LINES_URL + "bulk-create/"
        body = """{
            batch: Number(document.getElementById('line-batch-select').value.split(' - ')[0]),
            serial_numbers: document.getElementById('line-serial-list').value
                .split(/[\\n,;]+/).map((value) => value.trim()).filter(Boolean)
        }"""
        confirmation = """if (!payload.batch || !payload.serial_numbers.length) {
                return JSON.stringify({ status: 'error', message: 'Choose a batch and enter at least one serial number.' });
            }
            if (!window.confirm('Add ' + payload.serial_numbers.length + ' SIM line(s) to inventory?')) {
                return JSON.stringify({ status: 'cancelled' });
            }"""
        return rx.call_script(
            _mutation_script(path, "POST", body, confirmation),
            callback=LineState.handle_mutation_result,
        )

    @rx.event
    def save_line_action(self):
        if not self.selected_line_id:
            self.error = "Select a line from the inventory first."
            return
        self.loading = True
        self.error = ""
        ambassador_id = self.selected_ambassador.split(" - ")[0]
        action = self.selected_line_action
        path = LINES_URL + self.selected_line_id + "/" + action + "/"
        body = (
            "{ ambassador: "
            + json.dumps(ambassador_id)
            + ", reason: document.getElementById('line-action-reason').value.trim() }"
        )
        confirmation = (
            """if (!payload.ambassador) {
                return JSON.stringify({ status: 'error', message: 'Choose an active Brand Ambassador.' });
            }"""
            if action == "allocate"
            else """if (!window.confirm('Transfer this SIM and preserve its allocation history?')) {
                return JSON.stringify({ status: 'cancelled' });
            }"""
        )
        return rx.call_script(
            _mutation_script(path, "POST", body, confirmation),
            callback=LineState.handle_mutation_result,
        )

    @rx.event
    def bulk_allocate_lines(self):
        if not self.selected_line_ids:
            self.error = "Select at least one in-stock SIM line."
            return
        ambassador_id = self.bulk_ambassador.split(" - ")[0]
        if not ambassador_id:
            self.error = "Choose an active Brand Ambassador."
            return
        try:
            line_ids = [int(line_id) for line_id in self.selected_line_ids]
            ambassador_pk = int(ambassador_id)
        except ValueError:
            self.error = "The selected SIMs or Brand Ambassador are invalid. Refresh and try again."
            return
        self.loading = True
        self.error = ""
        body = (
            "{ line_ids: "
            + json.dumps(line_ids)
            + ", ambassador: "
            + json.dumps(ambassador_pk)
            + ", reason: document.getElementById('line-bulk-reason').value.trim() }"
        )
        confirmation = (
            "if (!window.confirm('Allocate "
            + str(len(self.selected_line_ids))
            + " selected SIM line(s) to this Brand Ambassador?')) {"
            " return JSON.stringify({ status: 'cancelled' }); }"
        )
        return rx.call_script(
            _mutation_script(LINES_URL + "bulk-allocate/", "POST", body, confirmation),
            callback=LineState.handle_mutation_result,
        )

    @rx.event
    def deactivate_line(self, line_id: str, serial: str):
        self.loading = True
        self.error = ""
        path = LINES_URL + line_id + "/deactivate/"
        prompt = json.dumps(f"Reason for deactivation of {serial}?")
        body = "{ reason: window.prompt(" + prompt + ") || '' }"
        confirmation = """if (!payload.reason.trim()) {
                return JSON.stringify({ status: 'cancelled' });
            }
            if (!window.confirm('Deactivate this SIM? It cannot be registered or reactivated through this workflow.')) {
                return JSON.stringify({ status: 'cancelled' });
            }"""
        return rx.call_script(
            _mutation_script(path, "POST", body, confirmation),
            callback=LineState.handle_mutation_result,
        )

    @rx.event
    def submit_registration(self):
        self.loading = True
        self.error = ""
        self.success = ""
        body = """(() => ({
            serial_number: document.getElementById('line-registration-serial').value.replace(/\\s+/g, ''),
            customer_name: document.getElementById('line-customer-name').value.trim(),
            customer_phone: document.getElementById('line-customer-phone').value.trim(),
            activation_confirmed: document.getElementById('line-activation-confirmed').checked
        }))()"""
        before = """const check = {
                serial: document.getElementById('line-registration-serial').value.trim(),
                name: document.getElementById('line-customer-name').value.trim(),
                phone: document.getElementById('line-customer-phone').value.trim(),
                activated: document.getElementById('line-activation-confirmed').checked
            };
            if (!check.serial) return JSON.stringify({ status: 'error', message: 'Scan or type the SIM serial number.' });
            if (check.name.length < 2) return JSON.stringify({ status: 'error', message: "Enter the customer's name." });
            if (!check.phone) return JSON.stringify({ status: 'error', message: "Enter the customer's phone number." });
            if (!check.activated) return JSON.stringify({ status: 'error', message: 'Confirm the SIM has been activated.' });"""
        return rx.call_script(
            _api_write_script("POST", LINES_URL + "register/", body, before),
            callback=LineState.handle_registration_result,
        )

    @rx.event
    def handle_registration_result(self, result: str):
        from .batch_state import BoxState

        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The server's reply couldn't be read. Check My boxes before trying again."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The SIM couldn't be marked as sold.")
            return
        line = data.get("data") or {}
        box = line.get("box") or {}
        message = f"{line.get('serial_number', 'SIM')} sold."
        if box:
            message += f" {box.get('remaining', 0)} cards left in {box.get('name', 'this box')}."
        self.error = ""
        self.registration_serial = ""
        return [
            rx.call_script(
                "['line-customer-name', 'line-customer-phone'].forEach((id) => {"
                " const el = document.getElementById(id); if (el) el.value = ''; });"
                " const box = document.getElementById('line-activation-confirmed'); if (box) box.checked = false;"
                " const serial = document.getElementById('line-registration-serial'); if (serial) serial.focus();"
            ),
            rx.toast.success(message, position="top-center", duration=6000),
            LineState.load_page(self.page_key, 1),
            BoxState.load(self.page_key),
        ]

    @rx.event
    def select_registration_line(self, serial: str):
        self.registration_serial = serial
        return rx.redirect("/ambassador/register-sim")

    @rx.event
    def start_scanner(self):
        self.scanner_active = True
        self.scanner_message = "Allow camera access and point it at a QR code or Code 128 barcode."
        script = """
        (async () => {
            const state = { stop: false, stream: null };
            window.__dealerVanLineScanner = state;
            const stop = () => {
                state.stop = true;
                if (state.stream) state.stream.getTracks().forEach((track) => track.stop());
                const video = document.querySelector('#line-scanner-preview video');
                if (video) video.srcObject = null;
            };
            try {
                if (!('BarcodeDetector' in window) || !navigator.mediaDevices?.getUserMedia) {
                    return JSON.stringify({ status: 'unsupported' });
                }
                const supported = await BarcodeDetector.getSupportedFormats();
                const formats = ['qr_code', 'code_128'].filter((format) => supported.includes(format));
                if (!formats.length) return JSON.stringify({ status: 'unsupported' });
                const detector = new BarcodeDetector({ formats });
                const container = document.getElementById('line-scanner-preview');
                const video = document.createElement('video');
                video.autoplay = true;
                video.muted = true;
                video.playsInline = true;
                video.style.width = '100%';
                video.style.maxHeight = '280px';
                container.replaceChildren(video);
                state.stream = await navigator.mediaDevices.getUserMedia({
                    video: { facingMode: { ideal: 'environment' } }
                });
                video.srcObject = state.stream;
                await video.play();
                while (!state.stop) {
                    const results = await detector.detect(video);
                    if (results.length) {
                        const serial = results[0].rawValue.trim();
                        const input = document.getElementById('line-registration-serial');
                        input.value = serial;
                        input.dispatchEvent(new Event('input', { bubbles: true }));
                        stop();
                        return JSON.stringify({ status: 'ok', serial });
                    }
                    await new Promise((resolve) => setTimeout(resolve, 200));
                }
                stop();
                return JSON.stringify({ status: 'cancelled' });
            } catch (error) {
                const cancelled = state.stop;
                stop();
                return JSON.stringify({
                    status: cancelled ? 'cancelled' : 'error',
                    message: cancelled ? '' : 'Camera scanning failed. Enter the SIM serial manually.'
                });
            }
        })()
        """
        return rx.call_script(script, callback=LineState.handle_scanner_result)

    @rx.event
    def stop_scanner(self):
        self.scanner_active = False
        return rx.call_script(
            "if (window.__dealerVanLineScanner) { "
            "window.__dealerVanLineScanner.stop = true; "
            "if (window.__dealerVanLineScanner.stream) "
            "window.__dealerVanLineScanner.stream.getTracks().forEach((track) => track.stop()); }"
        )

    @rx.event
    def handle_scanner_result(self, result: str):
        self.scanner_active = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.scanner_message = "The scanner response could not be read. Enter the serial manually."
            return
        if data.get("status") == "ok":
            self.registration_serial = data.get("serial", "")
            self.scanner_message = "Barcode captured. Verify the serial before submitting."
        elif data.get("status") == "unsupported":
            self.scanner_message = "QR/Code 128 scanning is not supported by this browser. Enter the serial manually."
        elif data.get("status") == "error":
            self.scanner_message = data.get("message", "Camera scanning failed. Enter the serial manually.")

    @rx.event
    def load_history(self, line_id: str, serial: str):
        self.history_serial = serial
        self.history_loading = True
        self.history_error = ""
        path = LINES_URL + line_id + "/history/"
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(path)}, {{ credentials: 'include' }});
                let data = [];
                try {{ data = await response.json(); }} catch (error) {{ data = []; }}
                if (!response.ok) {{
                    const detail = data.detail;
                    return JSON.stringify({{
                        status: 'error',
                        message: (typeof detail === 'string' && detail) ||
                            'Could not load allocation history (HTTP ' + response.status + ').'
                    }});
                }}
                return JSON.stringify({{
                    status: 'ok',
                    rows: data.map((row) => [
                        row.ambassador_name || String(row.ambassador),
                        row.allocated_by_name || String(row.allocated_by),
                        row.effective_from || '',
                        row.effective_to || 'Current',
                        row.reason || '—'
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API to load allocation history.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=LineState.handle_history_result)

    @rx.event
    def handle_history_result(self, result: str):
        self.history_loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.history_error = "The allocation history response could not be read."
            return
        if data.get("status") != "ok":
            self.history_rows = []
            self.history_error = data.get("message", "Could not load allocation history.")
            return
        self.history_rows = data.get("rows", [])
        self.history_error = ""

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The SIM operation response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The SIM operation failed.")
            return
        self.error = ""
        self.success = "SIM changes saved successfully."
        if self.page_key == "ambassador-registration":
            self.registration_serial = ""
        self.selected_line_id = ""
        self.selected_line_serial = ""
        self.selected_line_ids = []
        self.history_rows = []
        return LineState.load_page(self.page_key, self.page_number)
