import reflex as rx

from .expense_state import EXPENSE_CATEGORIES, ExpenseState


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            ExpenseState.loading,
            rx.box(
                rx.spinner(size="2"),
                rx.text("Loading expense records...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            ExpenseState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(ExpenseState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            ExpenseState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(ExpenseState.success, class_name="state-text"),
                class_name="state-panel state-success",
            ),
        ),
        align="stretch",
        spacing="2",
    )


def _table(
    rows: rx.Var,
    columns: str,
    row_builder,
) -> rx.Component:
    return rx.cond(
        ExpenseState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading expenses...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            ExpenseState.error != "",
            rx.box(
                rx.icon("circle-alert", size=20),
                rx.text(ExpenseState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                (rows.length() == 0),
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text("No expenses match these filters.", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            *[
                                rx.text(header, class_name="table-heading")
                                for header in [
                                    "Date",
                                    "Category",
                                    "Amount",
                                    "Vehicle / outlet",
                                    "Description",
                                    "Transaction details",
                                    "Status",
                                    "Void reason",
                                    "Action",
                                ]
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


def _expense_row(row: rx.Var) -> rx.Component:
    columns = (
        "minmax(120px, .7fr) minmax(130px, .8fr) minmax(140px, .8fr) "
        "minmax(180px, 1fr) minmax(210px, 1.2fr) minmax(220px, 1.3fr) "
        "minmax(100px, .6fr) minmax(190px, 1.1fr) minmax(170px, .9fr)"
    )
    return rx.grid(
        rx.text(row[1], class_name="table-cell"),
        rx.text(row[2], class_name="table-cell"),
        rx.text("KES ", row[3], class_name="table-cell"),
        rx.text(row[4], class_name="table-cell"),
        rx.text(row[5], class_name="table-cell"),
        rx.text(row[7], class_name="table-cell"),
        rx.text(row[6], class_name="table-cell"),
        rx.text(rx.cond(row[8] == "", "—", row[8]), class_name="table-cell"),
        rx.cond(
            row[6] == "ACTIVE",
            rx.button(
                "Void and replace",
                on_click=ExpenseState.select_replacement(
                    row[0],
                    row[2],
                    row[1],
                    row[3],
                    row[5],
                    row[10],
                    row[11],
                    row[12],
                    row[13],
                    row[14],
                    row[15],
                    row[16],
                ),
                class_name="secondary-button",
            ),
            rx.text(
                rx.cond(row[9] == "", "Voided", "Replaced by #" + row[9]),
                class_name="table-cell",
            ),
        ),
        grid_template_columns=columns,
        class_name="table-row",
    )


def _toolbar() -> rx.Component:
    return rx.hstack(
        rx.input(
            placeholder="Search descriptions, vehicles, outlets",
            value=ExpenseState.search,
            on_change=ExpenseState.set_search,
            class_name="search-input",
        ),
        rx.select(
            ["All categories"] + EXPENSE_CATEGORIES,
            value=ExpenseState.category_filter,
            on_change=ExpenseState.set_category_filter,
            class_name="admin-filter-select",
        ),
        rx.input(
            type="date",
            value=ExpenseState.date_from,
            on_change=ExpenseState.set_date_from,
            class_name="search-input",
        ),
        rx.input(
            type="date",
            value=ExpenseState.date_to,
            on_change=ExpenseState.set_date_to,
            class_name="search-input",
        ),
        rx.button(
            "Search",
            on_click=ExpenseState.load_page(1),
            is_disabled=ExpenseState.loading,
            class_name="secondary-button",
        ),
        align="center",
        class_name="table-toolbar line-toolbar",
    )


def _pagination() -> rx.Component:
    return rx.hstack(
        rx.text("Matching records: ", ExpenseState.total_records, class_name="pagination-label"),
        rx.spacer(),
        rx.button(
            "Previous",
            on_click=ExpenseState.load_page(ExpenseState.page_number - 1),
            is_disabled=(ExpenseState.page_number <= 1) | ExpenseState.loading,
            class_name="secondary-button",
        ),
        rx.text("Page ", ExpenseState.page_number, class_name="pagination-label"),
        rx.button(
            "Next",
            on_click=ExpenseState.load_page(ExpenseState.page_number + 1),
            is_disabled=(~ExpenseState.has_next) | ExpenseState.loading,
            class_name="secondary-button",
        ),
        align="center",
        class_name="pagination-bar",
    )


def _expense_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading(
                rx.cond(
                    ExpenseState.replacing_expense_id == "",
                    "Record an operational expense",
                    "Void and replace expense #" + ExpenseState.replacing_expense_id,
                ),
                size="3",
            ),
            rx.cond(
                ExpenseState.replacing_expense_id != "",
                rx.input(
                    id="expense-reason",
                    placeholder="Required reason for voiding the original expense",
                    class_name="search-input",
                ),
            ),
            rx.input(
                id="expense-amount",
                type="number",
                min="0.01",
                step="0.01",
                placeholder="Amount (KES)",
                class_name="search-input",
            ),
            rx.input(
                id="expense-date",
                type="date",
                class_name="search-input",
            ),
            rx.select(
                EXPENSE_CATEGORIES,
                id="expense-category",
                value=ExpenseState.category,
                on_change=ExpenseState.set_category,
                class_name="admin-filter-select",
            ),
            rx.input(
                id="expense-description",
                placeholder="Expense description",
                class_name="search-input",
            ),
            rx.select(
                ExpenseState.vehicle_options,
                id="expense-vehicle",
                placeholder="Vehicle (required for fuel, maintenance, compliance)",
                class_name="admin-filter-select",
            ),
            rx.select(
                ExpenseState.outlet_options,
                id="expense-outlet",
                placeholder="Outlet (required for fuel, maintenance, compliance)",
                class_name="admin-filter-select",
            ),
            rx.cond(
                ExpenseState.category == "FUEL",
                rx.vstack(
                    rx.input(
                        id="expense-fuel-liters",
                        type="number",
                        min="0.001",
                        step="0.001",
                        placeholder="Fuel liters",
                        class_name="search-input",
                    ),
                    rx.input(
                        id="expense-fuel-price",
                        type="number",
                        min="0.01",
                        step="0.01",
                        placeholder="Price per liter (KES)",
                        class_name="search-input",
                    ),
                    rx.input(
                        id="expense-fuel-odometer",
                        type="number",
                        min="0",
                        placeholder="Odometer (optional)",
                        class_name="search-input",
                    ),
                    align="stretch",
                    spacing="3",
                ),
            ),
            rx.cond(
                ExpenseState.category == "AIRTIME",
                rx.vstack(
                    rx.input(
                        id="expense-airtime-phone",
                        placeholder="Recipient phone number",
                        class_name="search-input",
                    ),
                    rx.input(
                        id="expense-airtime-network",
                        placeholder="Mobile network",
                        class_name="search-input",
                    ),
                    align="stretch",
                    spacing="3",
                ),
            ),
            rx.hstack(
                rx.button(
                    rx.cond(
                        ExpenseState.replacing_expense_id == "",
                        "Record expense",
                        "Save replacement",
                    ),
                    on_click=ExpenseState.save_expense,
                    is_disabled=ExpenseState.loading,
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear",
                    on_click=ExpenseState.clear_form,
                    class_name="secondary-button",
                ),
                rx.cond(
                    ExpenseState.replacing_expense_id != "",
                    rx.button(
                        "Cancel replacement",
                        on_click=ExpenseState.cancel_replacement,
                        class_name="secondary-button",
                    ),
                ),
                align="center",
                spacing="2",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel line-form-panel",
    )


def expense_management_page() -> rx.Component:
    columns = (
        "minmax(120px, .7fr) minmax(130px, .8fr) minmax(140px, .8fr) "
        "minmax(180px, 1fr) minmax(210px, 1.2fr) minmax(220px, 1.3fr) "
        "minmax(100px, .6fr) minmax(190px, 1.1fr) minmax(170px, .9fr)"
    )
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("Expense register", class_name="section-title"),
                    rx.text(
                        "Search KES operational expenses; corrections are preserved through void-and-replace.",
                        class_name="section-subtitle",
                    ),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                rx.button(
                    "Refresh",
                    on_click=ExpenseState.load_page(ExpenseState.page_number),
                    is_disabled=ExpenseState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="section-heading",
            ),
            _toolbar(),
            _table(ExpenseState.records, columns, _expense_row),
            _pagination(),
            class_name="content-panel",
        ),
        _expense_form(),
        align="stretch",
        spacing="4",
    )
