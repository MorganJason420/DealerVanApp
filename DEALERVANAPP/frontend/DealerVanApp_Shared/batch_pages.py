"""SIM boxes: admin "who has what", ambassador "My boxes", driver "Boxes to deliver"."""

import reflex as rx

from .batch_state import ASSIGN_DELIVER, ASSIGN_SELL, HOLDER_FILTERS, BoxState

BOX_GRID = "minmax(130px, 1fr) minmax(140px, 1fr) minmax(180px, 1.4fr) minmax(170px, 1.4fr) minmax(100px, .8fr) 170px"


# ----- Small pieces -------------------------------------------------------------


def _field(label: str, control: rx.Component, hint: str = "") -> rx.Component:
    return rx.vstack(
        rx.text(label, class_name="field-label"),
        control,
        rx.text(hint, class_name="field-hint") if hint else rx.fragment(),
        spacing="1",
        align="stretch",
        width="100%",
    )


def _progress(box: rx.Var, show_left: bool = True) -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.box(class_name="box-progress-fill", style={"width": box["sold_pct"]}),
            class_name="box-progress",
            role="img",
            aria_label=box["sold"] + " of " + box["total"] + " sold",
        ),
        rx.hstack(
            rx.text(box["remaining"], " left", class_name="box-left") if show_left else rx.spacer(),
            rx.text(box["sold"], " of ", box["total"], " sold", class_name="box-sold"),
            justify="between",
            width="100%",
        ),
        spacing="1",
        align="stretch",
        width="100%",
    )


def _expiry(box: rx.Var) -> rx.Component:
    return rx.cond(
        box["activate_by"] != "",
        rx.text(box["activate_by"], class_name="box-expiry box-expiry-" + box["expiry"]),
        rx.text("—", class_name="table-cell muted-cell"),
    )


def _holder(box: rx.Var) -> rx.Component:
    return rx.match(
        box["kind"],
        (
            "warehouse",
            rx.hstack(
                rx.icon("warehouse", size=15),
                rx.text("Warehouse"),
                spacing="2",
                align="center",
                class_name="holder-chip holder-warehouse",
            ),
        ),
        (
            "driver",
            rx.vstack(
                rx.hstack(
                    rx.icon("truck", size=15),
                    rx.text(box["holder_name"], class_name="holder-name"),
                    spacing="2",
                    align="center",
                    class_name="holder-chip holder-driver",
                ),
                rx.text("Delivering to ", box["deliver_to_name"], class_name="holder-sub"),
                spacing="1",
                align="start",
            ),
        ),
        rx.vstack(
            rx.hstack(
                rx.icon("user-round", size=15),
                rx.text(box["holder_name"], class_name="holder-name"),
                spacing="2",
                align="center",
                class_name="holder-chip holder-ambassador",
            ),
            rx.text("Since ", box["since"], class_name="holder-sub"),
            spacing="1",
            align="start",
        ),
    )


def _empty(icon: str, title: str, text: str) -> rx.Component:
    return rx.box(
        rx.icon(icon, size=22),
        rx.text(title, class_name="empty-title"),
        rx.text(text, class_name="state-text"),
        class_name="state-panel empty-panel",
    )


def _loading_or_error(body: rx.Component) -> rx.Component:
    return rx.cond(
        BoxState.error != "",
        rx.box(
            rx.icon("circle-alert", size=18),
            rx.text(BoxState.error, class_name="state-text"),
            rx.button("Try again", on_click=BoxState.load(BoxState.page_key), class_name="secondary-button small-button"),
            class_name="state-panel state-error",
        ),
        rx.cond(
            BoxState.loading & ~BoxState.loaded,
            rx.box(rx.spinner(size="2"), rx.text("Loading boxes…", class_name="state-text"), class_name="state-panel"),
            body,
        ),
    )


# ----- Admin: summary and who has what -----------------------------------------


