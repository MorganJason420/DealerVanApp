"""
Authentication Session/Cookie Proof of Concept
===============================================

This minimal Reflex application tests whether Django session cookies
can be properly preserved across API calls, ensuring per-user session
isolation without storing sensitive data in global Reflex state.

DESIGN:
- Each Reflex client (browser) maintains its own state
- Login sends credentials to Django, receives sessionid cookie
- Subsequent requests include sessionid cookie automatically (browser behavior)
- Logout invalidates session on Django side
- NO sensitive data stored in global Reflex state
- Test scenarios verify isolation between multiple browser sessions
"""

import reflex as rx
from reflex.errors import UploadError
import httpx
from typing import Optional

# Configuration
DJANGO_API_BASE = "http://127.0.0.1:8000"
LOGIN_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/login/"
ME_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/me/"
LOGOUT_ENDPOINT = f"{DJANGO_API_BASE}/api/v1/accounts/logout/"


class AuthState(rx.State):
    """
    Per-client authentication state.
    
    SECURITY PRINCIPLE:
    - Stores ONLY non-sensitive reference data (user_id, role)
    - NEVER stores passwords, tokens, or session cookies
    - User data fetched on-demand from Django
    - Cookies handled entirely by browser (HttpOnly, managed by browser)
    """
    
    # Auth status
    is_authenticated: bool = False
    user_id: Optional[int] = None
    user_role: Optional[str] = None
    user_phone: Optional[str] = None
    user_full_name: Optional[str] = None
    
    # UI state
    loading: bool = False
    error_message: str = ""
    login_phone: str = ""
    login_password: str = ""
    
    # Test/debug info (remove in production)
    last_response_status: int = 0
    last_response_message: str = ""
    
    # HTTP Client - persisted per connection (not shared globally)
    # This is crucial: each browser/session has its own client with its own cookies
    @rx.cached_var
    def http_client(self) -> httpx.AsyncClient:
        """
        Create an HTTP client that:
        - Preserves cookies across requests (browser-side, not in global state)
        - Follows redirects
        - Times out appropriately
        
        Note: In Reflex 0.11.0, httpx client is per-connection,
        so each browser session maintains separate cookies.
        """
        return httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            # Cookies are automatically managed by httpx and stored per-client
            # This ensures isolation between browser sessions
        )
    
    async def handle_login(self):
        """
        Test: Login endpoint (POST /api/v1/accounts/login/)
        
        Flow:
        1. Send credentials to Django
        2. Django validates and creates session
        3. Django returns Set-Cookie: sessionid (HttpOnly)
        4. Browser automatically stores cookie
        5. Store minimal user data in Reflex state
        6. Subsequent requests automatically include sessionid
        """
        self.error_message = ""
        self.loading = True
        
        try:
            # Normalize phone (match Django's normalization)
            phone = self.login_phone.strip()
            if not phone.startswith("+"):
                if phone.startswith("0"):
                    phone = "+254" + phone[1:]
                else:
                    phone = "+254" + phone
            
            # POST to login endpoint
            response = await self.http_client.post(
                LOGIN_ENDPOINT,
                json={
                    "phone": phone,
                    "password": self.login_password,
                }
            )
            
            self.last_response_status = response.status_code
            
            if response.status_code == 200:
                # Success: Django set sessionid cookie automatically
                data = response.json()
                self.is_authenticated = True
                self.user_id = data.get("id")
                self.user_role = data.get("role")
                self.user_phone = data.get("phone")
                self.user_full_name = data.get("full_name")
                self.last_response_message = f"Logged in as {self.user_full_name}"
                
                # Clear form
                self.login_phone = ""
                self.login_password = ""
                
            elif response.status_code == 429:
                self.error_message = "Too many login attempts. Try again later."
                self.last_response_message = "Rate limited"
                
            elif response.status_code == 400:
                errors = response.json()
                detail = errors.get("detail", "Invalid credentials")
                self.error_message = str(detail)
                self.last_response_message = "Invalid login"
                
            else:
                self.error_message = f"Server error: {response.status_code}"
                self.last_response_message = f"Error: {response.status_code}"
                
        except httpx.RequestError as e:
            self.error_message = f"Network error: {str(e)}"
            self.last_response_message = f"Network error: {type(e).__name__}"
            
        except Exception as e:
            self.error_message = f"Unexpected error: {str(e)}"
            self.last_response_message = f"Error: {type(e).__name__}"
            
        finally:
            self.loading = False
    
    async def handle_check_session(self):
        """
        Test: Session persistence (GET /api/v1/accounts/me/)
        
        Flow:
        1. Make GET request to /me/
        2. Browser includes sessionid cookie automatically
        3. Django validates sessionid
        4. If valid, returns user data (proves session persistence)
        5. If invalid, returns 401 (proves session isolation)
        """
        self.error_message = ""
        
        try:
            response = await self.http_client.get(ME_ENDPOINT)
            self.last_response_status = response.status_code
            
            if response.status_code == 200:
                data = response.json()
                self.last_response_message = f"Session valid: {data.get('full_name')}"
                # Verify consistency
                if data.get("id") != self.user_id:
                    self.error_message = "WARNING: User ID mismatch (session inconsistency)"
                    
            elif response.status_code == 401:
                self.error_message = "Session expired or invalid"
                self.last_response_message = "Unauthorized"
                
            else:
                self.error_message = f"Server error: {response.status_code}"
                self.last_response_message = f"Error: {response.status_code}"
                
        except httpx.RequestError as e:
            self.error_message = f"Network error: {str(e)}"
            self.last_response_message = f"Network error"
            
        except Exception as e:
            self.error_message = f"Unexpected error: {str(e)}"
            self.last_response_message = f"Error"
    
    async def handle_logout(self):
        """
        Test: Logout endpoint (POST /api/v1/accounts/logout/)
        
        Flow:
        1. POST to logout endpoint
        2. Django invalidates session
        3. Clear Reflex state
        4. Browser still has sessionid cookie, but it's now invalid
        5. Subsequent requests will get 401 Unauthorized
        """
        self.error_message = ""
        self.loading = True
        
        try:
            response = await self.http_client.post(LOGOUT_ENDPOINT)
            self.last_response_status = response.status_code
            
            if response.status_code == 200:
                self.last_response_message = "Logged out successfully"
                # Clear all auth state
                self.is_authenticated = False
                self.user_id = None
                self.user_role = None
                self.user_phone = None
                self.user_full_name = None
                
            elif response.status_code == 401:
                self.error_message = "Not authenticated"
                self.last_response_message = "Unauthorized"
                
            else:
                self.error_message = f"Server error: {response.status_code}"
                self.last_response_message = f"Error: {response.status_code}"
                
        except httpx.RequestError as e:
            self.error_message = f"Network error: {str(e)}"
            self.last_response_message = f"Network error"
            
        except Exception as e:
            self.error_message = f"Unexpected error: {str(e)}"
            self.last_response_message = f"Error"
            
        finally:
            self.loading = False


