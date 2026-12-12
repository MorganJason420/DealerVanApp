import reflex as rx

from .auth_test import render_auth_test
from .portal_pages import login_page, protected_portal_page
from .portal_state import PAGE_SPECS, PortalState
from .reset_password import ResetPasswordState, reset_password_page

FONT_STYLESHEET = (
    "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap"
)

app = rx.App(stylesheets=[FONT_STYLESHEET, "/dealer-van.css"])
app.add_page(login_page, route="/", title="Sign in · DealerVanApp", on_load=PortalState.check_root)
app.add_page(
    reset_password_page,
    route="/reset-password",
    title="Reset password · DealerVanApp",
    on_load=ResetPasswordState.verify_link,
)
app.add_page(render_auth_test, route="/auth-test", title="Django Auth Test")

for page_key, spec in PAGE_SPECS.items():
    app.add_page(
        lambda page_key=page_key: protected_portal_page(page_key),
        route=spec["route"],
        title=f"{spec['title']} · DealerVanApp",
        on_load=PortalState.check_portal_session(page_key),
    )
