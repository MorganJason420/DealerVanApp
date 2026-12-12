"""Users and Pending approvals pages: directory, profile, and account actions."""

import reflex as rx

from .portal_state import ROLE_FILTER_OPTIONS, STATUS_FILTER_OPTIONS, PortalState

USER_GRID = (
    "minmax(230px, 2.2fr) minmax(130px, 1fr) minmax(110px, .8fr) "
    "minmax(170px, 1.4fr) minmax(110px, .8fr) 150px"
)


# ----- Small pieces -------------------------------------------------------------


def _status_badge(status: rx.Var, label: rx.Var) -> rx.Component:
    return rx.box(
        rx.box(class_name="status-dot"),
        rx.text(label),
        class_name="status-badge status-" + status,
    )


def _avatar(initials: rx.Var, size: str = "") -> rx.Component:
    return rx.box(rx.text(initials), class_name="user-avatar " + size)


def _menu_item(icon: str, label: str, on_click, danger: bool = False) -> rx.Component:
    return rx.menu.item(
        rx.hstack(rx.icon(icon, size=15), rx.text(label), spacing="2", align="center"),
        on_click=on_click,
        color="tomato" if danger else None,
        class_name="user-menu-item",
    )


def _action(user: rx.Var, action: str):
    return PortalState.open_user_action(user["id"], user["full_name"], user["role_label"], action)


def _status_menu_items(user: rx.Var) -> rx.Component:
    return rx.match(
        user["status"],
        (
            "PENDING",
            rx.fragment(
                _menu_item("user-check", "Approve", _action(user, "approve")),
                _menu_item("user-x", "Reject", _action(user, "reject")),
            ),
        ),
        (
            "ACTIVE",
            rx.fragment(
                _menu_item("pause", "Suspend", _action(user, "suspend")),
                _menu_item("user-minus", "Deactivate", _action(user, "deactivate")),
            ),
        ),
        _menu_item("rotate-ccw", "Reactivate", _action(user, "reactivate")),
    )


def _user_menu(user: rx.Var) -> rx.Component:
    return rx.menu.root(
        rx.menu.trigger(
            rx.button(
                rx.icon("ellipsis", size=17),
                class_name="icon-button",
                aria_label="More actions",
            ),
        ),
        rx.menu.content(
            _menu_item("user-round", "View profile", PortalState.open_user_profile(user["id"])),
            rx.menu.separator(),
            _status_menu_items(user),
            rx.menu.separator(),
            _menu_item(
                "key-round",
                "Send password reset link",
                PortalState.create_reset_link(user["id"], user["full_name"]),
            ),
            rx.cond(
                (user["status"] == "ACTIVE") & (user["role"] != "ADMINISTRATOR"),
                _menu_item("log-in", "Log in as user", _action(user, "impersonate")),
            ),
            rx.menu.separator(),
            _menu_item("trash-2", "Delete user", _action(user, "delete"), danger=True),
            align="end",
            class_name="user-menu",
        ),
    )


def _row_actions(user: rx.Var, approvals_only: bool) -> rx.Component:
    if approvals_only:
        actions = rx.hstack(
            rx.button("Approve", on_click=_action(user, "approve"), class_name="primary-button small-button"),
            rx.button("Reject", on_click=_action(user, "reject"), class_name="secondary-button small-button"),
            spacing="2",
            align="center",
        )
    else:
        actions = rx.hstack(
            rx.button(
                "View",
                on_click=PortalState.open_user_profile(user["id"]),
                class_name="secondary-button small-button",
            ),
            _user_menu(user),
            spacing="2",
            align="center",
        )
    return rx.cond(
        user["id"] == PortalState.admin_current_user_id,
        rx.hstack(
            rx.text("You", class_name="you-chip"),
            rx.button(
                "View",
                on_click=PortalState.open_user_profile(user["id"]),
                class_name="secondary-button small-button",
            ),
            spacing="2",
            align="center",
        ),
        actions,
    )