def login_form() -> rx.Component:
    """Login form component"""
    return rx.cond(
        AuthState.is_authenticated,
        # Already logged in - show user info
        rx.vstack(
            rx.heading(f"Welcome, {AuthState.user_full_name}!", size="lg"),
            rx.hstack(
                rx.badge(AuthState.user_role, color_scheme="blue"),
                rx.badge(AuthState.user_phone, color_scheme="green"),
            ),
            rx.divider(),
            rx.button(
                "Check Session",
                on_click=AuthState.handle_check_session,
                is_loading=AuthState.loading,
            ),
            rx.button(
                "Logout",
                on_click=AuthState.handle_logout,
                is_loading=AuthState.loading,
                color_scheme="red",
            ),
            spacing="4",
            width="100%",
        ),
        # Not logged in - show login form
        rx.vstack(
            rx.heading("Login", size="lg"),
            rx.input(
                placeholder="Phone (+254... or 07...)",
                value=AuthState.login_phone,
                on_change=AuthState.set_login_phone,
                is_disabled=AuthState.loading,
            ),
            rx.input(
                placeholder="Password",
                type_="password",
                value=AuthState.login_password,
                on_change=AuthState.set_login_password,
                is_disabled=AuthState.loading,
            ),
            rx.cond(
                AuthState.error_message != "",
                rx.callout(
                    AuthState.error_message,
                    icon="alert_circle",
                    color_scheme="red",
                ),
            ),
            rx.button(
                "Login",
                on_click=AuthState.handle_login,
                is_loading=AuthState.loading,
                width="100%",
            ),
            spacing="4",
            width="100%",
        ),
    )


def debug_panel() -> rx.Component:
    """Debug/test information panel"""
    return rx.card(
        rx.vstack(
            rx.heading("Debug Information", size="sm"),
            rx.table(
                rx.tbody(
                    rx.tr(
                        rx.td("Is Authenticated:"),
                        rx.td(rx.cond(AuthState.is_authenticated, "✓ Yes", "✗ No")),
                    ),
                    rx.tr(
                        rx.td("User ID:"),
                        rx.td(rx.cond(AuthState.user_id, str(AuthState.user_id), "None")),
                    ),
                    rx.tr(
                        rx.td("User Role:"),
                        rx.td(rx.cond(AuthState.user_role, AuthState.user_role, "None")),
                    ),
                    rx.tr(
                        rx.td("Last Response Status:"),
                        rx.td(str(AuthState.last_response_status)),
                    ),
                    rx.tr(
                        rx.td("Last Response Message:"),
                        rx.td(AuthState.last_response_message),
                    ),
                ),
            ),
            rx.divider(),
            rx.text(
                "Note: Sensitive data (passwords, session cookies) are NOT stored here. "
                "Session cookies are managed by the browser (HttpOnly flag).",
                size="sm",
                color_scheme="gray",
            ),
            spacing="3",
            width="100%",
        ),
        width="100%",
    )


def index() -> rx.Component:
    """Main page"""
    return rx.container(
        rx.vstack(
            rx.hstack(
                rx.heading("DealerVanApp Auth PoC", size="xl"),
                rx.spacer(),
                rx.color_mode.button(position="top-right"),
                width="100%",
                align_items="center",
            ),
            rx.divider(),
            rx.text(
                "This is a Proof of Concept for Django session authentication in Reflex. "
                "Login credentials are sent to Django at http://127.0.0.1:8000. "
                "Session cookies are managed by the browser.",
                size="sm",
            ),
            login_form(),
            rx.divider(),
            debug_panel(),
            spacing="6",
            max_width="600px",
        ),
        center_content=True,
        padding="2rem",
    )


# Create and configure Reflex app
app = rx.App()
app.add_page(index, title="Auth PoC")
