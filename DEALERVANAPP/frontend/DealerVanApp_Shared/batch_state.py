"""SIM boxes: who has which box, how many cards are left, and moving boxes around."""

import json
from datetime import date, datetime

import reflex as rx

from .portal_state import API_BASE, NAIROBI, _api_write_script
from .scanner import STOP_SCAN_SCRIPT, scan_message, scan_script, serial_range_preview

BATCHES_URL = f"{API_BASE}/api/v1/lines/batches/"

HOLDER_FILTERS = ["All boxes", "In the warehouse", "With drivers", "With ambassadors"]
HOLDER_FILTER_PARAMS = {
    "In the warehouse": "warehouse",
    "With drivers": "DRIVER",
    "With ambassadors": "BRAND_AMBASSADOR",
}
ASSIGN_SELL = "Brand Ambassador, to sell"
ASSIGN_DELIVER = "Driver, to deliver"
ROLE_LABELS = {"BRAND_AMBASSADOR": "Brand Ambassador", "DRIVER": "Driver", "ADMINISTRATOR": "Administrator"}


def _short_serial(serial: str) -> str:
    return "…" + serial[-6:] if len(serial) > 8 else serial


def _when(value: str) -> str:
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    if moment.tzinfo is not None:
        moment = moment.astimezone(NAIROBI)
    return moment.strftime("%-d %b %Y, %H:%M")


def _day(value: str) -> str:
    try:
        return date.fromisoformat(value).strftime("%-d %b %Y")
    except (TypeError, ValueError):
        return ""


def _expiry_tone(value: str) -> str:
    try:
        days = (date.fromisoformat(value) - datetime.now(NAIROBI).date()).days
    except (TypeError, ValueError):
        return ""
    if days < 0:
        return "past"
    if days <= 60:
        return "soon"
    return ""


def _person_option(person: dict) -> str:
    return f"{person['full_name']} ({person['phone']})"


def _box_row(box: dict, me: int) -> dict[str, str]:
    counts = box.get("counts") or {}
    total = int(counts.get("total", 0))
    sold = int(counts.get("sold", 0))
    remaining = int(counts.get("remaining", 0))
    holder = box.get("holder") or {}
    deliver_to = box.get("deliver_to") or {}
    if not holder:
        kind = "warehouse"
    elif holder.get("role") == "DRIVER":
        kind = "driver"
    else:
        kind = "ambassador"
    box_number = box.get("box_number") or ""
    start, end = box.get("start_serial") or "", box.get("end_serial") or ""
    return {
        "id": str(box["id"]),
        "title": f"Box {box_number}" if box_number else box.get("name", ""),
        "name": box.get("name", ""),
        "reference": box.get("reference", ""),
        "range": f"{_short_serial(start)} – {_short_serial(end)}" if start and end else "—",
        "start": start,
        "end": end,
        "kind": kind,
        "holder_id": str(holder.get("id", "")),
        "holder_name": holder.get("full_name", "Warehouse"),
        "holder_phone": holder.get("phone", ""),
        "deliver_to_name": deliver_to.get("full_name", ""),
        "since": _when(box.get("holder_since") or ""),
        "total": str(total),
        "sold": str(sold),
        "remaining": str(remaining),
        "sold_pct": f"{round(100 * sold / total) if total else 0}%",
        "activate_by": _day(box.get("activate_by") or ""),
        "expiry": _expiry_tone(box.get("activate_by") or ""),
        "notes": box.get("notes", ""),
        "mine": "1" if holder.get("id") == me else "0",
    }


