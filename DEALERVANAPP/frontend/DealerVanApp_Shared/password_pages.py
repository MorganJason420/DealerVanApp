import reflex as rx

from .password_state import PasswordChangeState


def password_change_page() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Change password", size="4"),
            rx.text(
                "Enter your current password and choose a new password. Passwords are sent "
                "directly to Django and are not stored in Reflex state.",
                class_name="section-subtitle",
            ),
            rx.input(
                id="password-current",
                placeholder="Current password",
                type="password",
                auto_complete="current-password",
                class_name="search-input",
            ),
            rx.input(
                id="password-new",
                placeholder="New password",
                type="password",
                auto_complete="new-password",
                class_name="search-input",
            ),
            rx.input(
                id="password-confirmation",
                placeholder="Confirm new password",
                type="password",
                auto_complete="new-password",
                class_name="search-input",
            ),
            rx.cond(
                PasswordChangeState.error != "",
                rx.box(
                    rx.icon("circle-alert", size=17),
                    rx.text(PasswordChangeState.error),
                    class_name="state-panel state-error",
                ),
            ),
            rx.cond(
                PasswordChangeState.success != "",
                rx.box(
                    rx.icon("circle-check", size=17),
                    rx.text(PasswordChangeState.success),
                    class_name="state-panel",
                ),
            ),
            rx.button(
                rx.cond(PasswordChangeState.loading, "Updating…", "Change password"),
                on_click=PasswordChangeState.change_password,
                is_disabled=PasswordChangeState.loading,
                class_name="primary-button",
            ),
            align="stretch",
            spacing="4",
        ),
        class_name="content-panel",
    )
