import reflex as rx

from .document_pages import document_management_page
from .expense_pages import expense_management_page
from .fleet_pages import fleet_management_page
from .line_pages import line_management_page
from .notification_pages import notification_management_page
from .operations_pages import operations_page
from .organisation_pages import organisation_management_page
from .password_pages import password_change_page
from .portal_state import API_BASE, DASHBOARD_PAGES, PAGE_SPECS, ROLE_PREFIX, PortalState
from .report_pages import reporting_page

ADMIN_NAV = [
    ("Overview", [("Overview", "/admin", "admin-dashboard", "layout-dashboard")]),
    (
        "Organisation",
        [
            ("Users", "/admin/users", "admin-users", "users"),
            ("Pending approvals", "/admin/approvals", "admin-approvals", "user-round-check"),
            ("Counties", "/admin/counties", "admin-counties", "map-pinned"),
            ("Organisation", "/admin/organisation", "admin-organisation", "map"),
        ],
    ),
    (
        "Operations",
        [
            ("SIM inventory", "/admin/lines", "admin-lines", "card-sim"),
            ("SIM batches", "/admin/batches", "admin-batches", "layers"),
            ("Vehicles", "/admin/vehicles", "admin-vehicles", "truck"),
            ("Maintenance", "/admin/maintenance", "admin-maintenance", "wrench"),
            ("Compliance", "/admin/compliance", "admin-compliance", "shield-check"),
            ("Trips", "/admin/trips", "admin-trips", "route"),
            ("Incidents", "/admin/incidents", "admin-incidents", "triangle-alert"),
            ("Expenses", "/admin/expenses", "admin-expenses", "receipt"),
            ("Documents", "/admin/documents", "admin-documents", "files"),
            ("Notifications", "/admin/notifications", "admin-notifications", "bell"),
        ],
    ),
    (
        "Reports and accountability",
        [
            ("User report", "/admin/reports/users", "admin-report-users", "users-round"),
            ("SIM report", "/admin/reports/lines", "admin-report-lines", "chart-no-axes-column"),
            ("SIM registration report", "/admin/reports/registrations", "admin-report-registrations", "clipboard-check"),
            ("Trip report", "/admin/reports/trips", "admin-report-trips", "chart-no-axes-combined"),
            ("Expense report", "/admin/reports/expenses", "admin-report-expenses", "chart-pie"),
            ("Fleet report", "/admin/reports/fleet", "admin-report-fleet", "truck"),
            ("Maintenance report", "/admin/reports/maintenance", "admin-report-maintenance", "wrench"),
            ("Compliance report", "/admin/reports/compliance", "admin-report-compliance", "shield-check"),
            ("Incident report", "/admin/reports/incidents", "admin-report-incidents", "triangle-alert"),
            ("Organisation activity", "/admin/reports/organisation", "admin-report-organisation", "map"),
            ("Audit log", "/admin/audit", "admin-audit", "history"),
        ],
    ),
    (
        "Account",
        [
            ("Settings", "/admin/settings", "admin-settings", "settings"),
            ("Change password", "/admin/password", "admin-password", "key-round"),
        ],
    ),
]

AMBASSADOR_NAV = [
    ("My workspace", [("Overview", "/ambassador", "ambassador-dashboard", "layout-dashboard")]),
    (
        "Field operations",
        [
            ("My SIM lines", "/ambassador/lines", "ambassador-lines", "card-sim"),
            ("Register a SIM", "/ambassador/register-sim", "ambassador-registration", "scan-line"),
            ("Field activities", "/ambassador/activities", "ambassador-activities", "clipboard-list"),
            ("Daily summary", "/ambassador/summary", "ambassador-summary", "calendar-days"),
            ("Notifications", "/ambassador/notifications", "ambassador-notifications", "bell"),
        ],
    ),
    (
        "Account",
        [
            ("Settings", "/ambassador/settings", "ambassador-settings", "settings"),
            ("Change password", "/ambassador/password", "ambassador-password", "key-round"),
        ],
    ),
]

DRIVER_NAV = [
    ("My workspace", [("Overview", "/driver", "driver-dashboard", "layout-dashboard")]),
    (
        "Field operations",
        [
            ("Assigned trips", "/driver/trips", "driver-trips", "route"),
            ("Assigned vehicle", "/driver/vehicle", "driver-vehicle", "truck"),
            ("My incidents", "/driver/incidents", "driver-incidents", "triangle-alert"),
            ("Notifications", "/driver/notifications", "driver-notifications", "bell"),
        ],
    ),
    (
        "Account",
        [
            ("Settings", "/driver/settings", "driver-settings", "settings"),
            ("Change password", "/driver/password", "driver-password", "key-round"),
        ],
    ),
]

ROLE_NAV = {
    "ADMINISTRATOR": ADMIN_NAV,
    "BRAND_AMBASSADOR": AMBASSADOR_NAV,
    "DRIVER": DRIVER_NAV,
}

ROLE_LABELS = {
    "ADMINISTRATOR": "Administrator",
    "BRAND_AMBASSADOR": "Brand Ambassador",
    "DRIVER": "Driver",
}


QUICK_ACTIONS = {
    "ADMINISTRATOR": [
        ("Approve accounts", "Review new sign-ups", "/admin/approvals", "user-round-check"),
        ("Schedule a trip", "Assign a driver and vehicle", "/admin/trips", "route"),
        ("Import SIM batch", "Add lines to stock", "/admin/batches", "package-plus"),
        ("Add a vehicle", "Register a fleet vehicle", "/admin/vehicles", "truck"),
        ("Record an expense", "Fuel, airtime and more", "/admin/expenses", "receipt"),
        ("Send a notification", "Message your team", "/admin/notifications", "send"),
    ],
    "BRAND_AMBASSADOR": [
        ("Register a SIM", "Scan and register a line", "/ambassador/register-sim", "scan-line"),
        ("Log field activity", "Visits and distributions", "/ambassador/activities", "clipboard-pen"),
        ("My SIM lines", "Everything allocated to you", "/ambassador/lines", "card-sim"),
        ("Daily summary", "Today's totals", "/ambassador/summary", "calendar-days"),
    ],
    "DRIVER": [
        ("My trips", "Start, update or complete", "/driver/trips", "route"),
        ("Report an incident", "Breakdowns, accidents, damage", "/driver/incidents", "triangle-alert"),
        ("My vehicle", "Details and service status", "/driver/vehicle", "truck"),
    ],
}

DASHBOARD_PAGE_BY_ROLE = {
    "ADMINISTRATOR": "admin-dashboard",
    "BRAND_AMBASSADOR": "ambassador-dashboard",
    "DRIVER": "driver-dashboard",
}

RECORDS_TITLES = {
    "ADMINISTRATOR": ("Recent incidents", "The latest incidents reported by drivers.", "/admin/incidents"),
    "BRAND_AMBASSADOR": ("Recent SIM lines", "The latest lines allocated to you.", "/ambassador/lines"),
    "DRIVER": ("Recent trips", "Your latest assigned trips.", "/driver/trips"),
}