def _kpi(label: str, value, *detail) -> rx.Component:
    return rx.box(
        rx.text(label, class_name="kpi-label"),
        rx.text(value, class_name="kpi-value"),
        rx.text(*detail, class_name="kpi-detail"),
        class_name="kpi-cell",
    )


def _summary() -> rx.Component:
    return rx.box(
        _kpi("Boxes", BoxState.totals["boxes"], BoxState.warehouse_boxes, " in the warehouse"),
        _kpi("SIM cards left", BoxState.totals["remaining"], "of ", BoxState.totals["cards"], " received"),
        _kpi("Sold", BoxState.totals["sold"], "Registered to customers"),
        _kpi("Out for delivery", BoxState.totals["in_transit"], "Boxes with drivers"),
        class_name="panel content-panel kpi-strip kpi-strip-4",
    )


def _holder_row(row: rx.Var) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.icon(rx.cond(row["role"] == "Driver", "truck", "user-round"), size=16),
                class_name="who-icon",
            ),
            rx.vstack(
                rx.text(row["name"], class_name="who-name"),
                rx.text(
                    row["role"],
                    rx.cond(row["incoming"] != "0", rx.text.span(" · ", row["incoming"], " box(es) on the way")),
                    class_name="who-sub",
                ),
                spacing="0",
                align="start",
                min_width="0",
                flex="1",
            ),
            rx.vstack(
                rx.text(row["remaining"], class_name="who-count"),
                rx.text(
                    rx.cond(row["role"] == "Driver", "to deliver", rx.text.span(row["sold"], " sold")),
                    class_name="who-sub",
                ),
                spacing="0",
                align="end",
            ),
            spacing="3",
            align="center",
            width="100%",
        ),
        on_click=BoxState.show_person(row["id"], row["name"]),
        class_name=rx.cond(BoxState.person_filter_id == row["id"], "who-row who-row-active", "who-row"),
        role="button",
        tab_index=0,
    )


def _who_has_what() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.text("Who has what", class_name="panel-title"),
            rx.text("SIM cards still to sell or deliver. Select a person to see their boxes.", class_name="section-subtitle"),
            spacing="1",
            align="start",
            class_name="who-head",
        ),
        rx.box(
            rx.box(
                rx.hstack(
                    rx.box(rx.icon("warehouse", size=16), class_name="who-icon who-icon-warehouse"),
                    rx.vstack(
                        rx.text("Warehouse", class_name="who-name"),
                        rx.text(BoxState.warehouse_boxes, " box(es) not handed out", class_name="who-sub"),
                        spacing="0",
                        align="start",
                        flex="1",
                    ),
                    rx.vstack(
                        rx.text(BoxState.warehouse_remaining, class_name="who-count"),
                        rx.text("in stock", class_name="who-sub"),
                        spacing="0",
                        align="end",
                    ),
                    spacing="3",
                    align="center",
                    width="100%",
                ),
                on_click=BoxState.show_warehouse,
                class_name=rx.cond(BoxState.holder_filter == "In the warehouse", "who-row who-row-active", "who-row"),
                role="button",
                tab_index=0,
            ),
            rx.cond(
                BoxState.holders.length() > 0,
                rx.foreach(BoxState.holders, _holder_row),
                rx.text("No boxes have been handed out yet.", class_name="who-empty"),
            ),
            class_name="who-list",
        ),
        class_name="content-panel who-panel",
    )


# ----- Admin: box table ---------------------------------------------------------


def _box_actions(box: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.button(
            rx.icon("hand", size=14),
            "Give",
            on_click=BoxState.open_assign(box),
            is_disabled=box["remaining"] == "0",
            class_name="secondary-button small-button",
        ),
        rx.button(
            rx.icon("history", size=14),
            on_click=BoxState.open_history(box["id"], box["title"]),
            class_name="secondary-button small-button",
            aria_label="History",
            title="History",
        ),
        rx.cond(
            box["kind"] != "warehouse",
            rx.button(
                rx.icon("undo-2", size=14),
                on_click=BoxState.return_box(box["id"], box["title"]),
                class_name="secondary-button small-button",
                aria_label="Return to warehouse",
                title="Return to warehouse",
            ),
        ),
        spacing="2",
        justify="end",
        class_name="row-actions",
    )


