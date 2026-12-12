import reflex as rx

from .fleet_state import FleetState

VEHICLE_STATUSES = [
    "AVAILABLE",
    "ASSIGNED",
    "UNDER_MAINTENANCE",
    "OUT_OF_SERVICE",
    "RETIRED",
]


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            FleetState.loading,
            rx.box(
                rx.spinner(size="2"),
                rx.text("Loading fleet records...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            FleetState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(FleetState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            FleetState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(FleetState.success, class_name="state-text"),
                class_name="state-panel state-success",
            ),
        ),
        align="stretch",
        spacing="2",
    )


def _table(
    headers: list[str],
    rows: rx.Var,
    columns: str,
    empty_message: str,
    row_builder,
) -> rx.Component:
    return rx.cond(
        FleetState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading records...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            FleetState.error != "",
            rx.box(
                rx.icon("circle-alert", size=20),
                rx.text(FleetState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                (rows.length() == 0),
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text(empty_message, class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            *[
                                rx.text(header, class_name="table-heading")
                                for header in headers
                            ],
                            grid_template_columns=columns,
                            class_name="table-header",
                        ),
                        rx.foreach(rows, row_builder),
                        align="stretch",
                        spacing="0",
                        class_name="table-content",
                    ),
                    class_name="table-scroll",
                ),
            ),
        ),
    )


def _vehicle_row(row: rx.Var) -> rx.Component:
    columns = (
        "minmax(150px, 1fr) minmax(120px, .8fr) minmax(120px, .8fr) "
        "minmax(110px, .6fr) minmax(130px, .8fr) minmax(160px, .9fr)"
    )
    vehicle_cells = [
        rx.text(row[1], class_name="table-cell"),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[3], class_name="table-cell"),
        rx.text(row[4], class_name="table-cell"),
        rx.text(row[5], class_name="table-cell"),
        rx.text(row[6], class_name="table-cell"),
    ]
    action_columns = columns + " minmax(230px, 1.4fr)"
    return rx.grid(
        *vehicle_cells,
        rx.hstack(
            rx.button(
                "Edit",
                on_click=FleetState.edit_vehicle(
                    row[0], row[1], row[2], row[3], row[4], row[5], row[7]
                ),
                class_name="secondary-button",
            ),
            rx.cond(
                row[6] != "ON_TRIP",
                rx.button(
                    "Change status",
                    on_click=FleetState.select_vehicle_status(row[0], row[1], row[6]),
                    class_name="secondary-button",
                ),
                rx.text("Status controlled by trip", class_name="table-cell"),
            ),
            rx.button(
                "History",
                on_click=FleetState.load_history(row[0], row[1]),
                class_name="secondary-button",
            ),
            align="center",
            spacing="2",
        ),
        grid_template_columns=action_columns,
        class_name="table-row",
    )


def _search_toolbar(page_key: str) -> rx.Component:
    filters = []
    if page_key == "admin-vehicles":
        filters.append(
            rx.select(
                ["All statuses"] + VEHICLE_STATUSES,
                value=FleetState.status_filter,
                on_change=FleetState.set_status_filter,
                class_name="admin-filter-select",
            )
        )
    elif page_key == "admin-compliance":
        filters.append(
            rx.select(
                ["All categories", "INSURANCE", "INSPECTION", "LICENSING", "COMPLIANCE"],
                value=FleetState.category_filter,
                on_change=FleetState.set_category_filter,
                class_name="admin-filter-select",
            )
        )
    return rx.hstack(
        rx.input(
            placeholder="Search fleet records",
            value=FleetState.search,
            on_change=FleetState.set_search,
            class_name="search-input",
        ),
        *filters,
        rx.button(
            "Search",
            on_click=FleetState.load_page(page_key, 1),
            is_disabled=FleetState.loading,
            class_name="secondary-button",
        ),
        rx.button(
            "Refresh",
            on_click=FleetState.load_page(page_key, FleetState.page_number),
            is_disabled=FleetState.loading,
            class_name="secondary-button",
        ),
        align="center",
        class_name="table-toolbar line-toolbar",
    )