def _navigation(role: str, active_key: str) -> rx.Component:
    groups = []
    for group_name, links in ROLE_NAV[role]:
        group_links = []
        for label, route, key, icon in links:
            group_links.append(
                rx.link(
                    rx.hstack(
                        rx.icon(icon, size=17),
                        rx.text(label, size="2"),
                        spacing="3",
                        align="center",
                    ),
                    href=route,
                    class_name="nav-link nav-link-active" if key == active_key else "nav-link",
                )
            )
        groups.append(
            rx.vstack(
                rx.text(group_name.upper(), class_name="nav-group-label"),
                *group_links,
                class_name="nav-group",
                align="stretch",
                spacing="2",
            )
        )
    return rx.vstack(*groups, align="stretch", spacing="5", class_name="nav-groups")


def _sidebar(role: str, active_key: str) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.box(rx.image(src="/dealervan-logo.png", alt="DealerVanApp", class_name="brand-logo"), class_name="brand-icon"),
                rx.vstack(
                    rx.text("DealerVan", class_name="brand-name"),
                    rx.text("OPERATIONS", class_name="brand-caption"),
                    spacing="0",
                    align="start",
                ),
                rx.spacer(),
                rx.button(
                    rx.icon("x", size=19),
                    on_click=PortalState.toggle_sidebar,
                    class_name="sidebar-close-button",
                    aria_label="Close navigation",
                ),
                spacing="3",
                align="center",
                class_name="brand-block",
            ),
            rx.box(class_name="sidebar-divider"),
            _navigation(role, active_key),
            rx.spacer(),
            rx.box(
                rx.text("Kenya operations", class_name="sidebar-footer-title"),
                rx.text("East Africa Time · KES", class_name="sidebar-footer-copy"),
                class_name="sidebar-footer",
            ),
            align="stretch",
            class_name="sidebar-content",
        ),
        class_name=rx.cond(PortalState.sidebar_open, "app-sidebar is-open", "app-sidebar"),
    )


def _notification_item(item: rx.Var) -> rx.Component:
    unread = item["is_read"] == "false"
    return rx.box(
        rx.box(class_name=rx.cond(unread, "notif-dot", "notif-dot is-read")),
        rx.vstack(
            rx.text(item["title"], class_name="notif-title"),
            rx.text(item["body"], class_name="notif-body"),
            rx.text(item["when"], class_name="notif-time"),
            spacing="1",
            align="start",
            class_name="notif-text",
        ),
        rx.cond(
            unread,
            rx.button(
                rx.icon("check", size=15),
                on_click=PortalState.mark_notification_read(item["id"]),
                class_name="notif-read-button",
                aria_label="Mark as read",
                title="Mark as read",
            ),
        ),
        class_name=rx.cond(unread, "notif-item is-unread", "notif-item"),
    )


def _notification_bell(role: str) -> rx.Component:
    notifications_route = f"{ROLE_PREFIX[role]}/notifications"
    return rx.popover.root(
        rx.popover.trigger(
            rx.button(
                rx.icon("bell", size=19),
                rx.cond(
                    PortalState.notifications_unread > 0,
                    rx.box(
                        rx.cond(PortalState.notifications_unread > 99, "99+", PortalState.notifications_unread),
                        class_name="notif-badge",
                    ),
                ),
                class_name="icon-button notif-trigger",
                aria_label="Notifications",
            ),
        ),
        rx.popover.content(
            rx.hstack(
                rx.vstack(
                    rx.text("Notifications", class_name="menu-title"),
                    rx.text(
                        rx.cond(
                            PortalState.notifications_unread > 0,
                            rx.text.span(PortalState.notifications_unread, " unread"),
                            "You're all caught up",
                        ),
                        class_name="menu-subtitle",
                    ),
                    spacing="0",
                    align="start",
                ),
                rx.spacer(),
                rx.cond(
                    PortalState.notifications_unread > 0,
                    rx.button(
                        "Mark all as read",
                        on_click=PortalState.mark_all_notifications_read,
                        class_name="text-button",
                    ),
                ),
                align="center",
                class_name="notif-header",
            ),
            rx.cond(
                PortalState.notifications_error != "",
                rx.text(PortalState.notifications_error, class_name="notif-error"),
            ),
            rx.cond(
                PortalState.notifications.length() > 0,
                rx.box(rx.foreach(PortalState.notifications, _notification_item), class_name="notif-list"),
                rx.box(
                    rx.icon("bell-off", size=22),
                    rx.text("No notifications yet", class_name="notif-empty-text"),
                    class_name="notif-empty",
                ),
            ),
            rx.link(
                "View all notifications",
                rx.icon("arrow-right", size=15),
                href=notifications_route,
                class_name="notif-footer-link",
            ),
            class_name="notif-popover",
            side="bottom",
            align="end",
            side_offset=8,
        ),
    )


def _profile_menu(role: str) -> rx.Component:
    prefix = ROLE_PREFIX[role]
    return rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(
            rx.button(
                rx.box(PortalState.user_initials, class_name="user-avatar"),
                rx.vstack(
                    rx.text(PortalState.user_full_name, class_name="user-name"),
                    rx.text(ROLE_LABELS[role], class_name="user-role"),
                    spacing="0",
                    align="start",
                    class_name="user-meta",
                ),
                rx.icon("chevron-down", size=16, class_name="profile-chevron"),
                class_name="profile-trigger",
                aria_label="Open profile menu",
            ),
        ),
        rx.dropdown_menu.content(
            rx.box(
                rx.box(PortalState.user_initials, class_name="user-avatar user-avatar-large"),
                rx.vstack(
                    rx.text(PortalState.user_full_name, class_name="menu-title"),
                    rx.text(PortalState.user_phone, class_name="menu-subtitle"),
                    rx.text(ROLE_LABELS[role], class_name="menu-role-chip"),
                    spacing="1",
                    align="start",
                ),
                class_name="profile-menu-header",
            ),
            rx.dropdown_menu.separator(),
            rx.dropdown_menu.item(
                rx.hstack(rx.icon("settings", size=16), rx.text("Settings"), spacing="2", align="center"),
                on_select=rx.redirect(f"{prefix}/settings"),
                class_name="profile-menu-item",
            ),
            rx.dropdown_menu.item(
                rx.hstack(rx.icon("key-round", size=16), rx.text("Change password"), spacing="2", align="center"),
                on_select=rx.redirect(f"{prefix}/password"),
                class_name="profile-menu-item",
            ),
            rx.dropdown_menu.item(
                rx.hstack(rx.icon("bell", size=16), rx.text("Notifications"), spacing="2", align="center"),
                on_select=rx.redirect(f"{prefix}/notifications"),
                class_name="profile-menu-item",
            ),
            rx.dropdown_menu.separator(),
            rx.dropdown_menu.item(
                rx.hstack(rx.icon("log-out", size=16), rx.text("Sign out"), spacing="2", align="center"),
                on_select=PortalState.logout,
                disabled=PortalState.loading,
                color="red",
                class_name="profile-menu-item profile-menu-signout",
            ),
            class_name="profile-menu",
            side="bottom",
            align="end",
            side_offset=8,
        ),
    )