def _box_row(box: rx.Var) -> rx.Component:
    return rx.grid(
        rx.vstack(
            rx.text(box["title"], class_name="box-title"),
            rx.text(box["reference"], class_name="user-cell-sub"),
            spacing="0",
            align="start",
            min_width="0",
        ),
        rx.text(box["range"], class_name="table-cell box-range", title=box["start"] + " – " + box["end"]),
        _holder(box),
        _progress(box),
        _expiry(box),
        _box_actions(box),
        grid_template_columns=BOX_GRID,
        class_name="table-row box-row",
    )


def _box_table() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.icon("search", size=16, class_name="search-icon"),
                rx.input(
                    placeholder="Box number, batch code or serial",
                    value=BoxState.search,
                    on_change=BoxState.set_search,
                    on_key_down=lambda key: rx.cond(key == "Enter", BoxState.load("admin-batches"), rx.noop()),
                    class_name="search-input search-with-icon",
                ),
                class_name="search-field",
            ),
            rx.select(HOLDER_FILTERS, value=BoxState.holder_filter, on_change=BoxState.set_holder_filter),
            rx.button("Search", on_click=BoxState.load("admin-batches"), class_name="secondary-button"),
            rx.cond(
                BoxState.person_filter_id != "",
                rx.button(
                    rx.text("Boxes with ", BoxState.person_filter_name),
                    rx.icon("x", size=14),
                    on_click=BoxState.clear_person,
                    class_name="filter-chip",
                ),
            ),
            rx.spacer(),
            rx.cond(BoxState.loading, rx.spinner(size="2")),
            align="center",
            class_name="table-toolbar user-toolbar",
        ),
        _loading_or_error(
            rx.cond(
                BoxState.boxes.length() == 0,
                _empty(
                    "package-open",
                    "No boxes here",
                    rx.cond(
                        (BoxState.search != "") | (BoxState.holder_filter != "All boxes") | (BoxState.person_filter_id != ""),
                        "Nothing matches this search or filter.",
                        "Add a box by scanning the start and end serial on its label.",
                    ),
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            *[
                                rx.text(heading, class_name="table-heading")
                                for heading in ("Box", "Serials", "With", "Sold", "Activate by", "")
                            ],
                            grid_template_columns=BOX_GRID,
                            class_name="table-header",
                        ),
                        rx.foreach(BoxState.boxes, _box_row),
                        align="stretch",
                        spacing="0",
                        class_name="table-content box-table-content",
                    ),
                    class_name="table-scroll",
                ),
            )
        ),
        class_name="content-panel",
    )


# ----- Admin: dialogs -----------------------------------------------------------


def _serial_input(label: str, target: str, input_id: str, value, on_change) -> rx.Component:
    return _field(
        label,
        rx.hstack(
            rx.input(
                id=input_id,
                value=value,
                on_change=on_change,
                placeholder="Scan or type 19–20 digits",
                input_mode="numeric",
                auto_complete="off",
                class_name="login-input serial-input",
            ),
            rx.cond(
                BoxState.scan_target == target,
                rx.button(rx.icon("x", size=16), "Stop", on_click=BoxState.stop_scan, class_name="secondary-button scan-button"),
                rx.button(
                    rx.icon("scan-barcode", size=16),
                    "Scan",
                    on_click=BoxState.start_scan(target),
                    class_name="secondary-button scan-button",
                ),
            ),
            spacing="2",
            width="100%",
        ),
    )