def _user_row(user: rx.Var, approvals_only: bool) -> rx.Component:
    return rx.grid(
        rx.hstack(
            _avatar(user["initials"]),
            rx.vstack(
                rx.text(user["full_name"], class_name="user-cell-name"),
                rx.text(user["phone"], class_name="user-cell-sub"),
                spacing="0",
                align="start",
                min_width="0",
            ),
            spacing="3",
            align="center",
            min_width="0",
        ),
        rx.text(user["role_label"], class_name="table-cell uc-hide"),
        _status_badge(user["status"], user["status_label"]),
        rx.text(
            user["assignment"],
            class_name=rx.cond(
                user["assignment"] == "Not assigned",
                "table-cell muted-cell uc-hide",
                "table-cell uc-hide",
            ),
        ),
        rx.text(user["joined"], class_name="table-cell uc-hide"),
        rx.box(_row_actions(user, approvals_only), class_name="row-actions"),
        grid_template_columns=USER_GRID,
        align_items="center",
        class_name="table-row user-row",
    )


def _field(label: str, control: rx.Component, hint: str = "") -> rx.Component:
    return rx.vstack(
        rx.text(label, class_name="field-label"),
        control,
        rx.text(hint, class_name="field-hint") if hint else rx.fragment(),
        spacing="1",
        align="stretch",
        width="100%",
    )


# ----- Dialogs ------------------------------------------------------------------


def _create_user_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Add a user", class_name="dialog-title"),
            rx.dialog.description(
                "The account starts as Pending. Approve it before they can sign in.",
                class_name="dialog-text",
            ),
            rx.grid(
                _field("Full name", rx.input(id="admin-user-full-name", placeholder="e.g. Jane Wanjiku", class_name="login-input")),
                _field(
                    "Phone number",
                    rx.input(id="admin-user-phone", placeholder="+2547XXXXXXXX", type="tel", class_name="login-input"),
                ),
                _field(
                    "Role",
                    rx.select(
                        ROLE_FILTER_OPTIONS[1:],
                        value=PortalState.admin_create_role,
                        on_change=PortalState.set_admin_create_role,
                    ),
                ),
                _field(
                    "Reason",
                    rx.input(id="admin-user-create-reason", placeholder="Optional", class_name="login-input"),
                ),
                _field(
                    "Temporary password",
                    rx.input(
                        id="admin-user-password",
                        type="password",
                        auto_complete="new-password",
                        class_name="login-input",
                    ),
                    "8+ characters (12+ for Administrators)",
                ),
                _field(
                    "Confirm password",
                    rx.input(
                        id="admin-user-password-confirmation",
                        type="password",
                        auto_complete="new-password",
                        class_name="login-input",
                    ),
                ),
                columns="2",
                spacing="4",
                class_name="dialog-form-grid",
            ),
            rx.cond(
                PortalState.admin_user_error != "",
                rx.box(
                    rx.icon("circle-alert", size=17),
                    rx.text(PortalState.admin_user_error),
                    class_name="dialog-error",
                ),
            ),
            rx.hstack(
                rx.dialog.close(rx.button("Cancel", class_name="secondary-button")),
                rx.button(
                    rx.cond(PortalState.admin_user_loading, "Adding…", "Add user"),
                    on_click=PortalState.create_admin_user,
                    is_disabled=PortalState.admin_user_loading,
                    class_name="primary-button",
                ),
                justify="end",
                spacing="2",
                class_name="dialog-actions",
            ),
            class_name="app-dialog",
            max_width="620px",
        ),
        open=PortalState.create_user_open,
        on_open_change=PortalState.set_create_user_open,
    )


