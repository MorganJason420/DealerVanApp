import reflex as rx

from .operations_state import OperationsState


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            OperationsState.loading,
            rx.box(
                rx.spinner(size="2"),
                rx.text("Loading operational records...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            OperationsState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(OperationsState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            OperationsState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(OperationsState.success, class_name="state-text"),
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
        OperationsState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading records...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            OperationsState.error != "",
            rx.box(
                rx.icon("circle-alert", size=20),
                rx.text(OperationsState.error, class_name="state-text"),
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


def _toolbar(page_key: str) -> rx.Component:
    return rx.hstack(
        rx.input(
            placeholder="Search reference, route, vehicle, or description",
            value=OperationsState.search,
            on_change=OperationsState.set_search,
            class_name="search-input",
        ),
        rx.button(
            "Search",
            on_click=OperationsState.load_page(page_key, 1),
            is_disabled=OperationsState.loading,
            class_name="secondary-button",
        ),
        rx.button(
            "Refresh",
            on_click=OperationsState.load_page(page_key, OperationsState.page_number),
            is_disabled=OperationsState.loading,
            class_name="secondary-button",
        ),
        align="center",
        class_name="table-toolbar line-toolbar",
    )


def _pagination(page_key: str) -> rx.Component:
    return rx.hstack(
        rx.text("Matching records: ", OperationsState.total_records, class_name="pagination-label"),
        rx.spacer(),
        rx.button(
            "Previous",
            on_click=OperationsState.load_page(page_key, OperationsState.page_number - 1),
            is_disabled=(OperationsState.page_number <= 1) | OperationsState.loading,
            class_name="secondary-button",
        ),
        rx.text("Page ", OperationsState.page_number, class_name="pagination-label"),
        rx.button(
            "Next",
            on_click=OperationsState.load_page(page_key, OperationsState.page_number + 1),
            is_disabled=(~OperationsState.has_next) | OperationsState.loading,
            class_name="secondary-button",
        ),
        align="center",
        class_name="pagination-bar",
    )


def _trip_row(row: rx.Var, admin_page: bool) -> rx.Component:
    columns = (
        "minmax(130px, .8fr) minmax(150px, 1fr) minmax(140px, .9fr) "
        "minmax(130px, .8fr) minmax(190px, 1.2fr) minmax(180px, 1.2fr) "
        "minmax(120px, .8fr) minmax(120px, .8fr) minmax(230px, 1.5fr)"
    )
    cells = [
        rx.text(row[1], class_name="table-cell"),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[3], class_name="table-cell"),
        rx.text(row[4], class_name="table-cell"),
        rx.text(row[5], class_name="table-cell"),
        rx.text(row[6], class_name="table-cell"),
        rx.text(row[7], class_name="table-cell"),
        rx.text(row[8] + " / " + row[9], class_name="table-cell"),
    ]
    if admin_page:
        actions = rx.hstack(
            rx.button(
                "Stops",
                on_click=OperationsState.load_stops(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.button(
                "History",
                on_click=OperationsState.load_trip_history(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.cond(
                row[7] == "IN_PROGRESS",
                rx.button(
                    "Intervene",
                    on_click=OperationsState.trip_action(row[0], "intervene"),
                    class_name="secondary-button",
                ),
                rx.cond(
                (row[7] == "ASSIGNED") | (row[7] == "SCHEDULED"),
                rx.button(
                    "Cancel",
                    on_click=OperationsState.trip_action(row[0], "cancel"),
                    class_name="secondary-button",
                ),
                rx.text("No admin action", class_name="table-cell"),
                ),
            ),
            align="center",
            spacing="2",
        )
    else:
        actions = rx.hstack(
            rx.button(
                "Stops",
                on_click=OperationsState.load_stops(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.button(
                "History",
                on_click=OperationsState.load_trip_history(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.cond(
                row[7] == "IN_PROGRESS",
                rx.hstack(
                    rx.button(
                        "Complete",
                        on_click=OperationsState.trip_action(row[0], "complete"),
                        class_name="primary-button",
                    ),
                    rx.button(
                        "Abort",
                        on_click=OperationsState.trip_action(row[0], "abort"),
                        class_name="secondary-button",
                    ),
                    spacing="2",
                ),
                rx.cond(
                    (row[7] == "ASSIGNED") | (row[7] == "SCHEDULED"),
                    rx.button(
                        "Start",
                        on_click=OperationsState.trip_action(row[0], "start"),
                        class_name="primary-button",
                    ),
                    rx.text("No trip action", class_name="table-cell"),
                ),
            ),
            align="center",
            spacing="2",
        )
    return rx.grid(
        *cells,
        actions,
        grid_template_columns=columns,
        class_name="table-row",
    )


def _trip_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Create and assign a trip", size="3"),
            rx.input(id="ops-trip-reference", placeholder="Trip reference", class_name="search-input"),
            rx.select(OperationsState.driver_options, id="ops-trip-driver", class_name="admin-filter-select"),
            rx.select(OperationsState.vehicle_options, id="ops-trip-vehicle", class_name="admin-filter-select"),
            rx.select(OperationsState.outlet_options, id="ops-trip-outlet", class_name="admin-filter-select"),
            rx.input(id="ops-trip-origin", placeholder="Origin", class_name="search-input"),
            rx.input(id="ops-trip-destination", placeholder="Destination", class_name="search-input"),
            rx.text_area(
                id="ops-trip-purpose",
                placeholder="Trip purpose",
                rows="3",
                class_name="search-input",
            ),
            rx.input(id="ops-trip-date", type="date", class_name="search-input"),
            rx.button(
                "Create trip",
                on_click=OperationsState.create_trip,
                is_disabled=OperationsState.loading
                | (OperationsState.driver_options.length() == 0)
                | (OperationsState.vehicle_options.length() == 0)
                | (OperationsState.outlet_options.length() == 0),
                class_name="primary-button",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def _trip_stops(admin_page: bool) -> rx.Component:
    columns = "minmax(70px, .5fr) minmax(160px, 1fr) minmax(220px, 1.4fr) minmax(200px, 1.2fr) minmax(220px, 1.3fr)"

    def row_builder(row: rx.Var) -> rx.Component:
        base = [
            rx.text(row[1], class_name="table-cell"),
            rx.text(row[2], class_name="table-cell"),
            rx.text(row[3], class_name="table-cell"),
            rx.text(
                rx.cond(row[4] == "", "Not arrived", row[4])
                + " / "
                + rx.cond(row[5] == "", "Not departed", row[5]),
                class_name="table-cell",
            ),
        ]
        if admin_page:
            action = rx.text("Planned stop", class_name="table-cell")
        else:
            action = rx.cond(
                row[4] == "",
                rx.button(
                    "Record arrival",
                    on_click=OperationsState.stop_action(row[0], "arrive"),
                    class_name="secondary-button",
                ),
                rx.cond(
                    row[5] == "",
                    rx.button(
                        "Record departure",
                        on_click=OperationsState.stop_action(row[0], "depart"),
                        class_name="secondary-button",
                    ),
                    rx.text("Stop complete", class_name="table-cell"),
                ),
            )
        return rx.grid(
            *base,
            action,
            grid_template_columns=columns,
            class_name="table-row",
        )

    return rx.cond(
        OperationsState.selected_trip_id != "",
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.vstack(
                        rx.heading(
                            "Stops · ",
                            OperationsState.selected_trip_reference,
                            size="3",
                        ),
                        rx.text(
                            "Planned stops and Driver arrival/departure records.",
                            class_name="section-subtitle",
                        ),
                        spacing="1",
                        align="start",
                    ),
                    rx.spacer(),
                    rx.button(
                        "Refresh stops",
                        on_click=OperationsState.load_stops(
                            OperationsState.selected_trip_id,
                            OperationsState.selected_trip_reference,
                        ),
                        class_name="secondary-button",
                    ),
                    align="center",
                    class_name="section-heading",
                ),
                _table(
                    ["#", "Location", "Notes", "Arrival / departure", "Action"],
                    OperationsState.stop_records,
                    columns,
                    "No stops have been added to this trip.",
                    row_builder,
                ),
                rx.cond(
                    admin_page,
                    rx.vstack(
                        rx.heading("Add a planned stop", size="3"),
                        rx.input(
                            id="ops-stop-sequence",
                            type="number",
                            min="1",
                            placeholder="Stop sequence",
                            class_name="search-input",
                        ),
                        rx.input(
                            id="ops-stop-location",
                            placeholder="Stop location",
                            class_name="search-input",
                        ),
                        rx.text_area(
                            id="ops-stop-notes",
                            placeholder="Notes (optional)",
                            rows="2",
                            class_name="search-input",
                        ),
                        rx.button(
                            "Add stop",
                            on_click=OperationsState.create_stop,
                            is_disabled=OperationsState.loading,
                            class_name="primary-button",
                        ),
                        align="stretch",
                        spacing="3",
                    ),
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _trip_history() -> rx.Component:
    columns = (
        "minmax(160px, .9fr) minmax(140px, .8fr) minmax(140px, .8fr) "
        "minmax(220px, 1.3fr) minmax(150px, .9fr) minmax(180px, 1.1fr)"
    )
    return rx.cond(
        (OperationsState.selected_trip_id != "") & (OperationsState.trip_history_rows.length() > 0),
        rx.box(
            rx.vstack(
                rx.heading(
                    "Trip history · ",
                    OperationsState.selected_trip_reference,
                    size="3",
                ),
                _table(
                    ["Action", "From", "To", "Reason", "Actor", "Date"],
                    OperationsState.trip_history_rows,
                    columns,
                    "No trip status history is available.",
                    lambda row: rx.grid(
                        *[rx.text(row[index], class_name="table-cell") for index in range(6)],
                        grid_template_columns=columns,
                        class_name="table-row",
                    ),
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _incident_row(row: rx.Var, admin_page: bool) -> rx.Component:
    columns = (
        "minmax(130px, .8fr) minmax(160px, 1fr) minmax(120px, .8fr) "
        "minmax(150px, .9fr) minmax(130px, .8fr) minmax(150px, .9fr) "
        "minmax(180px, 1.1fr) minmax(240px, 1.5fr) minmax(220px, 1.4fr)"
    )
    action = rx.hstack(
        rx.button(
            "History",
            on_click=OperationsState.load_incident_history(row[0], row[1]),
            class_name="secondary-button",
        ),
        rx.button(
            "Attachments",
            on_click=OperationsState.load_incident_attachments(row[0], row[1]),
            class_name="secondary-button",
        ),
        rx.cond(
            admin_page,
            rx.button(
                "Update status",
                on_click=OperationsState.update_incident_status(row[0]),
                class_name="secondary-button",
            ),
            rx.text("Reported by you", class_name="table-cell"),
        ),
        align="center",
        spacing="2",
    )
    return rx.grid(
        rx.text(row[1], class_name="table-cell"),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[3], class_name="table-cell"),
        rx.text(row[4], class_name="table-cell"),
        rx.text(row[5], class_name="table-cell"),
        rx.text(row[6], class_name="table-cell"),
        rx.text(row[7], class_name="table-cell"),
        rx.text(rx.cond(row[8] == "true", "Serious", "Standard"), class_name="table-cell"),
        action,
        grid_template_columns=columns,
        class_name="table-row",
    )


def _incident_history() -> rx.Component:
    columns = "minmax(140px, .8fr) minmax(240px, 1.4fr) minmax(170px, 1fr) minmax(190px, 1.2fr)"
    return rx.cond(
        OperationsState.selected_incident_id != "",
        rx.box(
            rx.vstack(
                rx.heading(
                    "Incident history · ",
                    OperationsState.selected_incident_vehicle,
                    size="3",
                ),
                _table(
                    ["Status", "Action", "Actor", "Date"],
                    OperationsState.incident_history_rows,
                    columns,
                    "No incident status history is available.",
                    lambda row: rx.grid(
                        *[rx.text(row[index], class_name="table-cell") for index in range(4)],
                        grid_template_columns=columns,
                        class_name="table-row",
                    ),
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _incident_attachments() -> rx.Component:
    columns = (
        "minmax(190px, 1fr) minmax(180px, 1fr) minmax(150px, .8fr) "
        "minmax(140px, .8fr) minmax(180px, 1fr) minmax(140px, .8fr)"
    )
    return rx.cond(
        OperationsState.selected_incident_id != "",
        rx.box(
            rx.vstack(
                rx.heading(
                    "Attachments · ",
                    OperationsState.selected_incident_vehicle,
                    size="3",
                ),
                _table(
                    ["Title", "Filename", "Category", "Size (bytes)", "MIME type", "Uploaded", "Download"],
                    OperationsState.incident_attachment_rows,
                    columns + " minmax(140px, .8fr)",
                    "No attachments are available for this incident.",
                    lambda row: rx.grid(
                        rx.text(row[1], class_name="table-cell"),
                        rx.text(row[2], class_name="table-cell"),
                        rx.text(row[3], class_name="table-cell"),
                        rx.text(row[4], class_name="table-cell"),
                        rx.text(row[5], class_name="table-cell"),
                        rx.text(row[6], class_name="table-cell"),
                        rx.button(
                            "Download",
                            on_click=OperationsState.download_incident_attachment(row[0], row[2]),
                            class_name="secondary-button",
                        ),
                        grid_template_columns=columns + " minmax(140px, .8fr)",
                        class_name="table-row",
                    ),
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _incident_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Report a vehicle incident", size="3"),
            rx.select(
                OperationsState.vehicle_options,
                id="ops-incident-vehicle",
                class_name="admin-filter-select",
            ),
            rx.select(
                ["ACCIDENT", "BREAKDOWN", "DAMAGE", "THEFT", "OTHER"],
                id="ops-incident-type",
                class_name="admin-filter-select",
            ),
            rx.input(
                id="ops-incident-time",
                type="datetime-local",
                class_name="search-input",
            ),
            rx.input(
                id="ops-incident-location",
                placeholder="Incident location",
                class_name="search-input",
            ),
            rx.text_area(
                id="ops-incident-description",
                placeholder="Describe what happened",
                rows="4",
                class_name="search-input",
            ),
            rx.checkbox("Serious incident", id="ops-incident-serious"),
            rx.input(
                id="ops-incident-file",
                type="file",
                accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx",
                class_name="search-input",
            ),
            rx.text(
                "Optional attachment: PDF, JPG, PNG, DOCX, or XLSX; maximum 10 MB.",
                class_name="section-subtitle",
            ),
            rx.button(
                "Submit incident report",
                on_click=OperationsState.report_incident,
                is_disabled=OperationsState.loading | (OperationsState.vehicle_options.length() == 0),
                class_name="primary-button",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def operations_page(page_key: str) -> rx.Component:
    admin_page = page_key.startswith("admin-")
    incident_page = "incident" in page_key
    title = "Incident management" if incident_page and admin_page else (
        "My incidents" if incident_page else ("Trip operations" if admin_page else "Assigned trips")
    )
    description = (
        "Review vehicle incident reports and record status changes."
        if incident_page and admin_page
        else (
            "Report incidents for vehicles assigned to you."
            if incident_page
            else (
                "Create trip assignments, manage stops, and review trip history."
                if admin_page
                else "Start assigned trips, record odometers, and update planned stops."
            )
        )
    )
    page_table_key = "admin-incidents" if incident_page and admin_page else (
        "driver-incidents" if incident_page else ("admin-trips" if admin_page else "driver-trips")
    )
    records_panel = rx.box(
        rx.hstack(
            rx.vstack(
                rx.text(title, class_name="section-title"),
                rx.text(description, class_name="section-subtitle"),
                align="start",
                spacing="1",
            ),
            rx.spacer(),
            rx.button(
                "Refresh",
                on_click=OperationsState.load_page(page_table_key, OperationsState.page_number),
                is_disabled=OperationsState.loading,
                class_name="secondary-button",
            ),
            align="center",
            class_name="section-heading",
        ),
        _toolbar(page_table_key),
        _table(
            (
                ["Vehicle", "Type", "Reporter", "Status", "Location", "Occurred", "Description", "Severity", "Action"]
                if incident_page
                else ["Reference", "Driver", "Vehicle", "Outlet", "Route", "Date", "Status", "Odometer", "Actions"]
            ),
            OperationsState.records,
            (
                "minmax(130px, .8fr) minmax(160px, 1fr) minmax(120px, .8fr) "
                "minmax(150px, .9fr) minmax(130px, .8fr) minmax(150px, .9fr) "
                "minmax(180px, 1.1fr) minmax(240px, 1.5fr) minmax(220px, 1.4fr)"
            )
            if incident_page
            else (
                "minmax(130px, .8fr) minmax(150px, 1fr) minmax(140px, .9fr) "
                "minmax(130px, .8fr) minmax(190px, 1.2fr) minmax(180px, 1.2fr) "
                "minmax(120px, .8fr) minmax(120px, .8fr) minmax(230px, 1.5fr)"
            ),
            "No incidents have been reported." if incident_page else "No trips match your search.",
            (lambda row: _incident_row(row, admin_page))
            if incident_page
            else (lambda row: _trip_row(row, admin_page)),
        ),
        _pagination(page_table_key),
        class_name="content-panel",
    )
    sections = [_feedback(), records_panel]
    if not incident_page and admin_page:
        sections.extend([_trip_form(), _trip_stops(admin_page=True), _trip_history()])
    elif not incident_page:
        sections.extend([_trip_stops(admin_page=False), _trip_history()])
    elif not admin_page:
        sections.extend([_incident_form(), _incident_history(), _incident_attachments()])
    else:
        sections.extend([_incident_history(), _incident_attachments()])
    return rx.vstack(*sections, align="stretch", spacing="4")
