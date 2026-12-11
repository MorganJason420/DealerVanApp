import reflex as rx

from .line_state import LineState

LINE_COLUMNS = (
    "44px minmax(150px, 1fr) minmax(110px, .7fr) minmax(180px, 1.2fr) "
    "minmax(170px, 1.1fr) minmax(170px, 1.1fr) minmax(250px, 1.7fr)"
)
BATCH_COLUMNS = "minmax(180px, 1.3fr) minmax(160px, 1fr) minmax(210px, 1.6fr) minmax(120px, .8fr)"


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
            rx.text(row[1], class_name="table-cell"),
            rx.text(row[2], class_name="table-cell"),
            rx.text(row[3], class_name="table-cell"),
            rx.text(row[4], class_name="table-cell"),
            rx.text(row[6], class_name="table-cell"),
            actions,
            grid_template_columns=LINE_COLUMNS,
            class_name="table-row line-table-row",
        )

    return rx.grid(
        rx.text(row[1], class_name="table-cell"),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[3], class_name="table-cell"),
        rx.text(row[5], class_name="table-cell"),
        rx.cond(
            row[2] == "ALLOCATED",
            rx.button(
                "Register",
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
        headers = ["Serial number", "Status", "Batch", "Activated", "Action"]
        grid_columns = (
            "minmax(170px, 1fr) minmax(120px, .7fr) minmax(200px, 1.2fr) "
            "minmax(190px, 1.2fr) minmax(110px, .7fr)"
        )
    else:
        headers = ["Select", "Serial number", "Status", "Batch", "Allocated to", "Updated", "Actions"]
        grid_columns = LINE_COLUMNS

    return rx.box(
        rx.hstack(
            rx.input(
                placeholder="Search serial number or batch",
                value=LineState.search,
                on_change=LineState.set_search,
                class_name="search-input",
            ),
            rx.select(
                ["All statuses", "IN_STOCK", "ALLOCATED", "REGISTERED", "DEACTIVATED"],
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


def _batch_row(row: rx.Var) -> rx.Component:
    return rx.grid(
        rx.text(row[1], class_name="table-cell"),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[3], class_name="table-cell"),
        rx.hstack(
            rx.button(
                "Edit",
                on_click=LineState.edit_batch(row[0], row[1], row[2], row[3]),
                class_name="secondary-button",
            ),
            align="center",
        ),
        grid_template_columns=BATCH_COLUMNS,
        class_name="table-row",
    )


def _batch_page() -> rx.Component:
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.vstack(
                rx.heading(
                    rx.cond(LineState.batch_edit_id == "", "Create SIM batch", "Edit SIM batch"),
                    size="3",
                ),
                rx.input(
                    id="line-batch-name",
                    placeholder="Batch name",
                    class_name="search-input",
                ),
                rx.input(
                    id="line-batch-reference",
                    placeholder="Batch reference",
                    class_name="search-input",
                ),
                rx.text_area(
                    id="line-batch-notes",
                    placeholder="Optional notes",
                    rows="3",
                    class_name="search-input line-textarea",
                ),
                rx.hstack(
                    rx.button(
                        rx.cond(LineState.batch_edit_id == "", "Create batch", "Save changes"),
                        on_click=LineState.create_batch,
                        is_disabled=LineState.loading,
                        class_name="primary-button",
                    ),
                    rx.button(
                        "Clear",
                        on_click=LineState.clear_batch_form,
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
        rx.box(
            rx.hstack(
                rx.input(
                    placeholder="Search batch name or reference",
                    value=LineState.search,
                    on_change=LineState.set_search,
                    class_name="search-input",
                ),
                rx.button(
                    "Search",
                    on_click=LineState.load_page("admin-batches", 1),
                    is_disabled=LineState.loading,
                    class_name="secondary-button",
                ),
                rx.button(
                    "Refresh",
                    on_click=LineState.load_page("admin-batches", 1),
                    is_disabled=LineState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="table-toolbar line-toolbar",
            ),
            rx.cond(
                LineState.loading,
                rx.box(
                    rx.spinner(size="3"),
                    rx.text("Loading SIM batches...", class_name="state-text"),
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
                        (LineState.batches.length() == 0),
                        rx.box(
                            rx.icon("inbox", size=20),
                            rx.text(                            "No SIM batches match this search.", class_name="state-text"),
                            class_name="state-panel",
                        ),
                        rx.box(
                            rx.vstack(
                                rx.grid(
                                    rx.text("Batch name", class_name="table-heading"),
                                    rx.text("Reference", class_name="table-heading"),
                                    rx.text("Notes", class_name="table-heading"),
                                    rx.text("Actions", class_name="table-heading"),
                                    grid_template_columns=BATCH_COLUMNS,
                                    class_name="table-header",
                                ),
                                rx.foreach(LineState.batches, _batch_row),
                                align="stretch",
                                spacing="0",
                                class_name="table-content",
                            ),
                            class_name="table-scroll",
                        ),
                    ),
                ),
            ),
            class_name="content-panel",
        ),
        align="stretch",
        spacing="4",
    )


def _batch_inventory_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Add SIMs to a batch", size="3"),
            rx.text(
                "Enter one serial per line, or separate serials with commas. Duplicate serials are rejected atomically.",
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
        _feedback(),
        rx.box(
            rx.vstack(
                rx.heading("Register an allocated SIM", size="3"),
                rx.text(
                    "Scan a supported QR or Code 128 barcode, or enter the serial manually.",
                    class_name="section-subtitle",
                ),
                rx.hstack(
                    rx.input(
                        id="line-registration-serial",
                        placeholder="SIM serial number",
                        value=LineState.registration_serial,
                        on_change=LineState.set_registration_serial,
                        class_name="search-input",
                    ),
                    rx.cond(
                        LineState.scanner_active,
                        rx.button(
                            "Stop scanner",
                            on_click=LineState.stop_scanner,
                            class_name="secondary-button",
                        ),
                        rx.button(
                            "Scan QR / Code 128",
                            on_click=LineState.start_scanner,
                            class_name="secondary-button",
                        ),
                    ),
                    align="center",
                    class_name="line-scanner-toolbar",
                ),
                rx.box(id="line-scanner-preview", class_name="line-scanner-preview"),
                rx.cond(
                    LineState.scanner_message != "",
                    rx.text(LineState.scanner_message, class_name="note-text"),
                ),
                rx.input(
                    id="line-customer-name",
                    placeholder="Customer name (optional)",
                    class_name="search-input",
                ),
                rx.input(
                    id="line-customer-phone",
                    placeholder="Customer phone (optional)",
                    type="tel",
                    class_name="search-input",
                ),
                rx.hstack(
                    rx.input(
                        type="checkbox",
                        id="line-activation-confirmed",
                        class_name="line-activation-checkbox",
                    ),
                    rx.text("I confirm the SIM has been activated.", class_name="state-text"),
                    align="center",
                    spacing="2",
                ),
                rx.button(
                    "Submit registration",
                    on_click=LineState.submit_registration,
                    is_disabled=LineState.loading,
                    class_name="primary-button",
                ),
                align="stretch",
                spacing="3",
            ),
            class_name="content-panel line-form-panel",
        ),
        rx.box(
            rx.heading("Allocated SIMs", size="3"),
            _line_table("ambassador-registration"),
            class_name="content-panel line-form-panel",
        ),
        align="stretch",
        spacing="4",
    )


def line_management_page(page_key: str) -> rx.Component:
    if page_key == "admin-batches":
        return _batch_page()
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