def _add_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Add a box of SIM cards", class_name="dialog-title"),
            rx.dialog.description(
                "Copy the details from the box label. Scan the start and end serial barcodes and every card in between is added.",
                class_name="dialog-text",
            ),
            rx.grid(
                _field(
                    "Box number",
                    rx.input(
                        value=BoxState.add_box_number,
                        on_change=BoxState.set_add_box_number,
                        placeholder="e.g. 38",
                        class_name="login-input",
                    ),
                ),
                _field(
                    "Batch code",
                    rx.input(
                        value=BoxState.add_reference,
                        on_change=BoxState.set_add_reference,
                        placeholder="e.g. 787561_GD0072137",
                        class_name="login-input",
                    ),
                ),
                columns="2",
                spacing="4",
                class_name="dialog-form-grid",
            ),
            rx.vstack(
                _serial_input("Start serial", "start", "box-start-serial", BoxState.add_start, BoxState.set_add_start),
                _serial_input("End serial", "end", "box-end-serial", BoxState.add_end, BoxState.set_add_end),
                rx.box(id="box-scanner-preview", class_name="scanner-preview"),
                rx.cond(BoxState.scan_message != "", rx.text(BoxState.scan_message, class_name="field-hint")),
                spacing="3",
                width="100%",
                margin_top="16px",
            ),
            rx.cond(
                BoxState.range_count > 0,
                rx.box(
                    rx.icon("package-check", size=17),
                    rx.text(rx.text.strong(BoxState.range_count, " SIM cards"), " will be added from this range."),
                    class_name="dialog-success",
                ),
                rx.cond(
                    BoxState.range_problem != "",
                    rx.box(rx.icon("circle-alert", size=17), rx.text(BoxState.range_problem), class_name="dialog-error"),
                ),
            ),
            rx.grid(
                _field(
                    "Quantity on label",
                    rx.input(
                        value=BoxState.add_quantity,
                        on_change=BoxState.set_add_quantity,
                        placeholder="e.g. 100",
                        input_mode="numeric",
                        class_name="login-input",
                    ),
                    "Used to double-check the scan",
                ),
                _field(
                    "Activate by",
                    rx.input(
                        type="date",
                        value=BoxState.add_activate_by,
                        on_change=BoxState.set_add_activate_by,
                        class_name="login-input",
                    ),
                ),
                columns="2",
                spacing="4",
                class_name="dialog-form-grid",
                margin_top="16px",
            ),
            rx.cond(
                BoxState.quantity_mismatch != "",
                rx.box(rx.icon("triangle-alert", size=17), rx.text(BoxState.quantity_mismatch), class_name="dialog-error"),
            ),
            rx.box(
                _field("Notes", rx.input(id="box-notes", placeholder="Optional", class_name="login-input")),
                margin_top="16px",
            ),
            rx.cond(
                BoxState.add_error != "",
                rx.box(rx.icon("circle-alert", size=17), rx.text(BoxState.add_error), class_name="dialog-error"),
            ),
            rx.hstack(
                rx.dialog.close(rx.button("Cancel", class_name="secondary-button")),
                rx.button(
                    rx.cond(BoxState.add_saving, "Adding…", "Add box"),
                    on_click=BoxState.save_box,
                    is_disabled=BoxState.add_saving | (BoxState.range_count == 0) | (BoxState.quantity_mismatch != ""),
                    class_name="primary-button",
                ),
                justify="end",
                spacing="2",
                class_name="dialog-actions",
            ),
            class_name="app-dialog",
            max_width="600px",
        ),
        open=BoxState.add_open,
        on_open_change=BoxState.set_add_open,
    )