def _confirm_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(PortalState.user_dialog_title, class_name="dialog-title"),
            rx.alert_dialog.description(PortalState.user_dialog_text, class_name="dialog-text"),
            rx.cond(
                PortalState.user_dialog_kind != "impersonate",
                _field(
                    "Reason (shown in account history)",
                    rx.input(id="user-action-reason", placeholder="Optional", class_name="login-input"),
                ),
                _field(
                    "Reason (recorded in the audit log)",
                    rx.input(
                        id="user-action-reason",
                        placeholder="e.g. Checking a reported problem",
                        class_name="login-input",
                    ),
                ),
            ),
            rx.cond(
                PortalState.user_dialog_error != "",
                rx.box(
                    rx.icon("circle-alert", size=17),
                    rx.text(PortalState.user_dialog_error),
                    class_name="dialog-error",
                ),
            ),
            rx.hstack(
                rx.cond(
                    (PortalState.user_dialog_kind == "delete") & (PortalState.user_dialog_error != ""),
                    rx.button(
                        "Deactivate instead",
                        on_click=PortalState.deactivate_instead,
                        class_name="secondary-button",
                    ),
                ),
                rx.spacer(),
                rx.alert_dialog.cancel(
                    rx.button(
                        "Cancel",
                        is_disabled=PortalState.user_dialog_busy,
                        class_name="secondary-button",
                    )
                ),
                rx.button(
                    rx.cond(PortalState.user_dialog_busy, "Working…", PortalState.user_dialog_confirm),
                    on_click=PortalState.confirm_user_action,
                    is_disabled=PortalState.user_dialog_busy,
                    class_name=rx.cond(
                        PortalState.user_dialog_danger, "danger-button", "primary-button"
                    ),
                ),
                justify="end",
                spacing="2",
                class_name="dialog-actions",
            ),
            class_name="app-dialog",
            max_width="480px",
        ),
        open=PortalState.user_dialog_kind != "",
        on_open_change=PortalState.set_user_dialog_open,
    )


def _reset_link_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Password reset link", class_name="dialog-title"),
            rx.dialog.description(
                "Send this link to ",
                PortalState.reset_link_name,
                " privately. They open it, choose a new password and sign in.",
                class_name="dialog-text",
            ),
            rx.cond(
                PortalState.reset_link_loading,
                rx.hstack(
                    rx.spinner(size="2"),
                    rx.text("Creating a secure link…", class_name="dialog-text"),
                    align="center",
                    spacing="2",
                    padding_y="12px",
                ),
                rx.cond(
                    PortalState.reset_link_error != "",
                    rx.box(
                        rx.icon("circle-alert", size=17),
                        rx.text(PortalState.reset_link_error),
                        class_name="dialog-error",
                    ),
                    rx.vstack(
                        rx.hstack(
                            rx.input(
                                value=PortalState.reset_link_url,
                                read_only=True,
                                class_name="login-input reset-link-input",
                            ),
                            rx.button(
                                rx.icon("copy", size=15),
                                "Copy",
                                on_click=PortalState.copy_reset_link,
                                class_name="primary-button",
                            ),
                            spacing="2",
                            width="100%",
                            align="center",
                        ),
                        rx.hstack(
                            rx.link(
                                rx.button(
                                    rx.icon("message-circle", size=15),
                                    "Send on WhatsApp",
                                    class_name="secondary-button",
                                ),
                                href=PortalState.reset_link_whatsapp,
                                is_external=True,
                            ),
                            rx.link(
                                rx.button(
                                    rx.icon("message-square-text", size=15),
                                    "Send as SMS",
                                    class_name="secondary-button",
                                ),
                                href=PortalState.reset_link_sms,
                            ),
                            spacing="2",
                            wrap="wrap",
                        ),
                        rx.hstack(
                            rx.icon("clock", size=14),
                            rx.text(
                                "Works once and expires in ",
                                PortalState.reset_link_hours,
                                " hours. Creating a new link doesn't cancel this one until it is used.",
                            ),
                            spacing="2",
                            align="center",
                            class_name="field-hint",
                        ),
                        spacing="3",
                        align="stretch",
                        width="100%",
                    ),
                ),
            ),
            rx.hstack(
                rx.dialog.close(rx.button("Done", class_name="secondary-button")),
                justify="end",
                class_name="dialog-actions",
            ),
            class_name="app-dialog",
            max_width="560px",
        ),
        open=PortalState.reset_link_open,
        on_open_change=PortalState.set_reset_link_open,
    )


# ----- Profile ------------------------------------------------------------------


def _detail(label: str, value) -> rx.Component:
    return rx.vstack(
        rx.text(label, class_name="field-label"),
        rx.text(value, class_name="profile-value"),
        spacing="1",
        align="start",
    )