def _load_script(page_key: str, params: str) -> str:
    return f"""
    (async () => {{
        const apiBase = {json.dumps(API_BASE)};
        const pageKey = {json.dumps(page_key)};
        const get = async (path) => {{
            const response = await fetch(apiBase + path, {{ credentials: 'include' }});
            let body = {{}};
            try {{ body = await response.json(); }} catch (error) {{ body = {{}}; }}
            if (!response.ok) {{
                const detail = body.detail;
                throw new Error((typeof detail === 'string' && detail) ||
                    'Could not load SIM boxes (HTTP ' + response.status + ').');
            }}
            return body;
        }};
        const all = async (path) => {{
            let rows = [];
            let next = path;
            for (let page = 0; next && page < 25; page += 1) {{
                const body = await get(next);
                rows = rows.concat(Array.isArray(body) ? body : (body.results || []));
                next = body.next ? body.next.replace(/^https?:\\/\\/[^/]+/, '') : null;
            }}
            return rows;
        }};
        try {{
            // These requests don't depend on each other, so run them together.
            const isAdmin = pageKey === 'admin-batches';
            const [me, boxes, summary, ambassadors, drivers] = await Promise.all([
                get('/api/v1/accounts/me/'),
                all('/api/v1/lines/batches/?page_size=200' + {json.dumps(params)}),
                isAdmin ? get('/api/v1/lines/batches/holders/') : null,
                isAdmin ? all('/api/v1/accounts/users/?role=BRAND_AMBASSADOR&status=ACTIVE&page_size=200') : [],
                isAdmin ? all('/api/v1/accounts/users/?role=DRIVER&status=ACTIVE&page_size=200') : [],
            ]);
            const person = (row) => ({{ id: row.id, full_name: row.full_name, phone: row.phone }});
            return JSON.stringify({{
                status: 'ok', me: me.id, boxes, summary,
                ambassadors: ambassadors.map(person), drivers: drivers.map(person)
            }});
        }} catch (error) {{
            return JSON.stringify({{ status: 'error', message: error.message || 'Could not load SIM boxes.' }});
        }}
    }})()
    """


