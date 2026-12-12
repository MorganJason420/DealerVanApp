import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState

EXPENSES_URL = f"{API_BASE}/api/v1/expenses/"
EXPENSE_CATEGORIES = ["FUEL", "AIRTIME", "MAINTENANCE", "COMPLIANCE", "OTHER"]


def _mutation_script(path: str, method: str, payload: str, confirmation: str = "") -> str:
    return f"""
    (async () => {{
        try {{
            const body = {payload};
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
                body: JSON.stringify(body)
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


class ExpenseState(rx.State):
    loading: bool = False
    error: str = ""
    success: str = ""
    search: str = ""
    category_filter: str = "All categories"
    date_from: str = ""
    date_to: str = ""
    page_number: int = 1
    total_records: int = 0
    has_next: bool = False
    records: list[list[str]] = rx.field(default_factory=list)
    vehicle_options: list[str] = rx.field(default_factory=list)
    outlet_options: list[str] = rx.field(default_factory=list)
    category: str = "OTHER"
    replacing_expense_id: str = ""

    @rx.event
    def load_page(self, page_number: int = 1):
        self.page_number = max(1, page_number)
        self.loading = True
        self.error = ""
        search = self.search.strip()
        category = self.category_filter
        date_from = self.date_from
        date_to = self.date_to
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const fetchJson = async (path) => {{
                const response = await fetch(apiBase + path, {{ credentials: 'include' }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) {{
                    const detail = data.detail;
                    const messages = detail && typeof detail === 'object'
                        ? Object.values(detail).flat(Infinity)
                        : Object.values(data).flat(Infinity);
                    throw new Error((typeof detail === 'string' && detail) ||
                        (messages.length ? String(messages[0]) :
                        'Request failed (HTTP ' + response.status + ').'));
                }}
                return data;
            }};
            try {{
                // Start loading the data while the session is checked.
                const dataPromise = (async () => {{
                    const params = new URLSearchParams({{
                        page_size: '50',
                        page: String({json.dumps(self.page_number)})
                    }});
                    if ({json.dumps(search)}) params.set('search', {json.dumps(search)});
                    if ({json.dumps(category)} !== 'All categories') {{
                        params.set('category', {json.dumps(category)});
                    }}
                    if ({json.dumps(date_from)}) params.set('date__gte', {json.dumps(date_from)});
                    if ({json.dumps(date_to)}) params.set('date__lte', {json.dumps(date_to)});
                    const [expenseData, options] = await Promise.all([
                        fetchJson('/api/v1/expenses/?' + params.toString()),
                        fetchJson('/api/v1/organisation/assignment-options/')
                    ]);
                    const rows = Array.isArray(expenseData.results) ? expenseData.results : [];
                    const mapped = rows.map((row) => {{
                        const detail = row.fuel_details
                            ? row.fuel_details.liters + ' L @ KES ' +
                                row.fuel_details.price_per_liter + ' · Odometer ' +
                                (row.fuel_details.odometer == null ? '—' : row.fuel_details.odometer)
                            : (row.airtime_details
                                ? row.airtime_details.recipient_phone + ' · ' +
                                    row.airtime_details.network
                                : '');
                        return [
                            String(row.id), row.date || '', row.category || '',
                            String(row.amount || '0.00'),
                            [row.vehicle_registration, row.outlet_name].filter(Boolean).join(' · ') || '—',
                            row.description || '', row.is_void ? 'VOID' : 'ACTIVE',
                            detail, row.void_reason || '',
                            row.replaced_by == null ? '' : String(row.replaced_by),
                            row.vehicle == null ? '' : String(row.vehicle),
                            row.outlet == null ? '' : String(row.outlet),
                            row.fuel_details ? String(row.fuel_details.liters) : '',
                            row.fuel_details ? String(row.fuel_details.price_per_liter) : '',
                            row.fuel_details && row.fuel_details.odometer != null
                                ? String(row.fuel_details.odometer) : '',
                            row.airtime_details ? row.airtime_details.recipient_phone : '',
                            row.airtime_details ? row.airtime_details.network : ''
                        ];
                    }});
                    return JSON.stringify({{
                        status: 'ok',
                        records: mapped,
                        vehicles: (options.vehicles || []).map((item) =>
                            String(item.id) + ' - ' + item.label
                        ),
                        outlets: (options.outlets || []).map((item) =>
                            String(item.id) + ' - ' + item.label
                        ),
                        count: Number(expenseData.count !== undefined ? expenseData.count : mapped.length),
                        has_next: Boolean(expenseData.next)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const user = await fetchJson('/api/v1/accounts/me/');
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== 'ADMINISTRATOR') return JSON.stringify({{ status: 'forbidden' }});
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: error.message || 'Expense records could not be loaded.'
                }});
            }}
        }})()
        """
        return rx.call_script(script, callback=ExpenseState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The expense response could not be read."
            return
        status = data.get("status")
        if status in ("inactive", "anonymous"):
            self.error = "Your active account session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if status == "forbidden":
            self.error = "Expense records are only available to Administrators."
            return
        if status != "ok":
            self.error = data.get("message", "Expense records could not be loaded.")
            return
        self.records = data.get("records", [])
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
    def set_category_filter(self, value: str):
        self.category_filter = value
        self.page_number = 1

    @rx.event
    def set_date_from(self, value: str):
        self.date_from = value
        self.page_number = 1

    @rx.event
    def set_date_to(self, value: str):
        self.date_to = value
        self.page_number = 1

    @rx.event
    def set_category(self, value: str):
        self.category = value

    @rx.event
    def select_replacement(
        self,
        expense_id: str,
        category: str,
        date: str,
        amount: str,
        description: str,
        vehicle_id: str,
        outlet_id: str,
        fuel_liters: str,
        fuel_price: str,
        fuel_odometer: str,
        airtime_phone: str,
        airtime_network: str,
    ):
        self.replacing_expense_id = expense_id
        self.category = category
        values = {
            "expense-date": date,
            "expense-amount": amount,
            "expense-description": description,
            "expense-vehicle": vehicle_id,
            "expense-outlet": outlet_id,
            "expense-fuel-liters": fuel_liters,
            "expense-fuel-price": fuel_price,
            "expense-fuel-odometer": fuel_odometer,
            "expense-airtime-phone": airtime_phone,
            "expense-airtime-network": airtime_network,
            "expense-reason": "",
        }
        return rx.call_script(
            "const values = "
            + json.dumps(values)
            + "; Object.entries(values).forEach(([id, value]) => { "
            + "const field = document.getElementById(id); if (!field) return; "
            + "if (id === 'expense-vehicle' || id === 'expense-outlet') { "
            + "const option = Array.from(field.options).find((item) => "
            + "item.value.startsWith(value + ' - ')); field.value = option ? option.value : ''; "
            + "} else { field.value = value; } });"
        )

    @rx.event
    def cancel_replacement(self):
        self.replacing_expense_id = ""
        return ExpenseState.clear_form()

    @rx.event
    def clear_form(self):
        self.replacing_expense_id = ""
        self.category = "OTHER"
        return rx.call_script(
            "['expense-amount','expense-description','expense-date','expense-vehicle',"
            "'expense-outlet','expense-reason','expense-fuel-liters','expense-fuel-price',"
            "'expense-fuel-odometer','expense-airtime-phone','expense-airtime-network']"
            ".forEach((id) => { const field = document.getElementById(id); if (field) field.value = ''; });"
        )

    @rx.event
    def save_expense(self):
        self.loading = True
        self.error = ""
        payload = """{
            amount: document.getElementById('expense-amount').value,
            date: document.getElementById('expense-date').value,
            category: document.getElementById('expense-category').value,
            description: document.getElementById('expense-description').value.trim(),
            vehicle: document.getElementById('expense-vehicle').value
                ? Number(document.getElementById('expense-vehicle').value.split(' - ')[0]) : null,
            outlet: document.getElementById('expense-outlet').value
                ? Number(document.getElementById('expense-outlet').value.split(' - ')[0]) : null
        }"""
        category_details = """if (record.category === 'FUEL') {
            record.fuel_liters = document.getElementById('expense-fuel-liters').value;
            record.fuel_price_per_liter = document.getElementById('expense-fuel-price').value;
            record.fuel_odometer = document.getElementById('expense-fuel-odometer').value
                ? Number(document.getElementById('expense-fuel-odometer').value) : null;
        } else if (record.category === 'AIRTIME') {
            record.airtime_recipient_phone =
                document.getElementById('expense-airtime-phone').value.trim();
            record.airtime_network =
                document.getElementById('expense-airtime-network').value.trim();
        }"""
        required_fields = """if (!record.amount || !record.date || !record.description) {
            return JSON.stringify({ status: 'error', message: 'Enter the amount, date, and description.' });
        }"""
        if self.replacing_expense_id:
            endpoint = f"{EXPENSES_URL}{self.replacing_expense_id}/void-replace/"
            final_body = (
                "(() => { const replacement = "
                + payload
                + "; "
                + category_details.replace("record", "replacement")
                + " return { reason: document.getElementById('expense-reason').value.trim(), "
                + "replacement: replacement }; })()"
            )
            confirmation = """if (!body.reason) {
                return JSON.stringify({ status: 'error', message: 'Provide a replacement reason.' });
            }
            if (!body.replacement.amount || !body.replacement.date ||
                !body.replacement.description) {
                return JSON.stringify({ status: 'error', message: 'Enter the amount, date, and description.' });
            }
            if (!window.confirm('Void this expense and create the replacement record?')) {
                return JSON.stringify({ status: 'cancelled' });
            }"""
        else:
            endpoint = EXPENSES_URL
            final_body = payload
            confirmation = (
                category_details.replace("record", "body")
                + required_fields.replace("record", "body")
                + """
            if (!window.confirm('Create this operational expense in KES?')) {
                return JSON.stringify({ status: 'cancelled' });
            }"""
            )
        return rx.call_script(
            _mutation_script(endpoint, "POST", final_body, confirmation),
            callback=ExpenseState.handle_mutation_result,
        )

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The expense operation response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The expense operation failed.")
            return
        self.success = (
            "Expense voided and replacement recorded in KES."
            if self.replacing_expense_id
            else "Expense recorded in KES."
        )
        self.error = ""
        self.replacing_expense_id = ""
        return ExpenseState.load_page(self.page_number)