def _assign_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Give ", BoxState.assign_box_title, class_name="dialog-title"),
            rx.dialog.description(
                BoxState.assign_box_remaining,
                " unsold cards. Now: ",
                BoxState.assign_current,
                ".",
                class_name="dialog-text",
            ),
            rx.vstack(
                _field(
                    "Give it to",
                    rx.radio_group(
                        [ASSIGN_SELL, ASSIGN_DELIVER],
                        value=BoxState.assign_mode,
                        on_change=BoxState.set_assign_mode,
                        direction="column",
                        spacing="2",
                    ),
                ),
                _field(
                    rx.cond(BoxState.assign_mode == ASSIGN_DELIVER, "Driver", "Brand Ambassador"),
                    rx.select(
                        BoxState.assign_people,
                        value=BoxState.assign_person,
                        on_change=BoxState.set_assign_person,
                        placeholder="Choose a person",
                    ),
                ),
                rx.cond(
                    BoxState.assign_mode == ASSIGN_DELIVER,
                    _field(
                        "Deliver to",
                        rx.select(
                            BoxState.ambassador_options,
                            value=BoxState.assign_deliver_to,
                            on_change=BoxState.set_assign_deliver_to,
                            placeholder="Choose a Brand Ambassador",
                        ),
                        "The box moves to them when the driver marks it delivered.",
                    ),
                ),
                _field("Note", rx.input(id="box-assign-reason", placeholder="Optional", class_name="login-input")),
                spacing="4",
                width="100%",
                class_name="dialog-form-grid",
            ),
            rx.cond(
                BoxState.assign_mode == ASSIGN_SELL,
                rx.box(
                    rx.icon("info", size=16),
                    rx.text("Unsold cards in the box are allocated to them straight away, so they can sell them."),
                    class_name="dialog-note",
                    margin_top="16px",
                ),
            ),
            rx.cond(
                BoxState.assign_error != "",
                rx.box(rx.icon("circle-alert", size=17), rx.text(BoxState.assign_error), class_name="dialog-error"),
            ),
            rx.hstack(
                rx.dialog.close(rx.button("Cancel", class_name="secondary-button")),
                rx.button(
                    rx.cond(BoxState.assign_saving, "Saving…", "Give box"),
                    on_click=BoxState.save_assign,
                    is_disabled=BoxState.assign_saving,
                    class_name="primary-button",
                ),
                justify="end",
                spacing="2",
                class_name="dialog-actions",
            ),
            class_name="app-dialog",
            max_width="520px",
        ),
        open=BoxState.assign_open,
        on_open_change=BoxState.set_assign_open,
    )


def _history_row(row: rx.Var) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.text(row["holder"], class_name="who-name"),
            rx.spacer(),
            rx.text(row["from"], " → ", row["to"], class_name="who-sub"),
            align="center",
            width="100%",
        ),
        rx.text(
            row["what"],
            " · given by ",
            row["by"],
            rx.cond(row["ended"] != "", rx.text.span(" · ", row["ended"])),
            class_name="who-sub",
        ),
        rx.cond(row["reason"] != "", rx.text("“", row["reason"], "”", class_name="who-sub")),
        class_name="history-item",
    )


def _history_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(BoxState.history_title, " history", class_name="dialog-title"),
            rx.dialog.description("Everyone who has held this box, newest first.", class_name="dialog-text"),
            rx.cond(
                BoxState.history_loading,
                rx.box(rx.spinner(size="2"), class_name="state-panel"),
                rx.cond(
                    BoxState.history_error != "",
                    rx.box(rx.icon("circle-alert", size=17), rx.text(BoxState.history_error), class_name="dialog-error"),
                    rx.cond(
                        BoxState.history_rows.length() == 0,
                        rx.text("This box has stayed in the warehouse so far.", class_name="dialog-text"),
                        rx.vstack(rx.foreach(BoxState.history_rows, _history_row), spacing="0", width="100%"),
                    ),
                ),
            ),
            rx.hstack(
                rx.dialog.close(rx.button("Close", class_name="secondary-button")),
                justify="end",
                class_name="dialog-actions",
            ),
            class_name="app-dialog",
            max_width="560px",
        ),
        open=BoxState.history_open,
        on_open_change=BoxState.set_history_open,
    )


def box_admin_page() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.spacer(),
            rx.button(rx.icon("package-plus", size=16), "Add box", on_click=BoxState.open_add, class_name="primary-button"),
            align="center",
            spacing="4",
            class_name="box-page-head",
        ),
        _summary(),
        rx.box(_who_has_what(), _box_table(), class_name="box-layout"),
        _add_dialog(),
        _assign_dialog(),
        _history_dialog(),
        align="stretch",
        spacing="4",
    )