def _topbar(role: str) -> rx.Component:
    return rx.hstack(
        rx.button(
            rx.icon("menu", size=19),
            on_click=PortalState.toggle_sidebar,
            class_name="mobile-menu-button",
            aria_label="Toggle navigation",
        ),
        rx.vstack(
            rx.text("DEALERVAN OPERATIONS", class_name="topbar-eyebrow"),
            rx.text(ROLE_LABELS[role], class_name="topbar-role"),
            spacing="0",
            align="start",
        ),
        rx.spacer(),
        rx.hstack(
            _notification_bell(role),
            rx.box(class_name="topbar-divider"),
            _profile_menu(role),
            spacing="3",
            align="center",
            class_name="topbar-actions",
        ),
        # Refresh notifications (and dashboard figures) every minute.
        rx.moment(interval=60000, on_change=PortalState.poll_live_data, display="none"),
        class_name="app-topbar",
        align="center",
    )


def _dashboard_header(role: str) -> rx.Component:
    subtitles = {
        "ADMINISTRATOR": "Here's where things stand across the organisation.",
        "BRAND_AMBASSADOR": "Here's where your SIM lines and field work stand.",
        "DRIVER": "Here's your vehicle and trips for today.",
    }
    return rx.hstack(
        rx.vstack(
            rx.text(PortalState.today_label, class_name="dash-date"),
            rx.heading(
                PortalState.greeting_period,
                ", ",
                PortalState.first_name,
                as_="h1",
                class_name="dash-greeting",
            ),
            rx.text(subtitles[role], class_name="dash-subtitle"),
            spacing="1",
            align="start",
        ),
        rx.spacer(),
        rx.hstack(
            rx.cond(
                PortalState.dashboard_error != "",
                rx.text(rx.icon("circle-alert", size=14), "Couldn't refresh", class_name="dash-stale", title=PortalState.dashboard_error),
                rx.cond(
                    PortalState.dashboard_updated_at != "",
                    rx.text("Updated ", PortalState.dashboard_updated_at, class_name="dash-updated"),
                ),
            ),
            rx.button(
                rx.icon("refresh-cw", size=15, class_name=rx.cond(PortalState.dashboard_loading, "spin", "")),
                on_click=PortalState.load_page(DASHBOARD_PAGE_BY_ROLE[role], 1),
                is_disabled=PortalState.dashboard_loading,
                class_name="icon-button icon-button-sm",
                aria_label="Refresh dashboard",
                title="Refresh",
            ),
            spacing="2",
            align="center",
        ),
        align="end",
        class_name="dash-header",
    )


def _attention_row(item: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.box(rx.icon(item["icon"], size=18), class_name="attn-icon attn-" + item["tone"].to(str)),
        rx.vstack(
            rx.text(item["title"], class_name="attn-title"),
            rx.text(item["detail"], class_name="attn-detail"),
            spacing="0",
            align="start",
            class_name="attn-text",
        ),
        rx.link(
            item["action"],
            rx.icon("chevron-right", size=16),
            href=item["href"],
            class_name="attn-action",
        ),
        align="center",
        class_name="attn-row",
    )


def _attention_panel() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.text("Needs your attention", class_name="panel-title"),
            rx.cond(
                PortalState.attention_items.length() > 0,
                rx.text(PortalState.attention_items.length(), class_name="panel-count"),
            ),
            align="center",
            spacing="2",
            class_name="panel-head",
        ),
        rx.cond(
            PortalState.dashboard_ready,
            rx.cond(
                PortalState.attention_items.length() > 0,
                rx.box(rx.foreach(PortalState.attention_items, _attention_row), class_name="attn-list"),
                rx.hstack(
                    rx.box(rx.icon("check", size=18), class_name="attn-icon attn-good"),
                    rx.vstack(
                        rx.text("You're all caught up", class_name="attn-title"),
                        rx.text("Nothing needs action right now.", class_name="attn-detail"),
                        spacing="0",
                        align="start",
                    ),
                    align="center",
                    class_name="attn-row attn-clear",
                ),
            ),
            rx.box(rx.box(class_name="loading-line"), rx.box(class_name="loading-line short"), class_name="attn-list"),
        ),
        class_name="panel panel-attention",
    )


def _quick_actions(role: str) -> rx.Component:
    return rx.box(
        rx.text("Quick actions", class_name="panel-title panel-head"),
        rx.box(
            *[
                rx.link(
                    rx.box(rx.icon(icon, size=17), class_name="qa-icon"),
                    rx.vstack(
                        rx.text(label, class_name="qa-label"),
                        rx.text(hint, class_name="qa-hint"),
                        spacing="0",
                        align="start",
                    ),
                    href=route,
                    class_name="qa-item",
                )
                for label, hint, route, icon in QUICK_ACTIONS[role]
            ],
            class_name="qa-list",
        ),
        class_name="panel panel-actions",
    )


def _kpi_cell(kpi: rx.Var) -> rx.Component:
    return rx.link(
        rx.text(kpi["label"], class_name="kpi-label"),
        rx.text(kpi["value"], class_name="kpi-value"),
        rx.text(kpi["detail"], class_name="kpi-detail"),
        href=kpi["href"],
        class_name="kpi-cell",
    )


def _kpi_strip(count: int) -> rx.Component:
    return rx.box(
        rx.cond(
            PortalState.dashboard_ready,
            rx.foreach(PortalState.kpis, _kpi_cell),
            rx.fragment(*[rx.box(rx.box(class_name="loading-line"), class_name="kpi-cell") for _ in range(count)]),
        ),
        class_name=f"panel kpi-strip kpi-strip-{count}",
    )


def _segment(seg: rx.Var) -> rx.Component:
    return rx.cond(
        seg["show"] == "true",
        rx.box(
            class_name="seg seg-" + seg["tone"].to(str),
            style={"width": seg["width"]},
            title=seg["label"],
            aria_label=seg["label"],
            role="img",
            tab_index=0,
        ),
    )


def _segment_row(seg: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.box(class_name="seg-swatch seg-" + seg["tone"].to(str)),
        rx.text(seg["name"], class_name="seg-name"),
        rx.spacer(),
        rx.text(seg["value"], class_name="seg-value"),
        rx.text(seg["share"], class_name="seg-share"),
        align="center",
        class_name="seg-row",
    )


def _breakdown_panel(title: str, unit: str, total, segments, href: str, link_label: str) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.text(title, class_name="panel-title"),
            rx.spacer(),
            rx.link(link_label, rx.icon("chevron-right", size=15), href=href, class_name="panel-link"),
            align="center",
            class_name="panel-head",
        ),
        rx.hstack(
            rx.text(total, class_name="breakdown-total"),
            rx.text(unit, class_name="breakdown-unit"),
            align="baseline",
            spacing="2",
        ),
        rx.box(rx.foreach(segments, _segment), class_name="seg-bar"),
        rx.box(rx.foreach(segments, _segment_row), class_name="seg-rows"),
        class_name="panel panel-breakdown",
    )


