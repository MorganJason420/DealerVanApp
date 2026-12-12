import reflex as rx

from .notification_state import NotificationState


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            NotificationState.loading,
            rx.box(
                rx.spinner(size="2"),
                rx.text("Loading notifications...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            NotificationState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(NotificationState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            NotificationState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(NotificationState.success, class_name="state-text"),
                class_name="state-panel state-success",
            ),
        ),
        align="stretch",
        spacing="2",
    )


def _row(row: rx.Var) -> rx.Component:
    columns = "minmax(190px, 1fr) minmax(250px, 1.4fr) minmax(170px, .8fr) minmax(100px, .5fr) minmax(250px, 1.4fr) minmax(140px, .7fr)"
    return rx.grid(
        rx.vstack(
            rx.text(row[1], class_name="table-cell"),
            rx.text(row[3], class_name="table-cell"),
            align="start",
            spacing="1",
        ),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[4], class_name="table-cell"),
        rx.text(rx.cond(row[4] == "READ", row[5], "—"), class_name="table-cell"),
        rx.text(rx.cond(row[6] == "", "No delivery record", row[6]), class_name="table-cell"),
        rx.cond(
            row[4] == "UNREAD",
            rx.button(
                "Mark read",
                on_click=NotificationState.mark_read(row[0]),
                is_disabled=NotificationState.loading,
                class_name="secondary-button",
            ),
            rx.text("Read", class_name="table-cell"),
        ),
        grid_template_columns=columns,
        class_name="table-row",
    )


def _create_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.text("Send an in-app notification", class_name="section-title"),
            rx.text(
                "The recipient receives this in their persistent DealerVan inbox; no SMS or email is sent.",
                class_name="section-subtitle",
            ),
            rx.select(
                NotificationState.user_options,
                placeholder="Select an active user",
                id="notification-recipient",
                class_name="admin-filter-select",
            ),
            rx.input(
                id="notification-title",
                placeholder="Notification title",
                class_name="search-input",
            ),
            rx.text_area(
                id="notification-body",
                placeholder="Notification message",
                class_name="search-input",
            ),
            rx.input(
                id="notification-dedupe-key",
                placeholder="Optional deduplication key",
                class_name="search-input",
            ),
            rx.button(
                "Send notification",
                on_click=NotificationState.send_notification,
                is_disabled=NotificationState.loading,
                class_name="primary-button",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def notification_management_page(page_key: str) -> rx.Component:
    is_admin = page_key == "admin-notifications"
    columns = "minmax(190px, 1fr) minmax(250px, 1.4fr) minmax(170px, .8fr) minmax(100px, .5fr) minmax(250px, 1.4fr) minmax(140px, .7fr)"
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("Notification inbox", class_name="section-title"),
                    rx.text(
                        "Persistent in-app messages and delivery records for your signed-in account.",
                        class_name="section-subtitle",
                    ),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                rx.button(
                    "Mark all read",
                    on_click=NotificationState.mark_all_read,
                    is_disabled=NotificationState.loading,
                    class_name="secondary-button",
                ),
                rx.button(
                    "Refresh",
                    on_click=NotificationState.load_page(
                        page_key,
                        NotificationState.page_number,
                    ),
                    is_disabled=NotificationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="section-heading",
            ),
            rx.hstack(
                rx.input(
                    placeholder="Search title or message",
                    value=NotificationState.search,
                    on_change=NotificationState.set_search,
                    class_name="search-input",
                ),
                rx.select(
                    ["All", "Unread", "Read"],
                    value=NotificationState.read_filter,
                    on_change=NotificationState.set_read_filter,
                    class_name="admin-filter-select",
                ),
                rx.button(
                    "Search",
                    on_click=NotificationState.load_page(page_key, 1),
                    is_disabled=NotificationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="table-toolbar line-toolbar",
            ),
            rx.cond(
                NotificationState.loading,
                rx.box(
                    rx.spinner(size="3"),
                    rx.text("Loading notifications...", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.cond(
                    NotificationState.error != "",
                    rx.box(
                        rx.text(NotificationState.error, class_name="state-text"),
                        class_name="state-panel state-error",
                    ),
                    rx.cond(
                        (NotificationState.records.length() == 0),
                        rx.box(
                            rx.icon("inbox", size=20),
                            rx.text("No notifications match these filters.", class_name="state-text"),
                            class_name="state-panel",
                        ),
                        rx.box(
                            rx.vstack(
                                rx.grid(
                                    *[
                                        rx.text(header, class_name="table-heading")
                                        for header in [
                                            "Notification",
                                            "Message",
                                            "Read state",
                                            "Read at",
                                            "Delivery history",
                                            "Action",
                                        ]
                                    ],
                                    grid_template_columns=columns,
                                    class_name="table-header",
                                ),
                                rx.foreach(NotificationState.records, _row),
                                align="stretch",
                                spacing="0",
                                class_name="table-content",
                            ),
                            class_name="table-scroll",
                        ),
                    ),
                ),
            ),
            rx.hstack(
                rx.text("Matching notifications: ", NotificationState.total_records, class_name="pagination-label"),
                rx.spacer(),
                rx.button(
                    "Previous",
                    on_click=NotificationState.load_page(
                        page_key,
                        NotificationState.page_number - 1,
                    ),
                    is_disabled=(NotificationState.page_number <= 1) | NotificationState.loading,
                    class_name="secondary-button",
                ),
                rx.text("Page ", NotificationState.page_number, class_name="pagination-label"),
                rx.button(
                    "Next",
                    on_click=NotificationState.load_page(
                        page_key,
                        NotificationState.page_number + 1,
                    ),
                    is_disabled=(~NotificationState.has_next) | NotificationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="pagination-bar",
            ),
            class_name="content-panel",
        ),
        rx.cond(is_admin, _create_form()),
        align="stretch",
        spacing="4",
    )
