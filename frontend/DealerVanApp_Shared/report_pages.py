import reflex as rx

from .report_state import ReportingState

REPORT_PAGE_FILTERS = {
    "admin-report-users": {"county", "outlet", "user"},
    "admin-report-lines": {"county", "outlet", "user", "batch"},
    "admin-report-registrations": {"county", "outlet", "user", "batch"},
    "admin-report-trips": {"county", "outlet", "user", "vehicle", "trip"},
    "admin-report-expenses": {"county", "outlet", "user", "vehicle"},
    "admin-report-fleet": {"county", "outlet", "user", "vehicle"},
    "admin-report-maintenance": {"county", "outlet", "user", "vehicle"},
    "admin-report-compliance": {"county", "outlet", "user", "vehicle"},
    "admin-report-incidents": {"county", "outlet", "user", "vehicle"},
    "admin-report-organisation": {"county", "outlet", "user", "vehicle"},
}


def _filter_input(label: str, placeholder: str, value, on_change, input_type: str = "text"):
    return rx.vstack(
        rx.text(label, class_name="stat-label"),
        rx.input(
            type=input_type,
            placeholder=placeholder,
            value=value,
            on_change=on_change,
            class_name="search-input",
        ),
        align="stretch",
        spacing="1",
        class_name="form-field",
    )


def _export_button(label: str, url) -> rx.Component:
    return rx.cond(
        ReportingState.loading | (ReportingState.error != "") | ~ReportingState.has_applied_report,
        rx.button(label, is_disabled=True, class_name="secondary-button"),
        rx.link(rx.button(label, class_name="secondary-button"), href=url, is_external=True),
    )


def _report_table() -> rx.Component:
    return rx.cond(
        ReportingState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading report from Django…", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            ReportingState.error != "",
            rx.box(
                rx.icon("circle-alert", size=20),
                rx.text(ReportingState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                ReportingState.count == 0,
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text("No records match these report filters.", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            rx.foreach(
                                ReportingState.fields,
                                lambda field: rx.text(field, class_name="table-heading"),
                            ),
                            grid_template_columns=ReportingState.table_grid_columns,
                            class_name="table-header",
                        ),
                        rx.foreach(
                            ReportingState.rows,
                            lambda row: rx.grid(
                                rx.foreach(
                                    row,
                                    lambda cell: rx.text(cell, class_name="table-cell"),
                                ),
                                grid_template_columns=ReportingState.table_grid_columns,
                                class_name="table-row",
                            ),
                        ),
                        class_name="table-content",
                        align="stretch",
                    ),
                    class_name="table-scroll",
                ),
            ),
        ),
    )


def reporting_page(page_key: str) -> rx.Component:
    available = REPORT_PAGE_FILTERS[page_key]
    filters = [
        _filter_input("From date", "", ReportingState.date_from, ReportingState.set_date_from, "date"),
        _filter_input("To date", "", ReportingState.date_to, ReportingState.set_date_to, "date"),
    ]
    for key, label, value, setter in (
        ("county", "County ID", ReportingState.county, ReportingState.set_county),
        ("outlet", "Outlet ID", ReportingState.outlet, ReportingState.set_outlet),
        ("user", "User ID", ReportingState.user, ReportingState.set_user),
        ("vehicle", "Vehicle ID", ReportingState.vehicle, ReportingState.set_vehicle),
        ("batch", "SIM batch ID", ReportingState.batch, ReportingState.set_batch),
        ("trip", "Trip ID", ReportingState.trip, ReportingState.set_trip),
    ):
        if key in available:
            filters.append(_filter_input(label, label, value, setter))
    return rx.vstack(
        rx.box(
            rx.vstack(
                rx.text("Report filters", class_name="section-title"),
                rx.text(
                    "Use date ranges and record IDs to narrow the live report.",
                    class_name="section-subtitle",
                ),
                rx.grid(
                    *filters,
                    class_name="form-grid",
                ),
                rx.hstack(
                    rx.button(
                        rx.cond(ReportingState.loading, "Loading…", "Apply filters"),
                        on_click=ReportingState.fetch_report,
                        is_disabled=ReportingState.loading,
                        class_name="primary-button",
                    ),
                    _export_button("CSV", ReportingState.csv_url),
                    _export_button("XLSX", ReportingState.xlsx_url),
                    _export_button("PDF", ReportingState.pdf_url),
                    rx.spacer(),
                    rx.text(ReportingState.count, " records", class_name="pagination-label"),
                    align="center",
                    class_name="table-toolbar",
                ),
                align="stretch",
                spacing="4",
            ),
            class_name="content-panel",
        ),
        rx.box(_report_table(), class_name="content-panel"),
        align="stretch",
        spacing="5",
    )