def _driver_today_panel() -> rx.Component:
    v = PortalState.driver_vehicle
    return rx.box(
        rx.text("Today", class_name="panel-title panel-head"),
        rx.box(
            rx.box(
                rx.text("Your vehicle", class_name="kpi-label"),
                rx.cond(
                    v["registration"] != "",
                    rx.fragment(
                        rx.text(v["registration"], class_name="today-plate"),
                        rx.text(v["status"], class_name="kpi-detail"),
                    ),
                    rx.fragment(
                        rx.text("Not assigned", class_name="today-empty"),
                        rx.text("Ask an administrator to assign a vehicle.", class_name="kpi-detail"),
                    ),
                ),
                class_name="today-cell",
            ),
            rx.box(
                rx.cond(
                    v["active_reference"] != "",
                    rx.fragment(
                        rx.text("On the road", class_name="kpi-label"),
                        rx.text(v["active_route"], class_name="today-route"),
                        rx.text("Trip ", v["active_reference"], class_name="kpi-detail"),
                        rx.link("Update trip", rx.icon("chevron-right", size=15), href="/driver/trips", class_name="panel-link"),
                    ),
                    rx.cond(
                        v["next_reference"] != "",
                        rx.fragment(
                            rx.text("Next trip · ", v["next_date"], class_name="kpi-label"),
                            rx.text(v["next_route"], class_name="today-route"),
                            rx.text("Trip ", v["next_reference"], class_name="kpi-detail"),
                            rx.link("Open trip", rx.icon("chevron-right", size=15), href="/driver/trips", class_name="panel-link"),
                        ),
                        rx.fragment(
                            rx.text("Next trip", class_name="kpi-label"),
                            rx.text("No trips scheduled", class_name="today-empty"),
                            rx.text("New trips will appear here when assigned.", class_name="kpi-detail"),
                        ),
                    ),
                ),
                class_name="today-cell",
            ),
            class_name="today-grid",
        ),
        class_name="panel panel-today",
    )


def _dashboard_content(role: str) -> list[rx.Component]:
    if role == "ADMINISTRATOR":
        return [
            rx.box(_attention_panel(), _quick_actions(role), class_name="dash-row dash-row-main"),
            _kpi_strip(4),
            rx.box(
                _breakdown_panel(
                    "SIM lines", "lines", PortalState.sim_total, PortalState.sim_segments, "/admin/lines", "Inventory"
                ),
                _breakdown_panel(
                    "Fleet", "active vehicles", PortalState.fleet_total, PortalState.fleet_segments, "/admin/vehicles", "Vehicles"
                ),
                class_name="dash-row dash-row-halves",
            ),
        ]
    if role == "BRAND_AMBASSADOR":
        return [
            rx.box(_attention_panel(), _quick_actions(role), class_name="dash-row dash-row-main"),
            _kpi_strip(3),
            _breakdown_panel(
                "My SIM lines", "lines allocated to you", PortalState.sim_total, PortalState.sim_segments,
                "/ambassador/lines", "All lines",
            ),
        ]
    return [
        rx.box(_driver_today_panel(), _quick_actions(role), class_name="dash-row dash-row-main"),
        _attention_panel(),
        _kpi_strip(3),
    ]


def _settings_row(label: str, value) -> rx.Component:
    return rx.hstack(
        rx.text(label, class_name="settings-label"),
        rx.text(value, class_name="settings-value"),
        align="center",
        class_name="settings-row",
    )


def _settings_page(role: str) -> rx.Component:
    prefix = ROLE_PREFIX[role]
    return rx.vstack(
        rx.box(
            rx.hstack(
                rx.box(PortalState.user_initials, class_name="user-avatar user-avatar-xl"),
                rx.vstack(
                    rx.text(PortalState.user_full_name, class_name="settings-name"),
                    rx.text(ROLE_LABELS[role], class_name="menu-role-chip"),
                    spacing="2",
                    align="start",
                ),
                spacing="4",
                align="center",
            ),
            class_name="content-panel settings-panel",
        ),
        rx.box(
            rx.text("Profile", class_name="section-title"),
            rx.text(
                "Your name and phone number are managed by an Administrator. Contact one to change them.",
                class_name="section-subtitle",
            ),
            rx.box(
                _settings_row("Full name", PortalState.user_full_name),
                _settings_row("Phone number", PortalState.user_phone),
                _settings_row("Role", ROLE_LABELS[role]),
                _settings_row("Account status", PortalState.user_status),
                class_name="settings-list",
            ),
            class_name="content-panel settings-panel",
        ),
        rx.box(
            rx.text("Security", class_name="section-title"),
            rx.text("Keep your account safe with a strong, unique password.", class_name="section-subtitle"),
            rx.hstack(
                rx.vstack(
                    rx.text("Password", class_name="settings-label"),
                    rx.text(
                        "Use at least 12 characters." if role == "ADMINISTRATOR" else "Use at least 8 characters.",
                        class_name="settings-hint",
                    ),
                    spacing="1",
                    align="start",
                ),
                rx.spacer(),
                rx.link(
                    rx.button(rx.icon("key-round", size=16), "Change password", class_name="secondary-button"),
                    href=f"{prefix}/password",
                ),
                align="center",
                class_name="settings-row",
            ),
            class_name="content-panel settings-panel",
        ),
        rx.box(
            rx.text("Notifications", class_name="section-title"),
            rx.text("In-app notifications appear under the bell at the top of every page.", class_name="section-subtitle"),
            rx.hstack(
                rx.vstack(
                    rx.text("Unread notifications", class_name="settings-label"),
                    rx.text(PortalState.notifications_unread, " waiting", class_name="settings-hint"),
                    spacing="1",
                    align="start",
                ),
                rx.spacer(),
                rx.cond(
                    PortalState.notifications_unread > 0,
                    rx.button("Mark all as read", on_click=PortalState.mark_all_notifications_read, class_name="secondary-button"),
                ),
                rx.link(
                    rx.button(rx.icon("bell", size=16), "Open notifications", class_name="secondary-button"),
                    href=f"{prefix}/notifications",
                ),
                align="center",
                class_name="settings-row",
            ),
            class_name="content-panel settings-panel",
        ),
        rx.box(
            rx.text("Session", class_name="section-title"),
            rx.text("Sign out of DealerVanApp on this device.", class_name="section-subtitle"),
            rx.hstack(
                rx.text("Signed in as ", PortalState.user_phone, class_name="settings-hint"),
                rx.spacer(),
                rx.button(
                    rx.icon("log-out", size=16),
                    "Sign out",
                    on_click=PortalState.logout,
                    is_disabled=PortalState.loading,
                    class_name="danger-button",
                ),
                align="center",
                class_name="settings-row",
            ),
            class_name="content-panel settings-panel",
        ),
        spacing="4",
        align="stretch",
        class_name="settings-page",
    )