def _history_item(event: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.box(class_name="timeline-dot"),
        rx.vstack(
            rx.hstack(
                rx.text(event["action"], class_name="timeline-title"),
                rx.cond(event["change"] != "", rx.text(event["change"], class_name="timeline-change")),
                spacing="2",
                align="center",
                wrap="wrap",
            ),
            rx.text(event["actor"], " · ", event["when"], class_name="timeline-meta"),
            rx.cond(event["reason"] != "", rx.text("“", event["reason"], "”", class_name="timeline-reason")),
            spacing="1",
            align="start",
        ),
        spacing="3",
        align="start",
        class_name="timeline-item",
    )


def _temporary_password_section() -> rx.Component:
    return rx.el.details(
        rx.el.summary("Set a temporary password instead", class_name="details-summary"),
        rx.vstack(
            rx.text(
                "Only if you can't send a link. Verify who you're talking to first and share "
                "the password privately. Ask them to change it after signing in.",
                class_name="field-hint",
            ),
            rx.grid(
                rx.input(
                    id="admin-reset-password",
                    placeholder="Temporary password",
                    type="password",
                    auto_complete="new-password",
                    class_name="login-input",
                ),
                rx.input(
                    id="admin-reset-password-confirmation",
                    placeholder="Confirm password",
                    type="password",
                    auto_complete="new-password",
                    class_name="login-input",
                ),
                columns="2",
                spacing="3",
                width="100%",
            ),
            rx.input(id="admin-reset-password-reason", placeholder="Reason (required)", class_name="login-input"),
            rx.cond(
                PortalState.admin_password_reset_error != "",
                rx.box(
                    rx.icon("circle-alert", size=17),
                    rx.text(PortalState.admin_password_reset_error),
                    class_name="dialog-error",
                ),
            ),
            rx.cond(
                PortalState.admin_user_profile_success != "",
                rx.box(
                    rx.icon("circle-check", size=17),
                    rx.text(PortalState.admin_user_profile_success),
                    class_name="dialog-success",
                ),
            ),
            rx.button(
                "Set temporary password",
                on_click=PortalState.reset_selected_user_password,
                is_disabled=PortalState.admin_user_profile_loading,
                class_name="secondary-button",
            ),
            spacing="3",
            align="stretch",
            padding_top="10px",
        ),
        class_name="details-block",
    )


def _profile_actions() -> rx.Component:
    user = PortalState.admin_selected_user
    return rx.hstack(
        rx.button(
            rx.icon("key-round", size=15),
            "Send reset link",
            on_click=PortalState.create_reset_link(user["id"], user["full_name"]),
            class_name="secondary-button",
        ),
        rx.cond(
            (user["status"] == "ACTIVE") & (user["role"] != "ADMINISTRATOR"),
            rx.button(
                rx.icon("log-in", size=15),
                "Log in as user",
                on_click=_action(user, "impersonate"),
                class_name="secondary-button",
            ),
        ),
        rx.match(
            user["status"],
            (
                "PENDING",
                rx.fragment(
                    rx.button("Approve", on_click=_action(user, "approve"), class_name="primary-button"),
                    rx.button("Reject", on_click=_action(user, "reject"), class_name="secondary-button"),
                ),
            ),
            (
                "ACTIVE",
                rx.fragment(
                    rx.button("Suspend", on_click=_action(user, "suspend"), class_name="secondary-button"),
                    rx.button("Deactivate", on_click=_action(user, "deactivate"), class_name="secondary-button"),
                ),
            ),
            rx.button("Reactivate", on_click=_action(user, "reactivate"), class_name="secondary-button"),
        ),
        rx.spacer(),
        rx.button(
            rx.icon("trash-2", size=15),
            "Delete",
            on_click=_action(user, "delete"),
            class_name="danger-ghost-button",
        ),
        spacing="2",
        wrap="wrap",
        width="100%",
        class_name="profile-actions",
    )


