import reflex as rx

from .batch_pages import box_admin_page, my_boxes_panel
from .batch_state import BoxState
from .line_state import LineState

LINE_COLUMNS = (
    "44px minmax(150px, 1fr) minmax(110px, .7fr) minmax(180px, 1.2fr) "
    "minmax(170px, 1.1fr) minmax(170px, 1.1fr) minmax(250px, 1.7fr)"
)


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            LineState.loading,
            rx.box(
                rx.spinner(size="2"),
                rx.text("Loading SIM operations...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            LineState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(LineState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            LineState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(LineState.success, class_name="state-text"),
                class_name="state-panel state-success",
            ),
        ),
        align="stretch",
        spacing="2",
    )


def _status_pill(row: rx.Var) -> rx.Component:
    return rx.box(rx.text(row[7]), class_name="status-badge line-status line-status-" + row[2])


def _line_row(row: rx.Var, page_key: str) -> rx.Component:
    if page_key == "admin-lines":
        actions = rx.hstack(
            rx.cond(
                row[2] == "IN_STOCK",
                rx.button(
                    "Allocate",
                    on_click=LineState.select_line_action(row[0], row[1], "allocate"),
                    class_name="secondary-button",
                ),
                rx.cond(
                    (row[2] == "ALLOCATED") | (row[2] == "REGISTERED"),
                    rx.button(
                        "Transfer",
                        on_click=LineState.select_line_action(row[0], row[1], "transfer"),
                        class_name="secondary-button",
                    ),
                    rx.text("—", class_name="table-cell"),
                ),
            ),
            rx.button(
                "History",
                on_click=LineState.load_history(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.cond(
                row[2] != "DEACTIVATED",
                rx.button(
                    "Deactivate",
                    on_click=LineState.deactivate_line(row[0], row[1]),
                    class_name="secondary-button",
                ),
            ),
            align="center",
            spacing="2",
        )
        return rx.grid(
            rx.cond(
                row[2] == "IN_STOCK",
                rx.input(
                    type="checkbox",
                    value=row[0],
                    checked=LineState.selected_line_ids.contains(row[0]),
                    on_change=LineState.toggle_line_selection,
                    aria_label="Select SIM for bulk allocation",
                ),
                rx.text("—", class_name="table-cell"),
            ),
            rx.text(row[1], class_name="table-cell serial-cell"),
            _status_pill(row),
            rx.text(row[3], class_name="table-cell"),
            rx.text(row[4], class_name="table-cell"),
            rx.text(row[6], class_name="table-cell"),
            actions,
            grid_template_columns=LINE_COLUMNS,
            class_name="table-row line-table-row",
        )

    return rx.grid(
        rx.text(row[1], class_name="table-cell serial-cell"),
        _status_pill(row),
        rx.text(row[3], class_name="table-cell"),
        rx.text(row[5], class_name="table-cell"),
        rx.cond(
            row[2] == "ALLOCATED",
            rx.button(
                "Sell",
                on_click=LineState.select_registration_line(row[1]),
                class_name="secondary-button",
            ),
            rx.text("—", class_name="table-cell"),
        ),
        grid_template_columns="minmax(170px, 1fr) minmax(120px, .7fr) minmax(200px, 1.2fr) minmax(190px, 1.2fr) minmax(110px, .7fr)",
        class_name="table-row",
    )


def _line_table(page_key: str) -> rx.Component:
    ambassador_page = page_key in ("ambassador-lines", "ambassador-registration")
    if ambassador_page:
        headers = ["Serial number", "Status", "Box", "Sold on", ""]
        grid_columns = (
            "minmax(170px, 1fr) minmax(120px, .7fr) minmax(200px, 1.2fr) "
            "minmax(190px, 1.2fr) minmax(110px, .7fr)"
        )
    else:
        headers = ["", "Serial number", "Status", "Box", "Allocated to", "Updated", "Actions"]
        grid_columns = LINE_COLUMNS

    return rx.box(
        rx.hstack(
            rx.input(
                placeholder="Search serial number or box",
                value=LineState.search,
                on_change=LineState.set_search,
                class_name="search-input",
            ),
            rx.select(
                ["All statuses", "Not sold yet", "Sold"]
                if ambassador_page
                else ["All statuses", "In stock", "Allocated", "Sold", "Deactivated"],
                value=LineState.status_filter,
                on_change=LineState.set_status_filter,
                class_name="admin-filter-select",
            ),
            rx.select(
                LineState.batch_filter_options,
                value=LineState.inventory_batch_filter,
                on_change=LineState.set_inventory_batch_filter,
                class_name="admin-filter-select",
            ),
            rx.button(
                "Search",
                on_click=LineState.load_page(page_key, 1),
                is_disabled=LineState.loading,
                class_name="secondary-button",
            ),
            rx.button(
                "Refresh",
                on_click=LineState.load_page(page_key, LineState.page_number),
                is_disabled=LineState.loading,
                class_name="secondary-button",
            ),
            align="center",
            class_name="table-toolbar line-toolbar",
        ),
        _feedback(),
        rx.cond(
            LineState.loading,
            rx.box(
                rx.spinner(size="3"),
                rx.text("Loading SIM inventory...", class_name="state-text"),
                class_name="state-panel",
            ),
            rx.cond(
                LineState.error != "",
                rx.box(
                    rx.icon("circle-alert", size=20),
                    rx.text(LineState.error, class_name="state-text"),
                    class_name="state-panel state-error",
                ),
                rx.cond(
                    (LineState.lines.length() == 0),
                    rx.box(
                        rx.icon("inbox", size=20),
                        rx.text(
                            "No SIM lines match this search and status filter.",
                            class_name="state-text",
                        ),
                        class_name="state-panel",
                    ),
                    rx.box(
                        rx.vstack(
                            rx.grid(
                                *[
                                    rx.text(header, class_name="table-heading")
                                    for header in headers
                                ],
                                grid_template_columns=grid_columns,
                                class_name="table-header",
                            ),
                            rx.foreach(
                                LineState.lines,
                                lambda row: _line_row(row, page_key),
                            ),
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
            rx.text(
                "Matching records: ",
                LineState.total_records,
                class_name="pagination-label",
            ),
            rx.spacer(),
            rx.button(
                "Previous",
                on_click=LineState.load_page(page_key, LineState.page_number - 1),
                is_disabled=(LineState.page_number <= 1) | LineState.loading,
                class_name="secondary-button",
            ),
            rx.text(
                "Page ",
                LineState.page_number,
                class_name="pagination-label",
            ),
            rx.button(
                "Next",
                on_click=LineState.load_page(page_key, LineState.page_number + 1),
                is_disabled=(~LineState.has_next) | LineState.loading,
                class_name="secondary-button",
            ),
            align="center",
            class_name="pagination-bar",
        ),
        class_name="content-panel",
    )


def _batch_inventory_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Add loose SIMs to a box", size="3"),
            rx.text(
                "For cards that aren't in a serial range. Enter one serial per line, or separate them with commas. "
                "Nothing is added if any serial already exists.",
                class_name="section-subtitle",
            ),
            rx.select(
                LineState.batch_options,
                value=LineState.selected_batch,
                on_change=LineState.set_selected_batch,
                id="line-batch-select",
                class_name="admin-filter-select",
            ),
            rx.text_area(
                id="line-serial-list",
                placeholder="SIM serial number\nSIM serial number",
                rows="6",
                class_name="search-input line-textarea",
            ),
            rx.button(
                "Add lines",
                on_click=LineState.create_lines,
                is_disabled=LineState.loading | (LineState.batch_options.length() == 0),
                class_name="primary-button",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def _allocation_form() -> rx.Component:
    return rx.cond(
        LineState.selected_line_id != "",
        rx.box(
            rx.vstack(
                rx.heading("Allocate or transfer a line", size="3"),
                rx.text(
                    LineState.selected_line_serial,
                    class_name="profile-name",
                ),
                rx.select(
                    LineState.ambassador_options,
                    value=LineState.selected_ambassador,
                    on_change=LineState.set_selected_ambassador,
                    class_name="admin-filter-select",
                ),
                rx.input(
                    id="line-action-reason",
                    placeholder="Optional reason for allocation/transfer",
                    class_name="search-input",
                ),
                rx.hstack(
                    rx.button(
                        rx.cond(
                            LineState.selected_line_action == "allocate",
                            "Allocate line",
                            "Transfer line",
                        ),
                        on_click=LineState.save_line_action,
                        is_disabled=LineState.loading | (LineState.selected_ambassador == ""),
                        class_name="primary-button",
                    ),
                    rx.button(
                        "Cancel",
                        on_click=LineState.clear_line_action,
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


def _bulk_allocation_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Bulk allocate selected SIMs", size="3"),
            rx.text(
                "Select in-stock lines in the table, then assign them together. Selection is retained while paging or filtering.",
                class_name="section-subtitle",
            ),
            rx.select(
                LineState.ambassador_options,
                value=LineState.bulk_ambassador,
                on_change=LineState.set_bulk_ambassador,
                class_name="admin-filter-select",
            ),
            rx.input(
                id="line-bulk-reason",
                placeholder="Optional reason for this allocation",
                class_name="search-input",
            ),
            rx.hstack(
                rx.button(
                    "Allocate selected SIMs",
                    on_click=LineState.bulk_allocate_lines,
                    is_disabled=(
                        LineState.loading
                        | (LineState.selected_line_ids.length() == 0)
                        | (LineState.bulk_ambassador == "")
                    ),
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear selection",
                    on_click=LineState.clear_line_selection,
                    is_disabled=(LineState.selected_line_ids.length() == 0),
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


def _allocation_history() -> rx.Component:
    columns = "minmax(150px, 1fr) minmax(150px, 1fr) minmax(180px, 1.2fr) minmax(180px, 1.2fr) minmax(180px, 1.2fr)"
    return rx.cond(
        (LineState.history_serial != "") | (LineState.history_error != ""),
        rx.box(
            rx.vstack(
                rx.heading("Allocation history · ", LineState.history_serial, size="3"),
                rx.cond(
                    LineState.history_loading,
                    rx.box(
                        rx.spinner(size="2"),
                        rx.text("Loading allocation history...", class_name="state-text"),
                        class_name="state-panel",
                    ),
                    rx.cond(
                        LineState.history_error != "",
                        rx.box(
                            rx.icon("circle-alert", size=17),
                            rx.text(LineState.history_error, class_name="state-text"),
                            class_name="state-panel state-error",
                        ),
                        rx.cond(
                            (LineState.history_rows.length() == 0),
                            rx.box(
                                rx.text("No allocation history is available.", class_name="state-text"),
                                class_name="state-panel",
                            ),
                            rx.box(
                                rx.vstack(
                                    rx.grid(
                                        rx.text("Ambassador", class_name="table-heading"),
                                        rx.text("Allocated by", class_name="table-heading"),
                                        rx.text("From", class_name="table-heading"),
                                        rx.text("To", class_name="table-heading"),
                                        rx.text("Reason", class_name="table-heading"),
                                        grid_template_columns=columns,
                                        class_name="table-header",
                                    ),
                                    rx.foreach(
                                        LineState.history_rows,
                                        lambda row: rx.grid(
                                            rx.text(row[0], class_name="table-cell"),
                                            rx.text(row[1], class_name="table-cell"),
                                            rx.text(row[2], class_name="table-cell"),
                                            rx.text(row[3], class_name="table-cell"),
                                            rx.text(row[4], class_name="table-cell"),
                                            grid_template_columns=columns,
                                            class_name="table-row",
                                        ),
                                    ),
                                    align="stretch",
                                    spacing="0",
                                    class_name="table-content",
                                ),
                                class_name="table-scroll",
                            ),
                        ),
                    ),
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
    )


def _ambassador_registration() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.vstack(
                rx.vstack(
                    rx.text("SIM serial number", class_name="field-label"),
                    rx.hstack(
                        rx.input(
                            id="line-registration-serial",
                            placeholder="Scan or type the serial",
                            value=LineState.registration_serial,
                            on_change=LineState.set_registration_serial,
                            input_mode="numeric",
                            auto_complete="off",
                            auto_focus=True,
                            class_name="login-input serial-input",
                        ),
                        rx.cond(
                            BoxState.scan_target == "sell",
                            rx.button(
                                rx.icon("x", size=16),
                                "Stop",
                                on_click=BoxState.stop_scan,
                                class_name="secondary-button scan-button",
                            ),
                            rx.button(
                                rx.icon("scan-barcode", size=16),
                                "Scan",
                                on_click=BoxState.start_scan("sell"),
                                class_name="secondary-button scan-button",
                            ),
                        ),
                        spacing="2",
                        width="100%",
                    ),
                    rx.box(id="box-scanner-preview", class_name="scanner-preview"),
                    rx.cond(BoxState.scan_message != "", rx.text(BoxState.scan_message, class_name="field-hint")),
                    spacing="1",
                    align="stretch",
                    width="100%",
                ),
                rx.grid(
                    rx.vstack(
                        rx.text("Customer name", class_name="field-label"),
                        rx.input(
                            id="line-customer-name",
                            placeholder="e.g. Wanjiru Kamau",
                            auto_complete="off",
                            class_name="login-input",
                        ),
                        spacing="1",
                        align="stretch",
                    ),
                    rx.vstack(
                        rx.text("Customer phone", class_name="field-label"),
                        rx.input(
                            id="line-customer-phone",
                            placeholder="e.g. 0712 345 678",
                            type="tel",
                            auto_complete="off",
                            class_name="login-input",
                        ),
                        spacing="1",
                        align="stretch",
                    ),
                    columns=rx.breakpoints(initial="1", sm="2"),
                    spacing="4",
                    width="100%",
                ),
                rx.el.label(
                    rx.el.input(type="checkbox", id="line-activation-confirmed", class_name="line-activation-checkbox"),
                    rx.text("The SIM is activated and working", class_name="state-text"),
                    class_name="activation-check",
                ),
                rx.cond(
                    LineState.error != "",
                    rx.box(rx.icon("circle-alert", size=17), rx.text(LineState.error), class_name="dialog-error"),
                ),
                rx.button(
                    rx.icon("badge-check", size=17),
                    rx.cond(LineState.loading, "Saving…", "Mark as sold"),
                    on_click=LineState.submit_registration,
                    is_disabled=LineState.loading,
                    class_name="primary-button sell-button",
                ),
                align="stretch",
                spacing="4",
            ),
            class_name="content-panel sell-panel",
        ),
        my_boxes_panel(),
        align="stretch",
        spacing="4",
    )


def line_management_page(page_key: str) -> rx.Component:
    if page_key == "admin-batches":
        return box_admin_page()
    if page_key == "ambassador-lines":
        return rx.vstack(my_boxes_panel(), _line_table(page_key), align="stretch", spacing="4")
    if page_key == "ambassador-registration":
        return _ambassador_registration()
    if page_key == "admin-lines":
        return rx.vstack(
            _line_table(page_key),
            _bulk_allocation_form(),
            _batch_inventory_form(),
            _allocation_form(),
            _allocation_history(),
            align="stretch",
            spacing="4",
        )
    return _line_table(page_key)
