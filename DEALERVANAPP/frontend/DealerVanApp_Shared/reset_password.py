"""Public page for setting a new password from a reset link an Administrator shared."""

import json

import reflex as rx

from .portal_state import API_BASE

VERIFY_URL = f"{API_BASE}/api/v1/accounts/password/reset/verify/"
CONFIRM_URL = f"{API_BASE}/api/v1/accounts/password/reset/confirm/"

_POST = """
(async () => {{
    const params = new URLSearchParams(window.location.search);
    const uid = params.get('uid') || '';
    const token = params.get('token') || '';
    if (!uid || !token) return JSON.stringify({{ status: 'error', message: 'This link is incomplete. Ask an Administrator for a new one.' }});
    {collect}
    try {{
        const response = await fetch({url}, {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify(Object.assign({{ uid, token }}, extra))
        }});
        let data = {{}};
        try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
        if (!response.ok) {{
            const messages = Object.values(data).flat(Infinity).filter((item) => typeof item === 'string');
            return JSON.stringify({{
                status: 'error',
                field: response.status === 400 && !data.detail,
                message: data.detail || messages[0] || 'Something went wrong (HTTP ' + response.status + ').'
            }});
        }}
        return JSON.stringify({{ status: 'ok', data }});
    }} catch (error) {{
        return JSON.stringify({{ status: 'error', field: true, message: 'Could not reach the server. Check your connection and try again.' }});
    }} {cleanup}
}})()
"""


class ResetPasswordState(rx.State):
    stage: str = "checking"  # checking | ready | invalid | done
    first_name: str = ""
    minimum_length: int = 8
    error: str = ""
    saving: bool = False

    @rx.event
    def verify_link(self):
        self.stage = "checking"
        self.error = ""
        script = _POST.format(collect="const extra = {};", url=json.dumps(VERIFY_URL), cleanup="")
        return rx.call_script(script, callback=ResetPasswordState.handle_verify)

    @rx.event
    def handle_verify(self, result: str):
        data = json.loads(result)
        if data.get("status") != "ok":
            self.stage = "invalid"
            self.error = data.get("message", "This reset link is invalid or has expired.")
            return
        details = data.get("data") or {}
        self.first_name = details.get("first_name", "")
        self.minimum_length = int(details.get("minimum_length", 8))
        self.stage = "ready"

    @rx.event
    def save_password(self):
        self.saving = True
        self.error = ""
        collect = """
    const passwordInput = document.getElementById('reset-password');
    const confirmationInput = document.getElementById('reset-password-confirmation');
    const extra = {
        password: passwordInput ? passwordInput.value : '',
        password_confirmation: confirmationInput ? confirmationInput.value : ''
    };
    if (!extra.password || !extra.password_confirmation) {
        return JSON.stringify({ status: 'error', field: true, message: 'Enter your new password twice.' });
    }"""
        cleanup = """finally {
        if (passwordInput) passwordInput.value = '';
        if (confirmationInput) confirmationInput.value = '';
    }"""
        script = _POST.format(collect=collect, url=json.dumps(CONFIRM_URL), cleanup=cleanup)
        return rx.call_script(script, callback=ResetPasswordState.handle_save)

    @rx.event
    def handle_save(self, result: str):
        self.saving = False
        data = json.loads(result)
        if data.get("status") == "ok":
            self.stage = "done"
            return
        if data.get("field"):
            self.error = data.get("message", "Check your password and try again.")
        else:
            self.stage = "invalid"
            self.error = data.get("message", "This reset link is invalid or has expired.")


def _brand() -> rx.Component:
    return rx.hstack(
        rx.box(
            rx.image(src="/dealervan-logo.png", alt="DealerVanApp", class_name="brand-logo"),
            class_name="brand-icon",
        ),
        rx.vstack(
            rx.text("DealerVan", class_name="brand-name"),
            rx.text("OPERATIONS", class_name="brand-caption"),
            spacing="0",
            align="start",
        ),
        spacing="3",
        align="center",
        class_name="brand-block",
    )


def _message(icon: str, title: str, body, tone: str = "") -> rx.Component:
    return rx.vstack(
        rx.box(rx.icon(icon, size=22), class_name=f"reset-icon {tone}"),
        rx.text(title, class_name="login-title"),
        rx.text(body, class_name="login-subtitle"),
        rx.link(
            rx.button("Go to sign in", class_name="primary-button login-submit", width="100%"),
            href="/",
            width="100%",
        ),
        align="start",
        spacing="4",
        class_name="login-form",
    )


def reset_password_page() -> rx.Component:
    form = rx.vstack(
        rx.text(
            rx.cond(
                ResetPasswordState.first_name != "",
                "Hi " + ResetPasswordState.first_name + ", choose a new password",
                "Choose a new password",
            ),
            class_name="login-title",
        ),
        rx.text(
            "Use at least ",
            ResetPasswordState.minimum_length,
            " characters. This link works once.",
            class_name="login-subtitle",
        ),
        rx.input(
            id="reset-password",
            placeholder="New password",
            type="password",
            auto_complete="new-password",
            class_name="login-input",
        ),
        rx.input(
            id="reset-password-confirmation",
            placeholder="Confirm new password",
            type="password",
            auto_complete="new-password",
            class_name="login-input",
        ),
        rx.cond(
            ResetPasswordState.error != "",
            rx.box(
                rx.icon("circle-alert", size=17),
                rx.text(ResetPasswordState.error),
                class_name="login-error",
            ),
        ),
        rx.button(
            rx.cond(ResetPasswordState.saving, "Saving…", "Save new password"),
            on_click=ResetPasswordState.save_password,
            is_disabled=ResetPasswordState.saving,
            class_name="primary-button login-submit",
        ),
        align="stretch",
        spacing="4",
        class_name="login-form",
    )
    return rx.box(
        rx.box(
            _brand(),
            rx.match(
                ResetPasswordState.stage,
                (
                    "checking",
                    rx.hstack(
                        rx.spinner(size="3"),
                        rx.text("Checking your link…", class_name="login-subtitle"),
                        align="center",
                        spacing="3",
                        class_name="login-form",
                    ),
                ),
                ("ready", form),
                (
                    "done",
                    _message(
                        "circle-check",
                        "Password updated",
                        "You can now sign in with your new password.",
                        "reset-icon-ok",
                    ),
                ),
                _message("link-2-off", "This link can't be used", ResetPasswordState.error, "reset-icon-bad"),
            ),
            rx.text("DealerVanApp · Kenya", class_name="login-footer"),
            class_name="login-card",
        ),
        class_name="login-page",
    )