def _pagination(page_key: str) -> rx.Component:
    return rx.hstack(
        rx.text("Matching records: ", FleetState.total_records, class_name="pagination-label"),
        rx.spacer(),
        rx.button(
            "Previous",
            on_click=FleetState.load_page(page_key, FleetState.page_number - 1),
            is_disabled=(FleetState.page_number <= 1) | FleetState.loading,
            class_name="secondary-button",
        ),
        rx.text("Page ", FleetState.page_number, class_name="pagination-label"),
        rx.button(
            "Next",
            on_click=FleetState.load_page(page_key, FleetState.page_number + 1),
            is_disabled=(~FleetState.has_next) | FleetState.loading,
            class_name="secondary-button",
        ),
        align="center",
        class_name="pagination-bar",
    )


def _vehicle_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading(
                rx.cond(FleetState.vehicle_edit_id == "", "Register vehicle", "Edit vehicle"),
                size="3",
            ),
            rx.input(id="fleet-registration", placeholder="Registration number", class_name="search-input"),
            rx.input(id="fleet-make", placeholder="Make", class_name="search-input"),
            rx.input(id="fleet-model", placeholder="Model", class_name="search-input"),
            rx.input(id="fleet-year", type="number", placeholder="Year", class_name="search-input"),
            rx.input(id="fleet-type", placeholder="Vehicle type", class_name="search-input"),
            rx.text_area(id="fleet-notes", placeholder="Vehicle notes", rows="3", class_name="search-input"),
            rx.hstack(
                rx.button(
                    rx.cond(FleetState.vehicle_edit_id == "", "Create vehicle", "Save changes"),
                    on_click=FleetState.save_vehicle,
                    is_disabled=FleetState.loading,
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear",
                    on_click=FleetState.clear_vehicle_form,
                    class_name="secondary-button",
                ),
                align="center",
                spacing="2",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def _status_form() -> rx.Component:
    return rx.cond(
        FleetState.status_vehicle_id != "",
        rx.box(
            rx.vstack(
                rx.heading("Change vehicle status", size="3"),
                rx.text(FleetState.status_vehicle_name, class_name="profile-name"),
                rx.select(
                    VEHICLE_STATUSES,
                    value=FleetState.selected_status,
                    on_change=FleetState.set_selected_status,
                    class_name="admin-filter-select",
                ),
                rx.input(
                    id="fleet-status-reason",
                    placeholder="Required reason for status change",
                    class_name="search-input",
                ),
                rx.hstack(
                    rx.button(
                        "Save status",
                        on_click=FleetState.save_vehicle_status,
                        is_disabled=FleetState.loading,
                        class_name="primary-button",
                    ),
                    rx.button(
                        "Cancel",
                        on_click=FleetState.select_vehicle_status("", "", "AVAILABLE"),
                        class_name="secondary-button",
                    ),
                    align="center",
                    spacing="2",
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _alerts_panel() -> rx.Component:
    columns = "minmax(150px, 1fr) minmax(120px, .8fr) minmax(150px, 1fr) minmax(140px, .8fr)"
    return rx.box(
        rx.vstack(
            rx.heading("Expired and upcoming compliance", size="3"),
            rx.text("Compliance records expired or due within 30 days.", class_name="section-subtitle"),
            _table(
                ["Vehicle", "Category", "Reference", "Expiry date"],
                FleetState.expiring_records,
                columns,
                "No expired or soon-to-expire records.",
                lambda row: rx.grid(
                    rx.text(row[0], class_name="table-cell"),
                    rx.text(row[1], class_name="table-cell"),
                    rx.text(row[2], class_name="table-cell"),
                    rx.text(row[3], class_name="table-cell"),
                    grid_template_columns=columns,
                    class_name="table-row",
                ),
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def _history_panel() -> rx.Component:
    return rx.cond(
        FleetState.history_vehicle_name != "",
        rx.box(
            rx.vstack(
                rx.heading("Vehicle history · ", FleetState.history_vehicle_name, size="3"),
                rx.cond(
                    FleetState.history_loading,
                    rx.box(
                        rx.spinner(size="2"),
                        rx.text("Loading vehicle history...", class_name="state-text"),
                        class_name="state-panel",
                    ),
                    rx.cond(
                        FleetState.history_error != "",
                        rx.box(
                            rx.icon("circle-alert", size=18),
                            rx.text(FleetState.history_error, class_name="state-text"),
                            class_name="state-panel state-error",
                        ),
                        rx.vstack(
                            _table(
                                ["Status", "Reason", "Changed by", "Date"],
                                FleetState.history_status_rows,
                                "minmax(150px, 1fr) minmax(190px, 1.3fr) minmax(160px, 1fr) minmax(190px, 1.2fr)",
                                "No status history is available.",
                                lambda row: rx.grid(
                                    rx.text(row[0], class_name="table-cell"),
                                    rx.text(row[1], class_name="table-cell"),
                                    rx.text(row[2], class_name="table-cell"),
                                    rx.text(row[3], class_name="table-cell"),
                                    grid_template_columns="minmax(150px, 1fr) minmax(190px, 1.3fr) minmax(160px, 1fr) minmax(190px, 1.2fr)",
                                    class_name="table-row",
                                ),
                            ),
                            _table(
                                ["Assignment", "Person / outlet", "From", "To", "Reason"],
                                FleetState.history_assignment_rows,
                                "minmax(120px, .8fr) minmax(170px, 1fr) minmax(150px, .9fr) minmax(150px, .9fr) minmax(180px, 1.2fr)",
                                "No assignment history is available.",
                                lambda row: rx.grid(
                                    *[rx.text(row[index], class_name="table-cell") for index in range(5)],
                                    grid_template_columns="minmax(120px, .8fr) minmax(170px, 1fr) minmax(150px, .9fr) minmax(150px, .9fr) minmax(180px, 1.2fr)",
                                    class_name="table-row",
                                ),
                            ),
                            _table(
                                ["Type", "Service date", "Next service", "Cost", "Description"],
                                FleetState.history_maintenance_rows,
                                "minmax(120px, .8fr) minmax(150px, 1fr) minmax(150px, 1fr) minmax(120px, .7fr) minmax(200px, 1.4fr)",
                                "No maintenance history is available.",
                                lambda row: rx.grid(
                                    *[rx.text(row[index], class_name="table-cell") for index in range(5)],
                                    grid_template_columns="minmax(120px, .8fr) minmax(150px, 1fr) minmax(150px, 1fr) minmax(120px, .7fr) minmax(200px, 1.4fr)",
                                    class_name="table-row",
                                ),
                            ),
                            _table(
                                ["Category", "Reference", "Issue date", "Expiry date"],
                                FleetState.history_compliance_rows,
                                "minmax(130px, .8fr) minmax(150px, 1fr) minmax(150px, 1fr) minmax(150px, 1fr)",
                                "No compliance history is available.",
                                lambda row: rx.grid(
                                    *[rx.text(row[index], class_name="table-cell") for index in range(4)],
                                    grid_template_columns="minmax(130px, .8fr) minmax(150px, 1fr) minmax(150px, 1fr) minmax(150px, 1fr)",
                                    class_name="table-row",
                                ),
                            ),
                            align="stretch",
                            spacing="4",
                        ),
                    ),
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _vehicles_page() -> rx.Component:
    columns = (
        "minmax(150px, 1fr) minmax(120px, .8fr) minmax(120px, .8fr) "
        "minmax(110px, .6fr) minmax(130px, .8fr) minmax(160px, .9fr) minmax(230px, 1.4fr)"
    )
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("Vehicle register", class_name="section-title"),
                    rx.text("Manage vehicle details, status, and history.", class_name="section-subtitle"),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                rx.link(
                    rx.button("Manage outlet and driver assignments", class_name="secondary-button"),
                    href="/admin/organisation",
                ),
                align="center",
                class_name="section-heading",
            ),
            _search_toolbar("admin-vehicles"),
            _table(
                ["Registration", "Make", "Model", "Year", "Type", "Status", "Actions"],
                FleetState.records,
                columns,
                "No vehicles match this search and status filter.",
                _vehicle_row,
            ),
            _pagination("admin-vehicles"),
            class_name="content-panel",
        ),
        _vehicle_form(),
        _status_form(),
        _history_panel(),
        _alerts_panel(),
        align="stretch",
        spacing="4",
    )


def _maintenance_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Record maintenance", size="3"),
            rx.select(FleetState.vehicle_options, id="fleet-maintenance-vehicle", class_name="admin-filter-select"),
            rx.select(["SERVICE", "REPAIR"], id="fleet-maintenance-type", class_name="admin-filter-select"),
            rx.input(id="fleet-maintenance-description", placeholder="Description", class_name="search-input"),
            rx.input(id="fleet-maintenance-odometer", type="number", placeholder="Odometer (optional)", class_name="search-input"),
            rx.input(id="fleet-service-date", type="date", class_name="search-input"),
            rx.input(id="fleet-next-service-date", type="date", class_name="search-input"),
            rx.input(id="fleet-maintenance-cost", type="number", step="0.01", placeholder="Cost (KES)", class_name="search-input"),
            rx.button(
                "Save maintenance record",
                on_click=FleetState.create_maintenance,
                is_disabled=FleetState.loading | (FleetState.vehicle_options.length() == 0),
                class_name="primary-button",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def _maintenance_page() -> rx.Component:
    columns = (
        "minmax(160px, 1fr) minmax(120px, .8fr) minmax(130px, .8fr) "
        "minmax(140px, .9fr) minmax(120px, .8fr) minmax(110px, .7fr) "
        "minmax(220px, 1.4fr) minmax(80px, .5fr)"
    )
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.text("Maintenance history", class_name="section-title"),
            rx.text("Add service and repair records; saved records remain append-only.", class_name="section-subtitle"),
            _search_toolbar("admin-maintenance"),
            _table(
                ["Vehicle", "Type", "Service date", "Next service", "Cost (KES)", "Odometer", "Description", "Record"],
                FleetState.records,
                columns,
                "No maintenance records match this search.",
                lambda row: rx.grid(
                    rx.text(row[1], class_name="table-cell"),
                    rx.text(row[2], class_name="table-cell"),
                    rx.text(row[3], class_name="table-cell"),
                    rx.text(row[4], class_name="table-cell"),
                    rx.text(row[5], class_name="table-cell"),
                    rx.text(row[6], class_name="table-cell"),
                    rx.text(row[7], class_name="table-cell"),
                    rx.text(row[0], class_name="table-cell"),
                    grid_template_columns=columns,
                    class_name="table-row",
                ),
            ),
            _pagination("admin-maintenance"),
            class_name="content-panel",
        ),
        _maintenance_form(),
        align="stretch",
        spacing="4",
    )


def _compliance_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Record compliance document", size="3"),
            rx.select(FleetState.vehicle_options, id="fleet-compliance-vehicle", class_name="admin-filter-select"),
            rx.select(
                ["INSURANCE", "INSPECTION", "LICENSING", "COMPLIANCE"],
                id="fleet-compliance-category",
                class_name="admin-filter-select",
            ),
            rx.input(id="fleet-compliance-reference", placeholder="Policy / certificate reference", class_name="search-input"),
            rx.input(id="fleet-compliance-issue-date", type="date", class_name="search-input"),
            rx.input(id="fleet-compliance-expiry-date", type="date", class_name="search-input"),
            rx.text_area(id="fleet-compliance-notes", placeholder="Notes", rows="3", class_name="search-input"),
            rx.button(
                "Save compliance record",
                on_click=FleetState.create_compliance,
                is_disabled=FleetState.loading | (FleetState.vehicle_options.length() == 0),
                class_name="primary-button",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def _compliance_page() -> rx.Component:
    columns = "minmax(160px, 1fr) minmax(130px, .8fr) minmax(160px, 1fr) minmax(150px, .9fr) minmax(150px, .9fr) minmax(220px, 1.4fr)"
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.text("Insurance and inspection compliance", class_name="section-title"),
            rx.text("Compliance records are versioned by adding a new record, not overwriting history.", class_name="section-subtitle"),
            _search_toolbar("admin-compliance"),
            _table(
                ["Vehicle", "Category", "Reference", "Issue date", "Expiry date", "Notes"],
                FleetState.records,
                columns,
                "No compliance records match this search.",
                lambda row: rx.grid(
                    rx.text(row[1], class_name="table-cell"),
                    rx.text(row[2], class_name="table-cell"),
                    rx.text(row[3], class_name="table-cell"),
                    rx.text(row[4], class_name="table-cell"),
                    rx.text(row[5], class_name="table-cell"),
                    rx.text(row[6], class_name="table-cell"),
                    grid_template_columns=columns,
                    class_name="table-row",
                ),
            ),
            _pagination("admin-compliance"),
            class_name="content-panel",
        ),
        _alerts_panel(),
        _compliance_form(),
        align="stretch",
        spacing="4",
    )


def _driver_vehicle_card(row: rx.Var) -> rx.Component:
    return rx.box(
        rx.box(
            rx.box(rx.icon("truck", size=24), class_name="vehicle-card-icon"),
            rx.vstack(
                rx.text("Registration", class_name="vehicle-card-detail-label"),
                rx.text(rx.cond(row[1] == "", "—", row[1]), class_name="vehicle-card-registration"),
                align="start",
                spacing="0",
            ),
            class_name="vehicle-card-header",
        ),
        rx.box(
            *[
                rx.vstack(
                    rx.text(label, class_name="vehicle-card-detail-label"),
                    rx.text(rx.cond(row[index] == "", "—", row[index]), class_name="vehicle-card-detail-value"),
                    align="start",
                    spacing="1",
                )
                for label, index in (
                    ("Make", 2),
                    ("Model", 3),
                    ("Year", 4),
                    ("Type", 5),
                    ("Status", 6),
                )
            ],
            class_name="vehicle-card-details",
        ),
        class_name="vehicle-card",
    )


def _driver_vehicle_page() -> rx.Component:
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.vstack(
                rx.text("Assigned vehicle", class_name="section-title"),
                rx.text("Only vehicles with an active assignment to your driver account are shown.", class_name="section-subtitle"),
                align="start",
                spacing="1",
                class_name="section-heading",
            ),
            rx.cond(
                (~FleetState.loading) & (FleetState.error == ""),
                rx.cond(
                    FleetState.records.length() == 0,
                    rx.box(
                        rx.icon("truck", size=20),
                        rx.text("No vehicle is currently assigned to your account.", class_name="state-text"),
                        class_name="state-panel",
                    ),
                    rx.box(
                        rx.foreach(FleetState.records, _driver_vehicle_card),
                        class_name="vehicle-card-grid",
                    ),
                ),
            ),
            class_name="content-panel",
        ),
        align="stretch",
        spacing="4",
    )


def fleet_management_page(page_key: str) -> rx.Component:
    if page_key == "admin-vehicles":
        return _vehicles_page()
    if page_key == "admin-maintenance":
        return _maintenance_page()
    if page_key == "admin-compliance":
        return _compliance_page()
    return _driver_vehicle_page()