class BoxState(rx.State):
    page_key: str = "admin-batches"
    loading: bool = False
    loaded: bool = False
    error: str = ""
    me: int = 0

    boxes: list[dict[str, str]] = rx.field(default_factory=list)
    search: str = ""
    holder_filter: str = "All boxes"
    person_filter_id: str = ""
    person_filter_name: str = ""

    totals: dict[str, int] = rx.field(default_factory=dict)
    warehouse_boxes: int = 0
    warehouse_remaining: int = 0
    holders: list[dict[str, str]] = rx.field(default_factory=list)
    ambassador_options: list[str] = rx.field(default_factory=list)
    driver_options: list[str] = rx.field(default_factory=list)
    person_ids: dict[str, int] = rx.field(default_factory=dict)

    # Add a box
    add_open: bool = False
    add_saving: bool = False
    add_error: str = ""
    add_box_number: str = ""
    add_reference: str = ""
    add_start: str = ""
    add_end: str = ""
    add_quantity: str = ""
    add_activate_by: str = ""

    # Camera scanning, shared by the add form and the sell page
    scan_target: str = ""
    scan_message: str = ""

    # Give a box to someone
    assign_open: bool = False
    assign_saving: bool = False
    assign_error: str = ""
    assign_box_id: str = ""
    assign_box_title: str = ""
    assign_box_remaining: str = ""
    assign_current: str = ""
    assign_mode: str = ASSIGN_SELL
    assign_person: str = ""
    assign_deliver_to: str = ""

    # History
    history_open: bool = False
    history_loading: bool = False
    history_error: str = ""
    history_title: str = ""
    history_rows: list[dict[str, str]] = rx.field(default_factory=list)

    # ----- Derived ---------------------------------------------------------------

    @rx.var
    def range_count(self) -> int:
        return serial_range_preview(self.add_start, self.add_end)[0]

    @rx.var
    def range_problem(self) -> str:
        return serial_range_preview(self.add_start, self.add_end)[1]

    @rx.var
    def quantity_mismatch(self) -> str:
        count = serial_range_preview(self.add_start, self.add_end)[0]
        quantity = self.add_quantity.strip()
        if not count or not quantity.isdigit() or int(quantity) == count:
            return ""
        return f"The serials cover {count} cards but you entered {quantity}. Check the label before saving."

    @rx.var
    def my_boxes(self) -> list[dict[str, str]]:
        return [box for box in self.boxes if box["mine"] == "1"]

    @rx.var
    def incoming_boxes(self) -> list[dict[str, str]]:
        return [box for box in self.boxes if box["mine"] != "1"]

    @rx.var
    def my_remaining(self) -> int:
        return sum(int(box["remaining"]) for box in self.boxes if box["mine"] == "1")

    @rx.var
    def my_sold(self) -> int:
        return sum(int(box["sold"]) for box in self.boxes if box["mine"] == "1")

    @rx.var
    def assign_people(self) -> list[str]:
        return self.driver_options if self.assign_mode == ASSIGN_DELIVER else self.ambassador_options

    # ----- Loading ---------------------------------------------------------------

    @rx.event
    def load(self, page_key: str):
        self.page_key = page_key
        self.loading = True
        self.error = ""
        params = ""
        if page_key == "admin-batches":
            if self.search.strip():
                params += "&search=" + _urlquote(self.search.strip())
            if self.person_filter_id:
                params += "&holder=" + self.person_filter_id
            elif self.holder_filter in HOLDER_FILTER_PARAMS:
                params += "&holder=" + HOLDER_FILTER_PARAMS[self.holder_filter]
        return rx.call_script(_load_script(page_key, params), callback=BoxState.handle_load)

    @rx.event
    def handle_load(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except (TypeError, json.JSONDecodeError):
            self.error = "The SIM box list couldn't be read. Refresh to try again."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Could not load SIM boxes.")
            return
        self.loaded = True
        self.me = int(data.get("me") or 0)
        self.boxes = [_box_row(box, self.me) for box in data.get("boxes", [])]
        summary = data.get("summary")
        if summary:
            self.totals = {key: int(value) for key, value in (summary.get("totals") or {}).items()}
            warehouse = summary.get("warehouse") or {}
            self.warehouse_boxes = int(warehouse.get("boxes", 0))
            self.warehouse_remaining = int(warehouse.get("remaining", 0))
            self.holders = [
                {
                    "id": str(row["id"]),
                    "name": row["full_name"],
                    "phone": row["phone"],
                    "role": ROLE_LABELS.get(row["role"], row["role"]),
                    "boxes": str(row["boxes"]),
                    "remaining": str(row["remaining"]),
                    "sold": str(row["sold"]),
                    "incoming": str(row["incoming_boxes"]),
                }
                for row in summary.get("holders", [])
            ]
            people = {"ambassadors": [], "drivers": []}
            ids = {}
            for group, labels in people.items():
                for row in data.get(group, []):
                    label = _person_option(row)
                    ids[label] = int(row["id"])
                    labels.append(label)
            self.ambassador_options = people["ambassadors"]
            self.driver_options = people["drivers"]
            self.person_ids = ids

    @rx.event
    def set_search(self, value: str):
        self.search = value

    @rx.event
    def set_holder_filter(self, value: str):
        self.holder_filter = value
        self.person_filter_id = ""
        self.person_filter_name = ""
        return BoxState.load(self.page_key)

    @rx.event
    def show_person(self, person_id: str, name: str):
        self.person_filter_id = person_id
        self.person_filter_name = name
        self.holder_filter = "All boxes"
        return BoxState.load(self.page_key)

    @rx.event
    def show_warehouse(self):
        return BoxState.set_holder_filter("In the warehouse")

    @rx.event
    def clear_person(self):
        return BoxState.set_holder_filter("All boxes")

    # ----- Add a box -------------------------------------------------------------

    @rx.event
    def open_add(self):
        self.add_open = True
        self.add_error = ""
        self.add_box_number = ""
        self.add_reference = ""
        self.add_start = ""
        self.add_end = ""
        self.add_quantity = ""
        self.add_activate_by = ""
        self.scan_target = ""
        self.scan_message = ""

    @rx.event
    def set_add_open(self, value: bool):
        self.add_open = value
        if not value:
            return BoxState.stop_scan

    @rx.event
    def set_add_box_number(self, value: str):
        self.add_box_number = value

    @rx.event
    def set_add_reference(self, value: str):
        self.add_reference = value

    @rx.event
    def set_add_start(self, value: str):
        self.add_start = "".join(value.split())

    @rx.event
    def set_add_end(self, value: str):
        self.add_end = "".join(value.split())

    @rx.event
    def set_add_quantity(self, value: str):
        self.add_quantity = value

    @rx.event
    def set_add_activate_by(self, value: str):
        self.add_activate_by = value

    @rx.event
    def save_box(self):
        if not self.add_reference.strip():
            self.add_error = "Enter the batch code from the label."
            return
        count, problem = serial_range_preview(self.add_start, self.add_end)
        if not count:
            self.add_error = problem or "Scan or type both the start and end serial."
            return
        self.add_saving = True
        self.add_error = ""
        payload = {
            "box_number": self.add_box_number.strip(),
            "reference": self.add_reference.strip(),
            "start_serial": self.add_start,
            "end_serial": self.add_end,
            "activate_by": self.add_activate_by or None,
        }
        if self.add_quantity.strip().isdigit():
            payload["quantity"] = int(self.add_quantity.strip())
        body = (
            "(() => { const payload = "
            + json.dumps(payload)
            + "; payload.notes = ((document.getElementById('box-notes') || {}).value || '').trim(); return payload; })()"
        )
        return rx.call_script(_api_write_script("POST", BATCHES_URL, body), callback=BoxState.handle_save_box)

    @rx.event
    def handle_save_box(self, result: str):
        self.add_saving = False
        data = _result(result)
        if data.get("status") != "ok":
            self.add_error = data.get("message", "The box couldn't be added.")
            return
        box = data.get("data") or {}
        total = (box.get("counts") or {}).get("total", 0)
        self.add_open = False
        return [
            BoxState.stop_scan,
            rx.toast.success(f"{box.get('name', 'Box')} added with {total} SIM cards.", position="top-center"),
            BoxState.load(self.page_key),
        ]

    # ----- Scanning --------------------------------------------------------------

    @rx.event
    def start_scan(self, target: str):
        inputs = {"start": "box-start-serial", "end": "box-end-serial", "sell": "line-registration-serial"}
        self.scan_target = target
        self.scan_message = "Point the camera at the barcode. Hold steady about 15 cm away."
        return rx.call_script(
            scan_script("box-scanner-preview", inputs.get(target, "box-start-serial")),
            callback=BoxState.handle_scan,
        )

    @rx.event
    def handle_scan(self, result: str):
        target = self.scan_target
        self.scan_target = ""
        value, message = scan_message(result)
        self.scan_message = message
        if not value:
            return
        if target == "start":
            self.add_start = "".join(value.split())
        elif target == "end":
            self.add_end = "".join(value.split())
        elif target == "sell":
            from .line_state import LineState

            return LineState.set_registration_serial(value)

    @rx.event
    def stop_scan(self):
        self.scan_target = ""
        self.scan_message = ""
        return rx.call_script(STOP_SCAN_SCRIPT)

    # ----- Give a box to someone -------------------------------------------------

    @rx.event
    def open_assign(self, box: dict[str, str]):
        self.assign_open = True
        self.assign_error = ""
        self.assign_box_id = box["id"]
        self.assign_box_title = box["title"]
        self.assign_box_remaining = box["remaining"]
        if box["kind"] == "warehouse":
            self.assign_current = "In the warehouse"
        elif box["kind"] == "driver":
            self.assign_current = f"With {box['holder_name']} (driver), for {box['deliver_to_name']}"
        else:
            self.assign_current = f"With {box['holder_name']}"
        self.assign_mode = ASSIGN_SELL
        self.assign_person = ""
        self.assign_deliver_to = ""

    @rx.event
    def set_assign_open(self, value: bool):
        self.assign_open = value

    @rx.event
    def set_assign_mode(self, value: str):
        self.assign_mode = value
        self.assign_person = ""
        self.assign_deliver_to = ""

    @rx.event
    def set_assign_person(self, value: str):
        self.assign_person = value

    @rx.event
    def set_assign_deliver_to(self, value: str):
        self.assign_deliver_to = value

    @rx.event
    def save_assign(self):
        if not self.assign_person:
            self.assign_error = "Choose who gets the box."
            return
        payload: dict = {"holder": self.person_ids.get(self.assign_person)}
        if self.assign_mode == ASSIGN_DELIVER:
            if not self.assign_deliver_to:
                self.assign_error = "Choose the Brand Ambassador the driver is delivering to."
                return
            payload["deliver_to"] = self.person_ids.get(self.assign_deliver_to)
        self.assign_saving = True
        self.assign_error = ""
        body = (
            "(() => { const payload = "
            + json.dumps(payload)
            + "; payload.reason = ((document.getElementById('box-assign-reason') || {}).value || '').trim();"
            " return payload; })()"
        )
        return rx.call_script(
            _api_write_script("POST", f"{BATCHES_URL}{self.assign_box_id}/assign/", body),
            callback=BoxState.handle_assign,
        )

    @rx.event
    def handle_assign(self, result: str):
        self.assign_saving = False
        data = _result(result)
        if data.get("status") != "ok":
            self.assign_error = data.get("message", "The box couldn't be handed over.")
            return
        self.assign_open = False
        person = self.assign_person.split(" (")[0]
        if self.assign_mode == ASSIGN_DELIVER:
            target = self.assign_deliver_to.split(" (")[0]
            message = f"{self.assign_box_title} is with {person} for delivery to {target}."
        else:
            message = f"{self.assign_box_title} given to {person}. {self.assign_box_remaining} cards to sell."
        return [rx.toast.success(message, position="top-center"), BoxState.load(self.page_key)]

    # ----- Return, deliver -------------------------------------------------------

    @rx.event
    def return_box(self, box_id: str, title: str):
        before = (
            "if (!window.confirm("
            + json.dumps(f"Return {title} to the warehouse? Unsold cards come back into stock.")
            + ")) return JSON.stringify({ status: 'cancelled' });"
        )
        return rx.call_script(
            _api_write_script("POST", f"{BATCHES_URL}{box_id}/return/", "null", before),
            callback=BoxState.handle_simple,
        )

    @rx.event
    def deliver_box(self, box_id: str, title: str, person: str):
        before = (
            "if (!window.confirm("
            + json.dumps(f"Confirm you have handed {title} to {person}?")
            + ")) return JSON.stringify({ status: 'cancelled' });"
        )
        return rx.call_script(
            _api_write_script("POST", f"{BATCHES_URL}{box_id}/deliver/", "null", before),
            callback=BoxState.handle_simple,
        )

    @rx.event
    def handle_simple(self, result: str):
        data = _result(result)
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            return rx.toast.error(data.get("message", "That didn't work. Try again."), position="top-center")
        box = data.get("data") or {}
        holder = (box.get("holder") or {}).get("full_name")
        message = f"{box.get('name', 'Box')} delivered to {holder}." if holder else (
            f"{box.get('name', 'Box')} is back in the warehouse."
        )
        return [rx.toast.success(message, position="top-center"), BoxState.load(self.page_key)]

    # ----- History ---------------------------------------------------------------

    @rx.event
    def open_history(self, box_id: str, title: str):
        self.history_open = True
        self.history_loading = True
        self.history_error = ""
        self.history_title = title
        self.history_rows = []
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(f"{BATCHES_URL}{box_id}/history/")}, {{ credentials: 'include' }});
                const data = await response.json();
                if (!response.ok) return JSON.stringify({{ status: 'error', message: 'Could not load the history.' }});
                return JSON.stringify({{ status: 'ok', data }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: 'Could not reach the server.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=BoxState.handle_history)

    @rx.event
    def set_history_open(self, value: bool):
        self.history_open = value

    @rx.event
    def handle_history(self, result: str):
        self.history_loading = False
        data = _result(result)
        if data.get("status") != "ok":
            self.history_error = data.get("message", "Could not load the history.")
            return
        rows = []
        for row in data.get("data") or []:
            holder = row.get("holder") or {}
            deliver_to = row.get("deliver_to") or {}
            by = row.get("assigned_by") or {}
            if row.get("purpose") == "DELIVER":
                what = f"Driver, delivering to {deliver_to.get('full_name', '—')}"
            else:
                what = "Selling"
            rows.append(
                {
                    "holder": holder.get("full_name", "—"),
                    "what": what,
                    "by": by.get("full_name", "—"),
                    "from": _when(row.get("started_at") or ""),
                    "to": _when(row.get("ended_at") or "") or "Now",
                    "ended": row.get("end_reason") or "",
                    "reason": row.get("reason") or "",
                }
            )
        self.history_rows = rows


def _result(result: str) -> dict:
    try:
        return json.loads(result)
    except (TypeError, json.JSONDecodeError):
        return {"status": "error", "message": "The server's reply couldn't be read."}


def _urlquote(value: str) -> str:
    from urllib.parse import quote

    return quote(value, safe="")