def _records_table() -> rx.Component:
    return rx.cond(
        PortalState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading data from Django…", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            PortalState.error_message != "",
            rx.box(
                rx.icon("circle-alert", size=20),
                rx.text(PortalState.error_message, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                PortalState.filtered_count == 0,
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text("No records are available for this view.", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            rx.foreach(
                                PortalState.columns,
                                lambda column: rx.text(column, class_name="table-heading"),
                            ),
                            grid_template_columns=PortalState.table_grid_columns,
                            class_name="table-header",
                        ),
                        rx.foreach(
                            PortalState.filtered_rows,
                            lambda row: rx.grid(
                                rx.foreach(
                                    row,
                                    lambda cell: rx.text(cell, class_name="table-cell"),
                                ),
                                grid_template_columns=PortalState.table_grid_columns,
                                class_name="table-row",
                            ),
                        ),
                        class_name="table-content",
                        align="stretch",
                        spacing="0",
                    ),
                    class_name="table-scroll",
                ),
            ),
        ),
    )


def _admin_user_actions(user: rx.Var) -> rx.Component:
    actions = rx.cond(
        user[4] == "PENDING",
        rx.hstack(
            rx.button(
                "Approve",
                on_click=PortalState.change_admin_user_status(user[0], "approve"),
                is_disabled=PortalState.admin_user_loading,
                class_name="secondary-button",
            ),
            rx.button(
                "Reject",
                on_click=PortalState.change_admin_user_status(user[0], "reject"),
                is_disabled=PortalState.admin_user_loading,
                class_name="secondary-button",
            ),
            spacing="2",
        ),
        rx.cond(
            user[4] == "ACTIVE",
            rx.hstack(
                rx.button(
                    "Suspend",
                    on_click=PortalState.change_admin_user_status(user[0], "suspend"),
                    is_disabled=PortalState.admin_user_loading,
                    class_name="secondary-button",
                ),
                rx.button(
                    "Deactivate",
                    on_click=PortalState.change_admin_user_status(user[0], "deactivate"),
                    is_disabled=PortalState.admin_user_loading,
                    class_name="secondary-button",
                ),
                spacing="2",
            ),
            rx.button(
                "Reactivate",
                on_click=PortalState.change_admin_user_status(user[0], "reactivate"),
                is_disabled=PortalState.admin_user_loading,
                class_name="secondary-button",
            ),
        ),
    )
    return rx.cond(
        user[0] != PortalState.admin_current_user_id,
        actions,
        rx.text("Current account", class_name="table-cell"),
    )


def _admin_user_row(user: rx.Var) -> rx.Component:
    return rx.grid(
        rx.text(user[1], class_name="table-cell"),
        rx.text(user[2], class_name="table-cell"),
        rx.text(user[3], class_name="table-cell"),
        rx.text(user[4], class_name="table-cell"),
        rx.text(user[5], class_name="table-cell"),
        rx.text(user[6], class_name="table-cell"),
        rx.text(user[7], class_name="table-cell"),
        rx.hstack(
            rx.button(
                "View profile",
                on_click=PortalState.load_admin_user_profile(user[0]),
                class_name="secondary-button",
            ),
            _admin_user_actions(user),
            align="center",
            spacing="2",
        ),
        grid_template_columns=(
            "minmax(150px, 1.3fr) minmax(140px, 1.2fr) minmax(150px, 1.2fr) "
            "minmax(90px, .8fr) minmax(110px, 1fr) minmax(110px, 1fr) "
            "minmax(150px, 1.2fr) minmax(250px, 2fr)"
        ),
        class_name="table-row admin-user-row",
    )