def _profile_dialog() -> rx.Component:
    user = PortalState.admin_selected_user
    is_self = PortalState.admin_selected_user_id == PortalState.admin_current_user_id
    body = rx.vstack(
        rx.hstack(
            _avatar(user["initials"], "user-avatar-lg"),
            rx.vstack(
                rx.dialog.title(user["full_name"], class_name="dialog-title profile-title"),
                rx.hstack(
                    rx.text(user["role_label"], class_name="profile-role"),
                    _status_badge(user["status"], user["status_label"]),
                    spacing="2",
                    align="center",
                ),
                spacing="1",
                align="start",
            ),
            spacing="3",
            align="center",
        ),
        rx.cond(
            is_self,
            rx.box(
                rx.icon("info", size=16),
                rx.text("This is your account. Use Change password to update your own password."),
                class_name="dialog-note",
            ),
            _profile_actions(),
        ),
        rx.grid(
            _detail("Phone", user["phone"]),
            _detail("Outlet", user["outlet"]),
            _detail("County", user["county"]),
            _detail("Joined", user["created_at"]),
            _detail("Last updated", user["updated_at"]),
            columns=rx.breakpoints(initial="2", sm="3"),
            spacing="4",
            class_name="profile-details",
        ),
        rx.text("Account history", class_name="profile-section-title"),
        rx.cond(
            PortalState.admin_user_history.length() == 0,
            rx.text("Nothing recorded yet.", class_name="field-hint"),
            rx.vstack(
                rx.foreach(PortalState.admin_user_history, _history_item),
                spacing="0",
                align="stretch",
                class_name="timeline",
            ),
        ),
        rx.cond(~is_self, _temporary_password_section()),
        spacing="4",
        align="stretch",
    )
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.close(
                rx.button(rx.icon("x", size=18), class_name="icon-button dialog-close", aria_label="Close"),
            ),
            rx.cond(
                PortalState.admin_user_profile_error != "",
                rx.vstack(
                    rx.dialog.title("Couldn't load this user", class_name="dialog-title"),
                    rx.box(
                        rx.icon("circle-alert", size=17),
                        rx.text(PortalState.admin_user_profile_error),
                        class_name="dialog-error",
                    ),
                    spacing="3",
                    align="stretch",
                ),
                rx.cond(
                    PortalState.admin_selected_user.contains("initials"),
                    body,
                    rx.vstack(
                        rx.dialog.title("Loading profile…", class_name="dialog-title"),
                        rx.box(class_name="loading-line"),
                        rx.box(class_name="loading-line short"),
                        spacing="3",
                        align="stretch",
                    ),
                ),
            ),
            class_name="app-dialog profile-dialog",
            max_width="720px",
        ),
        open=PortalState.user_profile_open,
        on_open_change=PortalState.set_user_profile_open,
    )


# ----- Page ---------------------------------------------------------------------


def _directory_body(approvals_only: bool) -> rx.Component:
    return rx.cond(
        PortalState.admin_user_error != "",
        rx.box(
            rx.icon("circle-alert", size=18),
            rx.text(PortalState.admin_user_error, class_name="state-text"),
            class_name="state-panel state-error",
        ),
        rx.cond(
            PortalState.admin_user_loading & (PortalState.admin_user_rows.length() == 0),
            rx.box(rx.spinner(size="3"), rx.text("Loading users…", class_name="state-text"), class_name="state-panel"),
            rx.cond(
                PortalState.admin_user_rows.length() == 0,
                rx.box(
                    rx.icon("user-search" if not approvals_only else "inbox", size=22),
                    rx.text(
                        "Nobody is waiting for approval." if approvals_only else "No users match these filters.",
                        class_name="state-text",
                    ),
                    class_name="state-panel empty-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            rx.text("User", class_name="table-heading"),
                            rx.text("Role", class_name="table-heading"),
                            rx.text("Status", class_name="table-heading"),
                            rx.text("Outlet · County", class_name="table-heading"),
                            rx.text("Joined", class_name="table-heading"),
                            rx.text("", class_name="table-heading"),
                            grid_template_columns=USER_GRID,
                            class_name="table-header",
                        ),
                        rx.foreach(
                            PortalState.admin_user_rows,
                            lambda user: _user_row(user, approvals_only),
                        ),
                        align="stretch",
                        spacing="0",
                        class_name="table-content user-table-content",
                    ),
                    class_name="table-scroll",
                ),
            ),
        ),
    )


