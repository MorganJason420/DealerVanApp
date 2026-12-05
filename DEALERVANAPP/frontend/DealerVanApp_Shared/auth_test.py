
"""
Django Session Authentication Test Page
========================================

Verifies browser-side authentication against Django using:
- Browser-side fetch() requests
- HttpOnly session cookies managed by the browser
- CSRF protection
- Per-user session isolation

SECURITY:
- Never store passwords, CSRF tokens, or session cookies in Reflex state.
- Read credentials directly from uncontrolled browser inputs.
- Execute HTTP requests in the browser using rx.call_script().
- Return only safe user display data to Python callbacks.
"""

import json
from typing import Optional

import reflex as rx

# Django API configuration
from .portal_state import API_BASE

DJANGO_API_BASE = API_BASE


CSRF_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/csrf-token/"
LOGIN_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/login/"
ME_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/me/"
LOGOUT_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/logout/"


class AuthTestState(rx.State):
    """State for the Django session authentication test page."""

    # UI state
    loading: bool = False
    error_message: str = ""
    success_message: str = ""

    # Safe authenticated-user display data
    is_authenticated: bool = False
    user_id: Optional[int] = None
    user_full_name: str = ""
    user_phone: str = ""
    user_role: str = ""
    user_status: str = ""

    # Session check result
    session_valid: bool = False

    def clear_messages(self):
        self.error_message = ""
        self.success_message = ""

    # ---------------------------------------------------------
    # REFLEX EVENT TEST
    # ---------------------------------------------------------

    def handle_callback_probe(self):
        """Test a normal Reflex event without JavaScript callbacks."""

        self.loading = False
        self.error_message = ""
        self.success_message = "NORMAL REFLEX EVENT WORKS"

    # ---------------------------------------------------------
    # LOGIN
    # ---------------------------------------------------------

    def handle_login_click(self):
        """Get CSRF token and authenticate using browser-side fetch()."""

        self.clear_messages()
        self.loading = True

        js_code = f"""
        (async () => {{
            const passwordInput = document.getElementById('auth-password');

            try {{
                // Step 1: Obtain CSRF token
                const csrfResponse = await fetch('{CSRF_ENDPOINT}', {{
                    method: 'GET',
                    credentials: 'include'
                }});

                if (!csrfResponse.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Failed to obtain CSRF token: HTTP ' + csrfResponse.status
                    }});
                }}

                const csrfData = await csrfResponse.json();

                if (!csrfData.csrfToken) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'No CSRF token in response'
                    }});
                }}

                // Step 2: Read credentials directly from browser inputs
                const phoneInput = document.getElementById('auth-phone');

                if (!phoneInput || !phoneInput.value.trim()) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Phone number is required'
                    }});
                }}

                if (!passwordInput || !passwordInput.value.trim()) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Password is required'
                    }});
                }}

                const phone = phoneInput.value;
                const password = passwordInput.value;

                // Step 3: Submit login request with CSRF protection
                const loginResponse = await fetch('{LOGIN_ENDPOINT}', {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfData.csrfToken
                    }},
                    body: JSON.stringify({{
                        phone: phone,
                        password: password
                    }})
                }});

                // Step 4: Handle unsuccessful login
                if (!loginResponse.ok) {{
                    if (
                        loginResponse.status === 400 ||
                        loginResponse.status === 401
                    ) {{
                        try {{
                            const errorData = await loginResponse.json();

                            const message =
                                errorData.detail ||
                                errorData.non_field_errors?.[0] ||
                                'Invalid credentials';

                            return JSON.stringify({{
                                status: 'error',
                                message: message
                            }});
                        }} catch (e) {{
                            return JSON.stringify({{
                                status: 'error',
                                message: 'Login failed: HTTP ' + loginResponse.status
                            }});
                        }}
                    }}

                    return JSON.stringify({{
                        status: 'error',
                        message: 'Login failed: HTTP ' + loginResponse.status
                    }});
                }}

                // Step 5: Read safe user data
                const userData = await loginResponse.json();

                return JSON.stringify({{
                    status: 'authenticated',
                    user_id: userData.id,
                    full_name: userData.full_name || '',
                    phone: userData.phone || '',
                    role: userData.role || '',
                    account_status: userData.status || ''
                }});

            }} catch (e) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Network error: ' + e.message
                }});
            }} finally {{
                // Always clear the password after the login attempt.
                if (passwordInput) {{
                    passwordInput.value = '';
                }}
            }}
        }})()
        """

        return rx.call_script(
            js_code,
            callback=AuthTestState.handle_login_response
        )

    def handle_login_response(self, response_json: str):
        """Process the safe result returned by browser-side JavaScript."""

        try:
            data = json.loads(response_json)

            if data.get("status") == "authenticated":
                self.is_authenticated = True
                self.session_valid = False

                self.user_id = data.get("user_id")
                self.user_full_name = data.get("full_name", "")
                self.user_phone = data.get("phone", "")
                self.user_role = data.get("role", "")
                self.user_status = data.get("account_status", "")

                self.success_message = (
                    f"Logged in as {self.user_full_name or 'User'}"
                )
                self.error_message = ""

            else:
                self.error_message = data.get(
                    "message",
                    "Login failed"
                )
                self.success_message = ""

        except Exception as e:
            self.error_message = (
                f"Error processing login response: {str(e)[:100]}"
            )
            self.success_message = ""

        self.loading = False

    # ---------------------------------------------------------
    # SESSION CHECK
    # ---------------------------------------------------------

    def handle_check_session_click(self):
        """Check whether the browser currently has a valid Django session."""

        self.clear_messages()
        self.loading = True

        js_code = f"""
        (async () => {{
            try {{
                const response = await fetch('{ME_ENDPOINT}', {{
                    method: 'GET',
                    credentials: 'include'
                }});

                if (
                    response.status === 401 ||
                    response.status === 403
                ) {{
                    return JSON.stringify({{
                        status: 'not_authenticated'
                    }});
                }}

                if (!response.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Session check failed: HTTP ' + response.status
                    }});
                }}

                const data = await response.json();

                if (data.id) {{
                    return JSON.stringify({{
                        status: 'valid',
                        user_id: data.id,
                        full_name: data.full_name || '',
                        phone: data.phone || '',
                        role: data.role || '',
                        account_status: data.status || ''
                    }});
                }}

                return JSON.stringify({{
                    status: 'error',
                    message: 'Invalid session data'
                }});

            }} catch (e) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Network error: ' + e.message
                }});
            }}
        }})()
        """

        return rx.call_script(
            js_code,
            callback=AuthTestState.handle_session_check_response
        )

    def handle_session_check_response(self, response_json: str):
        """Update Reflex state from the session-check result."""

        try:
            data = json.loads(response_json)

            if data.get("status") == "valid":
                self.session_valid = True
                self.is_authenticated = True

                self.user_id = data.get("user_id")
                self.user_full_name = data.get("full_name", "")
                self.user_phone = data.get("phone", "")
                self.user_role = data.get("role", "")
                self.user_status = data.get("account_status", "")

                self.success_message = (
                    f"Session valid for {self.user_full_name or 'User'}"
                )
                self.error_message = ""

            elif data.get("status") == "not_authenticated":
                self.session_valid = False
                self.is_authenticated = False

                self.user_id = None
                self.user_full_name = ""
                self.user_phone = ""
                self.user_role = ""
                self.user_status = ""

                self.error_message = "No active session"
                self.success_message = ""

            else:
                self.session_valid = False
                self.error_message = data.get(
                    "message",
                    "Session check failed"
                )
                self.success_message = ""

        except Exception as e:
            self.error_message = (
                f"Error processing session response: {str(e)[:100]}"
            )
            self.session_valid = False
            self.success_message = ""

        self.loading = False

    # ---------------------------------------------------------
    # LOGOUT
    # ---------------------------------------------------------

    def handle_logout_click(self):
        """Obtain CSRF token and log out using browser-side fetch()."""

        self.clear_messages()
        self.loading = True

        js_code = f"""
        (async () => {{
            try {{
                // Step 1: Obtain a fresh CSRF token
                const csrfResponse = await fetch('{CSRF_ENDPOINT}', {{
                    method: 'GET',
                    credentials: 'include'
                }});

                if (!csrfResponse.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Failed to obtain CSRF token: HTTP ' + csrfResponse.status
                    }});
                }}

                const csrfData = await csrfResponse.json();

                if (!csrfData.csrfToken) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'No CSRF token in response'
                    }});
                }}

                // Step 2: Submit logout request
                const logoutResponse = await fetch('{LOGOUT_ENDPOINT}', {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfData.csrfToken
                    }},
                    body: '{{}}'
                }});

                if (!logoutResponse.ok) {{
                    return JSON.stringify({{
                        status: 'error',
                        message: 'Logout failed: HTTP ' + logoutResponse.status
                    }});
                }}

                try {{
                    const logoutData = await logoutResponse.json();

                    return JSON.stringify({{
                        status: 'logged_out',
                        message: logoutData.detail || 'Logged out successfully'
                    }});

                }} catch (e) {{
                    return JSON.stringify({{
                        status: 'logged_out',
                        message: 'Logged out successfully'
                    }});
                }}

            }} catch (e) {{
                return JSON.stringify({{
                    status: 'error',
                    message: 'Logout failed: ' + e.message
                }});
            }}
        }})()
        """

        return rx.call_script(
            js_code,
            callback=AuthTestState.handle_logout_response
        )

    def handle_logout_response(self, response_json: str):
        """Clear local authentication state after successful Django logout."""

        try:
            data = json.loads(response_json)

            if data.get("status") == "logged_out":
                self.is_authenticated = False
                self.session_valid = False

                self.user_id = None
                self.user_full_name = ""
                self.user_phone = ""
                self.user_role = ""
                self.user_status = ""

                self.success_message = data.get(
                    "message",
                    "Logged out successfully"
                )
                self.error_message = ""

            else:
                self.error_message = data.get(
                    "message",
                    "Logout failed"
                )
                self.success_message = ""

        except Exception as e:
            self.error_message = (
                f"Error processing logout response: {str(e)[:100]}"
            )
            self.success_message = ""

        self.loading = False


