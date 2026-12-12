import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState

NOTIFICATIONS_URL = f"{API_BASE}/api/v1/notifications/"


class NotificationState(rx.State):
    loading: bool = False
    error: str = ""
    success: str = ""
    page_key: str = ""
    search: str = ""
    read_filter: str = "All"
    page_number: int = 1
    total_records: int = 0
    has_next: bool = False
    records: list[list[str]] = rx.field(default_factory=list)
    user_options: list[str] = rx.field(default_factory=list)

    @rx.event
    def load_page(self, page_key: str, page_number: int = 1):
        self.page_key = page_key
        self.page_number = max(1, page_number)
        self.loading = True
        self.error = ""
        role = {
            "admin-notifications": "ADMINISTRATOR",
            "ambassador-notifications": "BRAND_AMBASSADOR",
            "driver-notifications": "DRIVER",
        }[page_key]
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
                    if ({json.dumps(self.search.strip())}) {{
                        params.set('search', {json.dumps(self.search.strip())});
                    }}
                    if ({json.dumps(self.read_filter)} !== 'All') {{
                        params.set('is_read', {json.dumps(self.read_filter)} === 'Read' ? 'true' : 'false');
                    }}
                    const result = await fetchJson('/api/v1/notifications/?' + params.toString());
                    const rows = (Array.isArray(result.results) ? result.results : []).map((item) => {{
                        const delivery = (item.deliveries || []).map((entry) =>
                            entry.channel + ': ' + (entry.delivered_at || 'pending') +
                            (entry.retry_count ? ' · retries ' + entry.retry_count : '') +
                            (entry.last_error ? ' · ' + entry.last_error : '')
                        ).join(' | ');
                        return [
                            String(item.id), item.title || '', item.body || '',
                            item.created_at || '', item.is_read ? 'READ' : 'UNREAD',
                            item.read_at || '', delivery
                        ];
                    }});
                    let users = [];
                    if ({json.dumps(page_key)} === 'admin-notifications') {{
                        const userResult = await fetchJson('/api/v1/accounts/users/?status=ACTIVE&page_size=100');
                        users = (Array.isArray(userResult.results) ? userResult.results : []).map((item) =>
                            String(item.id) + ' - ' + item.full_name + ' (' + item.phone + ') · ' + item.role
                        );
                    }}
                    return JSON.stringify({{
                        status: 'ok',
                        rows,
                        users,
                        count: Number(result.count || 0),
                        has_next: Boolean(result.next)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const user = await fetchJson('/api/v1/accounts/me/');
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== {json.dumps(role)}) return JSON.stringify({{ status: 'forbidden' }});
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message }});
            }}
        }})()
        """
        return rx.call_script(script, callback=NotificationState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The notification response could not be read."
            return
        if data.get("status") in ("inactive", "anonymous"):
            self.error = "Your active account session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if data.get("status") == "forbidden":
            self.error = "Notifications are available only to the signed-in role."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Notifications could not be loaded.")
            return
        self.records = data.get("rows", [])
        self.user_options = data.get("users", [])
        self.total_records = int(data.get("count", len(self.records)))
        self.has_next = bool(data.get("has_next", False))
        self.error = ""

    @rx.event
    def set_search(self, value: str):
        self.search = value
        self.page_number = 1

    @rx.event
    def set_read_filter(self, value: str):
        self.read_filter = value
        self.page_number = 1

    @rx.event
    def mark_read(self, notification_id: str):
        url = f"{NOTIFICATIONS_URL}{notification_id}/read/"
        return self._post_action(url, {}, "Notification marked as read.")

    @rx.event
    def mark_all_read(self):
        return self._post_action(
            f"{NOTIFICATIONS_URL}read_all/",
            {},
            "Unread notifications marked as read.",
        )

    @rx.event
    def send_notification(self):
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const recipient = document.getElementById('notification-recipient').value;
                const title = document.getElementById('notification-title').value.trim();
                const body = document.getElementById('notification-body').value.trim();
                const dedupeKey = document.getElementById('notification-dedupe-key').value.trim();
                if (!recipient || !title || !body) {{
                    return JSON.stringify({{ status: 'error', message: 'Select a recipient and enter a title and message.' }});
                }}
                if (!window.confirm('Send this persistent in-app notification to the selected user?')) {{
                    return JSON.stringify({{ status: 'cancelled' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) throw new Error('Could not obtain a CSRF token.');
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(NOTIFICATIONS_URL + 'create/')}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                    body: JSON.stringify({{
                        recipient: Number(recipient.split(' - ')[0]),
                        title,
                        body,
                        data: {{}},
                        dedupe_key: dedupeKey
                    }})
                }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) {{
                    const detail = data.detail;
                    const messages = detail && typeof detail === 'object'
                        ? Object.values(detail).flat(Infinity)
                        : Object.values(data).flat(Infinity);
                    throw new Error((typeof detail === 'string' && detail) ||
                        (messages.length ? String(messages[0]) : 'Notification send failed.'));
                }}
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message || 'Notification send failed.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=NotificationState.handle_mutation_result)

    def _post_action(self, url: str, payload: dict, success_message: str):
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                if ({json.dumps(url)}.includes('/read_all/') &&
                    !window.confirm('Mark all notifications as read?')) {{
                    return JSON.stringify({{ status: 'cancelled' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) throw new Error('Could not obtain a CSRF token.');
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(url)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                    body: JSON.stringify({json.dumps(payload)})
                }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) throw new Error(data.detail || 'Notification update failed.');
                return JSON.stringify({{
                    status: 'ok',
                    message: {json.dumps(success_message)}
                }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message || 'Notification update failed.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=NotificationState.handle_mutation_result)

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The notification operation response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The notification operation failed.")
            return
        self.success = data.get("message", "Notification sent.")
        self.error = ""
        return NotificationState.load_page(self.page_key, self.page_number)
