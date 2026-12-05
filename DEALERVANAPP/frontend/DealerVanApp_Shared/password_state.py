import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL


class PasswordChangeState(rx.State):
    loading: bool = False
    error: str = ""
    success: str = ""

    @rx.event
    def change_password(self):
        self.loading = True
        self.error = ""
        self.success = ""
        script = f"""
        (async () => {{
            const currentPassword = document.getElementById('password-current');
            const newPassword = document.getElementById('password-new');
            const confirmation = document.getElementById('password-confirmation');
            try {{
                if (!currentPassword?.value || !newPassword?.value || !confirmation?.value) {{
                    return JSON.stringify({{ status: 'error', message: 'Complete every password field.' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) return JSON.stringify({{ status: 'error', message: 'Could not obtain a CSRF token.' }});
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(API_BASE + "/api/v1/accounts/password/change/")}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                    body: JSON.stringify({{
                        current_password: currentPassword.value,
                        new_password: newPassword.value,
                        confirmation: confirmation.value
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
                            'Password change failed (HTTP ' + response.status + ').')
                    }});
                }}
                return JSON.stringify({{ status: 'ok', message: data.detail || 'Password changed.' }});
            }} catch (error) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Could not reach the Django API. Check the backend and CORS configuration.'
                }});
            }} finally {{
                if (currentPassword) currentPassword.value = '';
                if (newPassword) newPassword.value = '';
                if (confirmation) confirmation.value = '';
            }}
        }})()
        """
        return rx.call_script(script, callback=PasswordChangeState.handle_result)

    @rx.event
    def handle_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The password change response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Password change failed.")
            return
        self.error = ""
        self.success = data.get("message", "Password changed.")