# ----- Brand Ambassador ---------------------------------------------------------


def _my_box_card(box: rx.Var) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(
                rx.text(box["title"], class_name="box-title"),
                rx.text(box["reference"], class_name="user-cell-sub"),
                spacing="0",
                align="start",
            ),
            rx.spacer(),
            rx.vstack(
                rx.text(box["remaining"], class_name="who-count"),
                rx.text("left", class_name="who-sub"),
                spacing="0",
                align="end",
            ),
            align="center",
            width="100%",
        ),
        _progress(box, show_left=False),
        rx.hstack(
            rx.text(box["range"], class_name="who-sub"),
            rx.spacer(),
            rx.cond(
                box["activate_by"] != "",
                rx.text("Activate by ", box["activate_by"], class_name="box-expiry box-expiry-" + box["expiry"]),
            ),
            width="100%",
            align="center",
        ),
        class_name="box-card",
    )


def _incoming_card(box: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.box(rx.icon("truck", size=16), class_name="who-icon"),
        rx.vstack(
            rx.text(box["title"], " · ", box["remaining"], " cards", class_name="who-name"),
            rx.text("On the way with ", box["holder_name"], " (", box["holder_phone"], ")", class_name="who-sub"),
            spacing="0",
            align="start",
        ),
        align="center",
        spacing="3",
        class_name="incoming-row",
    )


def my_boxes_panel() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(
                rx.text("My boxes", class_name="panel-title"),
                rx.text(
                    BoxState.my_remaining,
                    " cards left to sell · ",
                    BoxState.my_sold,
                    " sold",
                    class_name="section-subtitle",
                ),
                spacing="1",
                align="start",
            ),
            rx.spacer(),
            rx.cond(BoxState.loading, rx.spinner(size="2")),
            align="center",
            class_name="who-head",
        ),
        _loading_or_error(
            rx.fragment(
                rx.cond(
                    BoxState.my_boxes.length() > 0,
                    rx.box(rx.foreach(BoxState.my_boxes, _my_box_card), class_name="box-card-grid"),
                    _empty("package-open", "No boxes yet", "When the office gives you a box of SIM cards it shows up here."),
                ),
                rx.cond(
                    BoxState.incoming_boxes.length() > 0,
                    rx.box(rx.foreach(BoxState.incoming_boxes, _incoming_card), class_name="incoming-list"),
                ),
            )
        ),
        class_name="content-panel",
    )


# ----- Driver -------------------------------------------------------------------


def _delivery_card(box: rx.Var) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(
                rx.text(box["title"], class_name="box-title"),
                rx.text(box["reference"], " · ", box["remaining"], " SIM cards", class_name="user-cell-sub"),
                spacing="0",
                align="start",
            ),
            rx.spacer(),
            rx.icon("package", size=22, color="var(--navy)"),
            align="center",
            width="100%",
        ),
        rx.box(
            rx.text("Deliver to", class_name="field-label"),
            rx.text(box["deliver_to_name"], class_name="who-name"),
            class_name="deliver-to",
        ),
        rx.text("Picked up ", box["since"], class_name="who-sub"),
        rx.button(
            rx.icon("check", size=16),
            "Mark delivered",
            on_click=BoxState.deliver_box(box["id"], box["title"], box["deliver_to_name"]),
            class_name="primary-button deliver-button",
        ),
        class_name="box-card",
    )


def driver_boxes_page() -> rx.Component:
    return rx.vstack(
        _loading_or_error(
            rx.cond(
                BoxState.my_boxes.length() > 0,
                rx.box(rx.foreach(BoxState.my_boxes, _delivery_card), class_name="box-card-grid flush"),
                rx.box(
                    _empty("package-check", "Nothing to deliver", "Boxes the office gives you to deliver show up here."),
                    class_name="content-panel",
                ),
            )
        ),
        align="stretch",
        spacing="4",
    )