def admin_user_management(page_key: str) -> rx.Component:
    approvals_only = page_key == "admin-approvals"
    filters = [
        rx.box(
            rx.icon("search", size=16, class_name="search-icon"),
            rx.input(
                placeholder="Search by name or phone",
                value=PortalState.admin_user_search,
                on_change=PortalState.set_admin_user_search,
                on_key_down=PortalState.admin_user_search_key,
                class_name="search-input search-with-icon",
            ),
            class_name="search-field",
        ),
        rx.button("Search", on_click=PortalState.search_admin_users, class_name="secondary-button"),
        rx.select(
            ROLE_FILTER_OPTIONS,
            value=PortalState.admin_user_role_filter,
            on_change=PortalState.set_admin_user_role_filter,
        ),
    ]
    if not approvals_only:
        filters.append(
            rx.select(
                STATUS_FILTER_OPTIONS,
                value=PortalState.admin_user_status_filter,
                on_change=PortalState.set_admin_user_status_filter,
            )
        )
    heading_actions = (
        []
        if approvals_only
        else [
            rx.button(
                rx.icon("user-plus", size=16),
                "Add user",
                on_click=PortalState.set_create_user_open(True),
                class_name="primary-button",
            )
        ]
    )
    return rx.vstack(
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text(
                        "Waiting for approval" if approvals_only else "All users",
                        class_name="section-title",
                    ),
                    rx.text(
                        rx.cond(
                            PortalState.admin_user_loading,
                            "Loading…",
                            PortalState.admin_user_total.to_string()
                            + rx.cond(PortalState.admin_user_total == 1, " account", " accounts"),
                        ),
                        class_name="section-subtitle",
                    ),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                *heading_actions,
                align="center",
                class_name="section-heading",
            ),
            rx.hstack(*filters, align="center", spacing="2", class_name="table-toolbar user-toolbar"),
            _directory_body(approvals_only),
            rx.cond(
                (PortalState.admin_user_page > 1) | PortalState.admin_user_has_next,
                rx.hstack(
                    rx.text("Page ", PortalState.admin_user_page, class_name="pagination-label"),
                    rx.spacer(),
                    rx.button(
                        "Previous",
                        on_click=PortalState.load_admin_user_directory(
                            PortalState.admin_user_page_key, PortalState.admin_user_page - 1
                        ),
                        is_disabled=(PortalState.admin_user_page <= 1) | PortalState.admin_user_loading,
                        class_name="secondary-button",
                    ),
                    rx.button(
                        "Next",
                        on_click=PortalState.load_admin_user_directory(
                            PortalState.admin_user_page_key, PortalState.admin_user_page + 1
                        ),
                        is_disabled=(~PortalState.admin_user_has_next) | PortalState.admin_user_loading,
                        class_name="secondary-button",
                    ),
                    align="center",
                    class_name="pagination-bar",
                ),
            ),
            class_name="content-panel",
        ),
        _profile_dialog(),
        _confirm_dialog(),
        _reset_link_dialog(),
        _create_user_dialog(),
        align="stretch",
        spacing="5",
    )


def impersonation_banner() -> rx.Component:
    return rx.cond(
        PortalState.impersonator_name != "",
        rx.hstack(
            rx.icon("eye", size=17),
            rx.text(
                "You're signed in as ",
                rx.el.strong(PortalState.user_full_name),
                ". Everything you do is recorded as them.",
                class_name="impersonation-text",
            ),
            rx.spacer(),
            rx.button(
                rx.icon("log-out", size=15),
                "Return to ",
                PortalState.impersonator_name,
                on_click=PortalState.stop_impersonating,
                is_disabled=PortalState.loading,
                class_name="impersonation-button",
            ),
            align="center",
            spacing="3",
            class_name="impersonation-banner",
        ),
    )