# -------------------------------------------------------------
# PAGE LAYOUT
# -------------------------------------------------------------

def render_auth_test() -> rx.Component:
    """Render the isolated Django authentication test page."""

    return rx.container(
        rx.vstack(
            # Header
            rx.hstack(
                rx.heading("Django Session Auth Test", size="8"),
                rx.spacer(),
                rx.color_mode.button(position="static"),
                width="100%",
                align_items="center",
                padding="4",
                border_bottom="1px solid var(--gray-6)",
            ),

            # Main content
            rx.hstack(
                # Login form
                rx.vstack(
                    rx.heading("Login", size="6"),

                    rx.vstack(
                        rx.text(
                            "Phone Number",
                            font_weight="bold",
                            size="3"
                        ),
                        rx.html("""
                            <input
                                id="auth-phone"
                                type="text"
                                placeholder="+254..."
                                autocomplete="username"
                                style="
                                    padding: 8px 12px;
                                    border: 1px solid var(--gray-6);
                                    border-radius: 0.375rem;
                                    font-family: inherit;
                                    font-size: 14px;
                                    width: 100%;
                                    box-sizing: border-box;
                                "
                            />
                        """),
                        spacing="2",
                    ),

                    rx.vstack(
                        rx.text(
                            "Password",
                            font_weight="bold",
                            size="3"
                        ),
                        rx.html("""
                            <input
                                id="auth-password"
                                type="password"
                                placeholder="Password"
                                autocomplete="current-password"
                                style="
                                    padding: 8px 12px;
                                    border: 1px solid var(--gray-6);
                                    border-radius: 0.375rem;
                                    font-family: inherit;
                                    font-size: 14px;
                                    width: 100%;
                                    box-sizing: border-box;
                                "
                            />
                        """),
                        spacing="2",
                    ),

                    rx.button(
                        rx.cond(
                            AuthTestState.loading,
                            "Logging in...",
                            "Login"
                        ),
                        on_click=AuthTestState.handle_login_click,
                        width="100%",
                        is_disabled=AuthTestState.loading,
                        size="2",
                    ),

                    # TEMPORARY REFLEX EVENT TEST BUTTON
                    rx.button(
                        "Test Async Callback",
                        on_click=AuthTestState.handle_callback_probe,
                        width="100%",
                        is_disabled=AuthTestState.loading,
                        size="2",
                    ),

                    spacing="4",
                    width="100%",
                    max_width="400px",
                    padding="6",
                    border="1px solid var(--gray-6)",
                    border_radius="0.5rem",
                ),

                # Session information and actions
                rx.vstack(
                    rx.heading("Session", size="6"),

                    rx.cond(
                        AuthTestState.is_authenticated,
                        rx.card(
                            rx.vstack(
                                rx.hstack(
                                    rx.text(
                                        "Status:",
                                        font_weight="bold",
                                        width="30%"
                                    ),
                                    rx.text(
                                        rx.cond(
                                            AuthTestState.session_valid,
                                            "✓ Valid",
                                            "○ Not checked"
                                        ),
                                        color=rx.cond(
                                            AuthTestState.session_valid,
                                            "green",
                                            "gray"
                                        ),
                                    ),
                                    width="100%",
                                ),

                                rx.hstack(
                                    rx.text(
                                        "User ID:",
                                        font_weight="bold",
                                        width="30%"
                                    ),
                                    rx.text(
                                        rx.cond(
                                            AuthTestState.user_id,
                                            AuthTestState.user_id.to_string(),
                                            "—"
                                        )
                                    ),
                                    width="100%",
                                ),

                                rx.hstack(
                                    rx.text(
                                        "Name:",
                                        font_weight="bold",
                                        width="30%"
                                    ),
                                    rx.text(AuthTestState.user_full_name),
                                    width="100%",
                                ),

                                rx.hstack(
                                    rx.text(
                                        "Phone:",
                                        font_weight="bold",
                                        width="30%"
                                    ),
                                    rx.text(AuthTestState.user_phone),
                                    width="100%",
                                ),

                                rx.hstack(
                                    rx.text(
                                        "Role:",
                                        font_weight="bold",
                                        width="30%"
                                    ),
                                    rx.text(AuthTestState.user_role),
                                    width="100%",
                                ),

                                rx.hstack(
                                    rx.text(
                                        "Account:",
                                        font_weight="bold",
                                        width="30%"
                                    ),
                                    rx.text(AuthTestState.user_status),
                                    width="100%",
                                ),

                                spacing="2",
                            ),
                        ),

                        rx.text(
                            "Not authenticated. Log in above.",
                            color="gray",
                            italic=True,
                            padding="6",
                        ),
                    ),

                    rx.button(
                        rx.cond(
                            AuthTestState.loading,
                            "Checking...",
                            "Check Session"
                        ),
                        on_click=AuthTestState.handle_check_session_click,
                        width="100%",
                        is_disabled=AuthTestState.loading,
                        size="2",
                    ),

                    rx.cond(
                        AuthTestState.is_authenticated,
                        rx.button(
                            rx.cond(
                                AuthTestState.loading,
                                "Logging out...",
                                "Logout"
                            ),
                            on_click=AuthTestState.handle_logout_click,
                            width="100%",
                            is_disabled=AuthTestState.loading,
                            size="2",
                            color_scheme="red",
                        ),
                        rx.fragment(),
                    ),

                    spacing="4",
                    width="100%",
                    max_width="400px",
                    padding="6",
                    border="1px solid var(--gray-6)",
                    border_radius="0.5rem",
                ),

                spacing="8",
                width="100%",
                align_items="flex-start",
                wrap="wrap",
            ),

            # Error message
            rx.cond(
                AuthTestState.error_message != "",
                rx.card(
                    rx.text(
                        AuthTestState.error_message,
                        color="red",
                    ),
                    width="100%",
                    padding="4",
                    border="1px solid red",
                    border_radius="0.5rem",
                ),
                rx.fragment(),
            ),

            # Success message
            rx.cond(
                AuthTestState.success_message != "",
                rx.card(
                    rx.text(
                        AuthTestState.success_message,
                        color="green",
                    ),
                    width="100%",
                    padding="4",
                    border="1px solid green",
                    border_radius="0.5rem",
                ),
                rx.fragment(),
            ),

            # Footer
            rx.box(
                rx.text(
                    "This test page uses browser-side fetch() with Django "
                    "session cookies and CSRF protection. No sensitive data "
                    "is stored in Reflex state. Session cookies and CSRF "
                    "tokens are managed by the browser. Passwords are read "
                    "from the browser input and cleared after the login attempt.",
                    size="2",
                    color="gray",
                ),
                width="100%",
                padding="4",
                border_top="1px solid var(--gray-6)",
            ),

            spacing="6",
            width="100%",
            padding="8",
            min_height="100vh",
        ),
    )


def index() -> rx.Component:
    return render_auth_test()