def _admin_user_profile() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("User profile", size="4"),
            rx.cond(
                PortalState.admin_user_profile_loading,
                rx.box(
                    rx.spinner(size="3"),
                    rx.text("Loading profile and account history…", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.cond(
                    PortalState.admin_user_profile_error != "",
                    rx.box(
                        rx.icon("circle-alert", size=18),
                        rx.text(PortalState.admin_user_profile_error, class_name="state-text"),
                        class_name="state-panel state-error",
                    ),
                    rx.cond(
                        PortalState.admin_selected_user_id != "",
                        rx.vstack(
                            rx.grid(
                                rx.vstack(
                                    rx.text("Full name", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["full_name"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Phone", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["phone"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Role", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["role"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Status", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["status"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("County", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["county"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Outlet", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["outlet"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Created", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["created_at"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                rx.vstack(
                                    rx.text("Last updated", class_name="stat-label"),
                                    rx.text(
                                        PortalState.admin_selected_user["updated_at"],
                                        class_name="profile-name",
                                    ),
                                    align="start",
                                    spacing="1",
                                ),
                                grid_template_columns="repeat(auto-fit, minmax(180px, 1fr))",
                                class_name="account-profile-grid",
                            ),
                            rx.heading("Account history", size="3"),
                            rx.cond(
                                PortalState.admin_user_history == [],
                                rx.box(
                                    rx.text(
                                        "No account history has been recorded.",
                                        class_name="state-text",
                                    ),
                                    class_name="state-panel",
                                ),
                                rx.box(
                                    rx.vstack(
                                        rx.grid(
                                            rx.text("Action", class_name="table-heading"),
                                            rx.text("Actor", class_name="table-heading"),
                                            rx.text("Timestamp", class_name="table-heading"),
                                            rx.text("Reason", class_name="table-heading"),
                                            rx.text("From", class_name="table-heading"),
                                            rx.text("To", class_name="table-heading"),
                                            grid_template_columns=(
                                                "minmax(150px, 1.2fr) minmax(130px, 1fr) "
                                                "minmax(180px, 1.4fr) minmax(180px, 1.5fr) "
                                                "minmax(100px, .8fr) minmax(100px, .8fr)"
                                            ),
                                            class_name="table-header",
                                        ),
                                        rx.foreach(
                                            PortalState.admin_user_history,
                                            lambda event: rx.grid(
                                                rx.text(event[0], class_name="table-cell"),
                                                rx.text(event[1], class_name="table-cell"),
                                                rx.text(event[2], class_name="table-cell"),
                                                rx.text(event[3], class_name="table-cell"),
                                                rx.text(event[4], class_name="table-cell"),
                                                rx.text(event[5], class_name="table-cell"),
                                                grid_template_columns=(
                                                    "minmax(150px, 1.2fr) minmax(130px, 1fr) "
                                                    "minmax(180px, 1.4fr) minmax(180px, 1.5fr) "
                                                    "minmax(100px, .8fr) minmax(100px, .8fr)"
                                                ),
                                                class_name="table-row",
                                            ),
                                        ),
                                        align="stretch",
                                        spacing="0",
                                        class_name="table-content account-history-content",
                                    ),
                                    class_name="table-scroll",
                                ),
                            ),
                            rx.cond(
                                PortalState.admin_selected_user_id
                                != PortalState.admin_current_user_id,
                                rx.box(
                                    rx.vstack(
                                        rx.heading(
                                            "Administrator-assisted password recovery",
                                            size="3",
                                        ),
                                        rx.text(
                                            "Verify the user’s identity first. Set a temporary password, "
                                            "then share it only through a verified private channel. "
                                            "Ask the user to change it after signing in.",
                                            class_name="section-subtitle",
                                        ),
                                        rx.input(
                                            id="admin-reset-password",
                                            placeholder="Temporary password",
                                            type="password",
                                            auto_complete="new-password",
                                            class_name="search-input",
                                        ),
                                        rx.input(
                                            id="admin-reset-password-confirmation",
                                            placeholder="Confirm temporary password",
                                            type="password",
                                            auto_complete="new-password",
                                            class_name="search-input",
                                        ),
                                        rx.input(
                                            id="admin-reset-password-reason",
                                            placeholder="Reason for recovery",
                                            class_name="search-input",
                                        ),
                                        rx.cond(
                                            PortalState.admin_password_reset_error != "",
                                            rx.box(
                                                rx.icon("circle-alert", size=17),
                                                rx.text(PortalState.admin_password_reset_error),
                                                class_name="state-panel state-error",
                                            ),
                                        ),
                                        rx.cond(
                                            PortalState.admin_user_profile_success != "",
                                            rx.box(
                                                rx.icon("circle-check", size=17),
                                                rx.text(PortalState.admin_user_profile_success),
                                                class_name="state-panel",
                                            ),
                                        ),
                                        rx.button(
                                            rx.cond(
                                                PortalState.admin_user_profile_loading,
                                                "Setting temporary password…",
                                                "Set temporary password",
                                            ),
                                            on_click=PortalState.reset_selected_user_password,
                                            is_disabled=PortalState.admin_user_profile_loading,
                                            class_name="primary-button",
                                        ),
                                        align="stretch",
                                        spacing="3",
                                    ),
                                    class_name="content-panel",
                                ),
                            ),
                            align="stretch",
                            spacing="4",
                        ),
                        rx.text("Choose a user to view their profile and history.", class_name="state-text"),
                    ),
                ),
            ),
            align="stretch",
            spacing="4",
        ),
        class_name="content-panel admin-user-profile",
    )


def _admin_user_management(page_key: str) -> rx.Component:
    approvals_only = page_key == "admin-approvals"
    toolbar_items = [
        rx.input(
            placeholder="Search name or phone",
            value=PortalState.admin_user_search,
            on_change=PortalState.set_admin_user_search,
            class_name="search-input",
        ),
        rx.select(
            ["All roles", "ADMINISTRATOR", "BRAND_AMBASSADOR", "DRIVER"],
            value=PortalState.admin_user_role_filter,
            on_change=PortalState.set_admin_user_role_filter,
            class_name="admin-filter-select",
        ),
    ]
    if not approvals_only:
        toolbar_items.append(
            rx.select(
                ["All statuses", "PENDING", "ACTIVE", "REJECTED", "SUSPENDED", "DEACTIVATED"],
                value=PortalState.admin_user_status_filter,
                on_change=PortalState.set_admin_user_status_filter,
                class_name="admin-filter-select",
            )
        )
    toolbar_items.append(
        rx.button(
            "Search",
            on_click=PortalState.search_admin_users,
            is_disabled=PortalState.admin_user_loading,
            class_name="secondary-button",
        )
    )

    content = []
    if not approvals_only:
        content.append(
            rx.box(
                rx.vstack(
                    rx.heading("Create user", size="4"),
                    rx.text(
                        "New accounts start Pending and require approval before sign-in.",
                        class_name="section-subtitle",
                    ),
                    rx.grid(
                        rx.input(
                            id="admin-user-full-name",
                            placeholder="Full name",
                            class_name="login-input",
                        ),
                        rx.input(
                            id="admin-user-phone",
                            placeholder="Phone number (e.g. +2547XXXXXXXX)",
                            type="tel",
                            class_name="login-input",
                        ),
                        rx.select(
                            ["ADMINISTRATOR", "BRAND_AMBASSADOR", "DRIVER"],
                            value=PortalState.admin_create_role,
                            on_change=PortalState.set_admin_create_role,
                            class_name="admin-filter-select",
                        ),
                        rx.input(
                            id="admin-user-password",
                            placeholder="Temporary password",
                            type="password",
                            auto_complete="new-password",
                            class_name="login-input",
                        ),
                        rx.input(
                            id="admin-user-password-confirmation",
                            placeholder="Confirm password",
                            type="password",
                            auto_complete="new-password",
                            class_name="login-input",
                        ),
                        rx.input(
                            id="admin-user-create-reason",
                            placeholder="Creation reason (optional)",
                            class_name="login-input",
                        ),
                        grid_template_columns="repeat(auto-fit, minmax(220px, 1fr))",
                        class_name="admin-user-create-grid",
                    ),
                    rx.button(
                        rx.cond(PortalState.admin_user_loading, "Creating…", "Create pending account"),
                        on_click=PortalState.create_admin_user,
                        is_disabled=PortalState.admin_user_loading,
                        class_name="primary-button",
                    ),
                    align="stretch",
                    spacing="3",
                ),
                class_name="content-panel admin-user-create",
            )
        )

    content.extend(
        [
            rx.box(
                rx.hstack(
                    rx.vstack(
                        rx.text(
                            "Pending accounts" if approvals_only else "User directory",
                            class_name="section-title",
                        ),
                        rx.text(
                            "Only pending accounts are listed here."
                            if approvals_only
                            else "Filter, inspect, and update registered accounts.",
                            class_name="section-subtitle",
                        ),
                        align="start",
                        spacing="1",
                    ),
                    rx.spacer(),
                    rx.text(
                        "Accounts: ",
                        PortalState.admin_user_total,
                        class_name="pagination-label",
                    ),
                    align="center",
                    class_name="section-heading",
                ),
                rx.hstack(
                    *toolbar_items,
                    align="center",
                    class_name="table-toolbar admin-user-toolbar",
                ),
                rx.cond(
                    PortalState.admin_user_success != "",
                    rx.box(
                        rx.icon("circle-check", size=18),
                        rx.text(PortalState.admin_user_success, class_name="state-text"),
                        class_name="state-panel state-success",
                    ),
                ),
                rx.cond(
                    PortalState.admin_user_error != "",
                    rx.box(
                        rx.icon("circle-alert", size=18),
                        rx.text(PortalState.admin_user_error, class_name="state-text"),
                        class_name="state-panel state-error",
                    ),
                    rx.cond(
                        PortalState.admin_user_loading,
                        rx.box(
                            rx.spinner(size="3"),
                            rx.text("Loading users…", class_name="state-text"),
                            class_name="state-panel",
                        ),
                        rx.cond(
                            PortalState.admin_user_total == 0,
                            rx.box(
                                rx.icon("inbox", size=20),
                                rx.text(
                                    "No pending accounts."
                                    if approvals_only
                                    else "No accounts match these filters.",
                                    class_name="state-text",
                                ),
                                class_name="state-panel",
                            ),
                            rx.box(
                                rx.vstack(
                                    rx.grid(
                                        rx.text("Name", class_name="table-heading"),
                                        rx.text("Phone", class_name="table-heading"),
                                        rx.text("Role", class_name="table-heading"),
                                        rx.text("Status", class_name="table-heading"),
                                        rx.text("County", class_name="table-heading"),
                                        rx.text("Outlet", class_name="table-heading"),
                                        rx.text("Created", class_name="table-heading"),
                                        rx.text("Actions", class_name="table-heading"),
                                        grid_template_columns=(
                                            "minmax(150px, 1.3fr) minmax(140px, 1.2fr) "
                                            "minmax(150px, 1.2fr) minmax(90px, .8fr) "
                                            "minmax(110px, 1fr) minmax(110px, 1fr) "
                                            "minmax(150px, 1.2fr) minmax(250px, 2fr)"
                                        ),
                                        class_name="table-header",
                                    ),
                                    rx.foreach(PortalState.admin_user_rows, _admin_user_row),
                                    align="stretch",
                                    spacing="0",
                                    class_name="table-content admin-user-table-content",
                                ),
                                class_name="table-scroll",
                            ),
                        ),
                    ),
                ),
                rx.hstack(
                    rx.text(
                        "Page ",
                        PortalState.admin_user_page,
                        " · ",
                        PortalState.admin_user_total,
                        " total",
                        class_name="pagination-label",
                    ),
                    rx.spacer(),
                    rx.button(
                        "Previous",
                        on_click=PortalState.load_admin_user_directory(
                            PortalState.admin_user_page_key,
                            PortalState.admin_user_page - 1,
                        ),
                        is_disabled=(PortalState.admin_user_page <= 1)
                        | PortalState.admin_user_loading,
                        class_name="secondary-button",
                    ),
                    rx.button(
                        "Next",
                        on_click=PortalState.load_admin_user_directory(
                            PortalState.admin_user_page_key,
                            PortalState.admin_user_page + 1,
                        ),
                        is_disabled=(~PortalState.admin_user_has_next)
                        | PortalState.admin_user_loading,
                        class_name="secondary-button",
                    ),
                    align="center",
                    class_name="pagination-bar",
                ),
                class_name="content-panel",
            ),
            rx.box(
                rx.vstack(
                    rx.text("Reason for approval or status change (optional)", class_name="stat-label"),
                    rx.input(
                        id="admin-user-action-reason",
                        placeholder="Reason shown in account history",
                        class_name="search-input",
                    ),
                    align="start",
                    spacing="2",
                ),
                class_name="admin-user-reason",
            ),
            _admin_user_profile(),
        ]
    )
    return rx.vstack(*content, align="stretch", spacing="5")


def _page_body(page_key: str) -> rx.Component:
    spec = PAGE_SPECS[page_key]
    if page_key.startswith("admin-report-"):
        return rx.vstack(
            rx.vstack(
                rx.text(spec["description"], class_name="page-description"),
                align="start",
                spacing="1",
                class_name="page-heading",
            ),
            reporting_page(page_key),
            align="stretch",
            spacing="5",
            class_name="page-content",
        )
    if page_key.endswith("-settings"):
        return rx.vstack(
            rx.vstack(
                rx.text(spec["description"], class_name="page-description"),
                align="start",
                spacing="1",
                class_name="page-heading",
            ),
            _settings_page(spec["role"]),
            align="stretch",
            spacing="5",
            class_name="page-content",
        )
    if page_key.endswith("-password"):
        return rx.vstack(
            rx.vstack(
                rx.text(spec["description"], class_name="page-description"),
                align="start",
                spacing="1",
                class_name="page-heading",
            ),
            password_change_page(),
            align="stretch",
            spacing="5",
            class_name="page-content",
        )

    dashboard = page_key in (
        "admin-dashboard",
        "ambassador-dashboard",
        "driver-dashboard",
    )
    has_table = bool(spec.get("table_resource"))
    export_report = spec.get("export_report")
    export_links = []
    if export_report:
        for export_type in ("csv", "xlsx"):
            export_links.append(
                rx.link(
                    rx.button(export_type.upper(), class_name="secondary-button"),
                    href=f"{API_BASE}/api/v1/reports/?report={export_report}&export={export_type}",
                    is_external=True,
                )
            )

    if page_key in ("admin-users", "admin-approvals"):
        content = [_admin_user_management(page_key)]
    elif page_key in ("admin-counties", "admin-organisation"):
        content = [organisation_management_page(page_key)]
    elif page_key in (
        "admin-lines",
        "admin-batches",
        "ambassador-lines",
        "ambassador-registration",
    ):
        content = [line_management_page(page_key)]
    elif page_key in (
        "admin-vehicles",
        "admin-maintenance",
        "admin-compliance",
        "driver-vehicle",
    ):
        content = [fleet_management_page(page_key)]
    elif page_key in (
        "admin-trips",
        "admin-incidents",
        "driver-trips",
        "driver-incidents",
    ):
        content = [operations_page(page_key)]
    elif page_key == "admin-expenses":
        content = [expense_management_page()]
    elif page_key == "admin-documents":
        content = [document_management_page()]
    elif page_key in (
        "admin-notifications",
        "ambassador-notifications",
        "driver-notifications",
    ):
        content = [notification_management_page(page_key)]
    elif dashboard:
        records_title, records_subtitle, records_href = RECORDS_TITLES[spec["role"]]
        content = [
            *_dashboard_content(spec["role"]),
            rx.box(
                rx.hstack(
                    rx.vstack(
                        rx.text(records_title, class_name="panel-title"),
                        rx.text(records_subtitle, class_name="section-subtitle"),
                        spacing="1",
                        align="start",
                    ),
                    rx.spacer(),
                    rx.link("View all", rx.icon("chevron-right", size=15), href=records_href, class_name="panel-link"),
                    align="center",
                    class_name="section-heading",
                ),
                _records_table(),
                class_name="content-panel",
            ),
        ]
    elif has_table:
        content = [
            rx.box(
                rx.hstack(
                    rx.input(
                        placeholder="Search records on this page",
                        value=PortalState.search_text,
                        on_change=PortalState.set_search,
                        class_name="search-input",
                    ),
                    rx.spacer(),
                    *export_links,
                    rx.button(
                        rx.icon("refresh-cw", size=16),
                        "Refresh",
                        on_click=PortalState.load_page(page_key, PortalState.current_page),
                        is_disabled=PortalState.loading,
                        class_name="secondary-button",
                    ),
                    align="center",
                    class_name="table-toolbar",
                ),
                _records_table(),
                rx.hstack(
                    rx.text(
                        "Showing ",
                        PortalState.filtered_count,
                        " of ",
                        PortalState.total_records,
                        " records on this server page",
                        class_name="pagination-label",
                    ),
                    rx.spacer(),
                    rx.button(
                        "Previous",
                        on_click=PortalState.load_page(page_key, PortalState.current_page - 1),
                        is_disabled=(PortalState.current_page <= 1) | PortalState.loading,
                        class_name="secondary-button",
                    ),
                    rx.text(f"Page {PortalState.current_page}", class_name="pagination-label"),
                    rx.button(
                        "Next",
                        on_click=PortalState.load_page(page_key, PortalState.current_page + 1),
                        is_disabled=(~PortalState.has_next) | PortalState.loading,
                        class_name="secondary-button",
                    ),
                    align="center",
                    class_name="pagination-bar",
                ),
                class_name="content-panel",
            )
        ]
    else:
        content = [
            rx.box(
                rx.icon("info", size=20),
                rx.text(spec.get("note", "This workflow is not available from the current backend."), class_name="state-text"),
                class_name="state-panel state-info",
            )
        ]

    if spec.get("note") and (dashboard or has_table):
        content.append(
            rx.box(
                rx.icon("info", size=16),
                rx.text(spec["note"], class_name="note-text"),
                class_name="note-panel",
            )
        )

    heading = [] if dashboard else [
        rx.vstack(
            rx.text(spec["description"], class_name="page-description"),
            align="start",
            spacing="1",
            class_name="page-heading",
        )
    ]
    body = rx.vstack(
        *heading,
        *content,
        align="stretch",
        spacing="5",
        class_name="page-content",
    )
    return body


def portal_page(page_key: str) -> rx.Component:
    spec = PAGE_SPECS[page_key]
    role = spec["role"]
    return rx.box(
        _sidebar(role, page_key),
        rx.box(
            _topbar(role),
            rx.box(
                _dashboard_header(role) if page_key in DASHBOARD_PAGES else rx.heading(spec["title"], class_name="page-title"),
                _page_body(page_key),
                class_name="main-content",
            ),
            class_name="app-main",
        ),
        class_name="app-root",
    )


def login_page() -> rx.Component:
    return rx.box(
        rx.box(
            rx.hstack(
                rx.box(rx.image(src="/dealervan-logo.png", alt="DealerVanApp", class_name="brand-logo"), class_name="brand-icon"),
                rx.vstack(
                    rx.text("DealerVan", class_name="brand-name"),
                    rx.text("OPERATIONS", class_name="brand-caption"),
                    spacing="0",
                    align="start",
                ),
                spacing="3",
                align="center",
                class_name="brand-block",
            ),
            rx.cond(
                PortalState.registration_mode,
                rx.vstack(
                    rx.text("Create an account", class_name="login-title"),
                    rx.text(
                        "Register as a Brand Ambassador or Driver. An Administrator must approve access.",
                        class_name="login-subtitle",
                    ),
                    rx.input(
                        id="register-name",
                        placeholder="Full name",
                        auto_complete="name",
                        class_name="login-input",
                    ),
                    rx.input(
                        id="register-phone",
                        placeholder="Phone number (e.g. +2547XXXXXXXX)",
                        type="tel",
                        auto_complete="tel",
                        class_name="login-input",
                    ),
                    rx.select(
                        ["DRIVER", "BRAND_AMBASSADOR"],
                        value=PortalState.registration_role,
                        on_change=PortalState.set_registration_role,
                        class_name="admin-filter-select",
                    ),
                    rx.input(
                        id="register-password",
                        placeholder="Password",
                        type="password",
                        auto_complete="new-password",
                        class_name="login-input",
                    ),
                    rx.input(
                        id="register-password-confirmation",
                        placeholder="Confirm password",
                        type="password",
                        auto_complete="new-password",
                        class_name="login-input",
                    ),
                    rx.cond(
                        PortalState.error_message != "",
                        rx.box(
                            rx.icon("circle-alert", size=17),
                            rx.text(PortalState.error_message),
                            class_name="login-error",
                        ),
                    ),
                    rx.button(
                        rx.cond(PortalState.loading, "Submitting…", "Submit registration"),
                        on_click=PortalState.register,
                        is_disabled=PortalState.loading,
                        class_name="primary-button login-submit",
                    ),
                    rx.button(
                        "Back to sign in",
                        on_click=PortalState.toggle_registration,
                        is_disabled=PortalState.loading,
                        class_name="secondary-button",
                    ),
                    align="stretch",
                    spacing="4",
                    class_name="login-form",
                ),
                rx.vstack(
                    rx.text("Sign in", class_name="login-title"),
                    rx.text("Access your organisation’s operations workspace.", class_name="login-subtitle"),
                    rx.cond(
                        PortalState.success_message != "",
                        rx.box(
                            rx.icon("circle-check", size=17),
                            rx.text(PortalState.success_message),
                            class_name="state-panel",
                        ),
                    ),
                    rx.input(
                        id="login-phone",
                        placeholder="Phone number (e.g. +2547XXXXXXXX)",
                        type="tel",
                        auto_complete="tel",
                        class_name="login-input",
                    ),
                    rx.input(
                        id="login-password",
                        placeholder="Password",
                        type="password",
                        auto_complete="current-password",
                        class_name="login-input",
                    ),
                    rx.cond(
                        PortalState.error_message != "",
                        rx.box(
                            rx.icon("circle-alert", size=17),
                            rx.text(PortalState.error_message),
                            class_name="login-error",
                        ),
                    ),
                    rx.button(
                        rx.cond(PortalState.loading, "Signing in…", "Sign in"),
                        on_click=PortalState.login,
                        is_disabled=PortalState.loading,
                        class_name="primary-button login-submit",
                    ),
                    rx.button(
                        "Create an account",
                        on_click=PortalState.toggle_registration,
                        is_disabled=PortalState.loading,
                        class_name="secondary-button",
                    ),
                    rx.text(
                        "Forgot your password? Contact an Administrator for identity verification and a temporary password. "
                        "Your password is sent directly to Django and is not stored in Reflex state.",
                        class_name="login-security-note",
                    ),
                    align="stretch",
                    spacing="4",
                    class_name="login-form",
                ),
            ),
            rx.text("DealerVanApp · Kenya", class_name="login-footer"),
            class_name="login-card",
        ),
        class_name="login-page",
    )


def protected_portal_page(page_key: str) -> rx.Component:
    role = PAGE_SPECS[page_key]["role"]
    return rx.cond(
        ~PortalState.auth_checked,
        rx.box(rx.spinner(size="3"), rx.text("Checking your session…"), class_name="full-state"),
        rx.cond(
            PortalState.auth_error != "",
            rx.box(
                rx.icon("circle-alert", size=22),
                rx.heading("Session check failed", size="5"),
                rx.text(PortalState.auth_error),
                rx.button(
                    "Try again",
                    on_click=PortalState.check_portal_session(page_key),
                    class_name="primary-button",
                ),
                class_name="full-state",
            ),
            rx.cond(
                ~PortalState.authenticated,
                rx.box(
                    rx.icon("lock-keyhole", size=22),
                    rx.heading("Sign in required", size="5"),
                    rx.text("Your session is not active. Sign in to continue."),
                    rx.link(rx.button("Go to sign in", class_name="primary-button"), href="/"),
                    class_name="full-state",
                ),
                rx.cond(
                    PortalState.user_role != role,
                    rx.box(
                        rx.icon("shield-alert", size=22),
                        rx.heading("Access restricted", size="5"),
                        rx.text("This workspace is not available for your account role."),
                        rx.link(rx.button("Open my workspace", class_name="primary-button"), href="/"),
                        class_name="full-state",
                    ),
                    portal_page(page_key),
                ),
            ),
        ),
    )
