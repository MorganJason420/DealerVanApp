import reflex as rx

from .organisation_state import OrganisationState


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            OrganisationState.loading,
            rx.box(
                rx.spinner(size="3"),
                rx.text("Loading organisation records...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            OrganisationState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(OrganisationState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            OrganisationState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(OrganisationState.success, class_name="state-text"),
                class_name="state-panel state-success",
            ),
        ),
        align="stretch",
        spacing="2",
    )


def _county_detail() -> rx.Component:
    return rx.cond(
        OrganisationState.detail_loading,
        rx.box(
            rx.spinner(size="2"),
            rx.text("Loading record details...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            OrganisationState.detail_error != "",
            rx.box(
                rx.icon("circle-alert", size=17),
                rx.text(OrganisationState.detail_error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                (OrganisationState.detail_rows.length() > 0),
                rx.box(
                    rx.vstack(
                        rx.heading(OrganisationState.detail_title, size="3"),
                        rx.foreach(
                            OrganisationState.detail_rows,
                            lambda row: rx.hstack(
                                rx.text(row[0], class_name="stat-label"),
                                rx.spacer(),
                                rx.text(row[1], class_name="table-cell"),
                                align="center",
                            ),
                        ),
                        align="stretch",
                        spacing="3",
                    ),
                    class_name="content-panel admin-user-profile",
                ),
            ),
        ),
    )


def _county_table() -> rx.Component:
    grid_columns = "minmax(160px, 1.4fr) minmax(100px, .8fr) minmax(100px, .7fr) minmax(180px, 1.4fr)"
    return rx.cond(
        OrganisationState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading counties...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            OrganisationState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(OrganisationState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                (OrganisationState.counties.length() == 0),
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text("No counties match the selected search and filters.", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            rx.text("County", class_name="table-heading"),
                            rx.text("Code", class_name="table-heading"),
                            rx.text("Status", class_name="table-heading"),
                            rx.text("Actions", class_name="table-heading"),
                            grid_template_columns=grid_columns,
                            class_name="table-header",
                        ),
                        rx.foreach(
                            OrganisationState.counties,
                            lambda row: rx.grid(
                                rx.text(row[1], class_name="table-cell"),
                                rx.text(row[2], class_name="table-cell"),
                                rx.text(row[3], class_name="table-cell"),
                                rx.hstack(
                                    rx.button(
                                        "View",
                                        on_click=OrganisationState.load_detail("county", row[0]),
                                        class_name="secondary-button",
                                    ),
                                    rx.button(
                                        "Edit",
                                        on_click=OrganisationState.edit_county(
                                            row[0], row[1], row[2], row[3]
                                        ),
                                        class_name="secondary-button",
                                    ),
                                    spacing="2",
                                ),
                                grid_template_columns=grid_columns,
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


def _county_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("County details", size="4"),
            rx.text(
                "Deactivate rather than delete counties so historical records remain intact.",
                class_name="section-subtitle",
            ),
            rx.grid(
                rx.input(
                    id="org-county-name",
                    placeholder="County name",
                    class_name="login-input",
                ),
                rx.input(
                    id="org-county-code",
                    placeholder="County code",
                    class_name="login-input",
                ),
                rx.select(
                    ["Active", "Inactive"],
                    value=OrganisationState.county_active,
                    on_change=OrganisationState.set_county_active,
                    id="org-county-active",
                    class_name="admin-filter-select",
                ),
                grid_template_columns="repeat(auto-fit, minmax(190px, 1fr))",
                class_name="admin-user-create-grid",
            ),
            rx.hstack(
                rx.button(
                    rx.cond(
                        OrganisationState.county_edit_id != "",
                        "Save county",
                        "Create county",
                    ),
                    on_click=OrganisationState.save_county,
                    is_disabled=OrganisationState.loading,
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear",
                    on_click=OrganisationState.clear_county_form,
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                spacing="2",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel admin-user-create",
    )


def _counties_page() -> rx.Component:
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("County directory", class_name="section-title"),
                    rx.text("Search and manage county availability.", class_name="section-subtitle"),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                rx.button(
                    rx.icon("refresh-cw", size=16),
                    "Refresh",
                    on_click=OrganisationState.load_page("admin-counties"),
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="section-heading",
            ),
            rx.hstack(
                rx.input(
                    placeholder="Search county name or code",
                    value=OrganisationState.search,
                    on_change=OrganisationState.set_search,
                    class_name="search-input",
                ),
                rx.select(
                    ["All statuses", "Active", "Inactive"],
                    value=OrganisationState.status_filter,
                    on_change=OrganisationState.set_status_filter,
                    class_name="admin-filter-select",
                ),
                rx.button(
                    "Search",
                    on_click=OrganisationState.load_page("admin-counties"),
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="table-toolbar admin-user-toolbar",
            ),
            _county_table(),
            class_name="content-panel",
        ),
        _county_form(),
        _county_detail(),
        align="stretch",
        spacing="4",
    )


def _outlet_table() -> rx.Component:
    grid_columns = (
        "minmax(145px, 1.2fr) minmax(90px, .7fr) minmax(130px, 1fr) "
        "minmax(90px, .7fr) minmax(210px, 1.5fr) minmax(180px, 1.4fr)"
    )
    return rx.cond(
        OrganisationState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading outlets...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            OrganisationState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(OrganisationState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                (OrganisationState.outlets.length() == 0),
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text("No outlets match the selected search and filters.", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            rx.text("Outlet", class_name="table-heading"),
                            rx.text("Code", class_name="table-heading"),
                            rx.text("County", class_name="table-heading"),
                            rx.text("Status", class_name="table-heading"),
                            rx.text("Address", class_name="table-heading"),
                            rx.text("Actions", class_name="table-heading"),
                            grid_template_columns=grid_columns,
                            class_name="table-header",
                        ),
                        rx.foreach(
                            OrganisationState.outlets,
                            lambda row: rx.grid(
                                rx.text(row[1], class_name="table-cell"),
                                rx.text(row[2], class_name="table-cell"),
                                rx.text(row[3], class_name="table-cell"),
                                rx.text(row[5], class_name="table-cell"),
                                rx.text(row[6], class_name="table-cell"),
                                rx.hstack(
                                    rx.button(
                                        "View",
                                        on_click=OrganisationState.load_detail("outlet", row[0]),
                                        class_name="secondary-button",
                                    ),
                                    rx.button(
                                        "Edit",
                                        on_click=OrganisationState.edit_outlet(
                                            row[0],
                                            row[1],
                                            row[2],
                                            row[6],
                                            row[4],
                                            row[5],
                                        ),
                                        class_name="secondary-button",
                                    ),
                                    spacing="2",
                                ),
                                grid_template_columns=grid_columns,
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


def _outlet_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Outlet details", size="4"),
            rx.text(
                "Outlets in inactive counties cannot receive new assignments.",
                class_name="section-subtitle",
            ),
            rx.grid(
                rx.input(
                    id="org-outlet-name",
                    placeholder="Outlet name",
                    class_name="login-input",
                ),
                rx.input(
                    id="org-outlet-code",
                    placeholder="Outlet code",
                    class_name="login-input",
                ),
                rx.select(
                    OrganisationState.county_options,
                    value=OrganisationState.outlet_county,
                    on_change=OrganisationState.set_outlet_county,
                    placeholder="Select county",
                    class_name="admin-filter-select",
                ),
                rx.select(
                    ["Active", "Inactive"],
                    value=OrganisationState.outlet_active,
                    on_change=OrganisationState.set_outlet_active,
                    id="org-outlet-active",
                    class_name="admin-filter-select",
                ),
                rx.input(
                    id="org-outlet-address",
                    placeholder="Address (optional)",
                    class_name="login-input",
                ),
                grid_template_columns="repeat(auto-fit, minmax(190px, 1fr))",
                class_name="admin-user-create-grid",
            ),
            rx.hstack(
                rx.button(
                    rx.cond(
                        OrganisationState.outlet_edit_id != "",
                        "Save outlet",
                        "Create outlet",
                    ),
                    on_click=OrganisationState.save_outlet,
                    is_disabled=OrganisationState.loading,
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear",
                    on_click=OrganisationState.clear_outlet_form,
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                spacing="2",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel admin-user-create",
    )


def _assignment_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.heading("Effective-dated assignments", size="4"),
            rx.text(
                "To transfer a person or vehicle, end its current assignment and create the next assignment with a non-overlapping start date.",
                class_name="section-subtitle",
            ),
            rx.select(
                [
                    "Brand Ambassador to Outlet",
                    "Driver to Outlet",
                    "Vehicle to Outlet",
                    "Vehicle to Driver",
                ],
                value=OrganisationState.assignment_type,
                on_change=OrganisationState.set_assignment_type,
                class_name="admin-filter-select",
            ),
            rx.cond(
                OrganisationState.assignment_id == "",
                rx.grid(
                    rx.select(
                        OrganisationState.assignment_subject_options,
                        value=OrganisationState.assignment_subject,
                        on_change=OrganisationState.set_assignment_subject,
                        placeholder="Select person or vehicle",
                        class_name="admin-filter-select",
                    ),
                    rx.select(
                        OrganisationState.assignment_target_options,
                        value=OrganisationState.assignment_target,
                        on_change=OrganisationState.set_assignment_target,
                        placeholder="Select outlet or driver",
                        class_name="admin-filter-select",
                    ),
                    grid_template_columns="repeat(auto-fit, minmax(220px, 1fr))",
                    class_name="admin-user-create-grid",
                ),
                rx.box(
                    rx.text(
                        "Editing assignment for ",
                        OrganisationState.assignment_subject,
                        " to ",
                        OrganisationState.assignment_target,
                        ". Entity and destination are preserved.",
                        class_name="state-text",
                    ),
                    class_name="note-panel",
                ),
            ),
            rx.grid(
                rx.vstack(
                    rx.text("Starts", class_name="field-label"),
                    rx.input(
                        id="org-assignment-start",
                        type="date",
                        placeholder="Effective from",
                        class_name="login-input",
                        width="100%",
                    ),
                    spacing="1",
                    align="stretch",
                ),
                rx.vstack(
                    rx.text("Ends (leave blank if it's current)", class_name="field-label"),
                    rx.input(
                        id="org-assignment-end",
                        type="date",
                        placeholder="Effective to (blank means current)",
                        class_name="login-input",
                        width="100%",
                    ),
                    spacing="1",
                    align="stretch",
                ),
                rx.vstack(
                    rx.text("Reason", class_name="field-label"),
                    rx.input(
                        id="org-assignment-reason",
                        placeholder="Optional",
                        class_name="login-input",
                        width="100%",
                    ),
                    spacing="1",
                    align="stretch",
                ),
                grid_template_columns="repeat(auto-fit, minmax(190px, 1fr))",
                class_name="admin-user-create-grid",
            ),
            rx.hstack(
                rx.button(
                    rx.cond(
                        OrganisationState.assignment_id != "",
                        "Save assignment dates",
                        "Create assignment",
                    ),
                    on_click=OrganisationState.save_assignment,
                    is_disabled=OrganisationState.loading,
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear",
                    on_click=OrganisationState.clear_assignment_form,
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                spacing="2",
            ),
            align="stretch",
            spacing="3",
        ),
        class_name="content-panel admin-user-create",
    )


def _assignment_table() -> rx.Component:
    grid_columns = (
        "minmax(150px, 1.1fr) minmax(150px, 1.1fr) minmax(150px, 1.1fr) "
        "minmax(110px, .8fr) minmax(110px, .8fr) minmax(150px, 1fr) "
        "minmax(170px, 1.2fr)"
    )
    return rx.cond(
        (OrganisationState.assignments.length() == 0),
        rx.box(
            rx.icon("inbox", size=20),
            rx.text("No assignment history is available.", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.box(
            rx.vstack(
                rx.grid(
                    rx.text("Assignment", class_name="table-heading"),
                    rx.text("Person or vehicle", class_name="table-heading"),
                    rx.text("Outlet or driver", class_name="table-heading"),
                    rx.text("From", class_name="table-heading"),
                    rx.text("To", class_name="table-heading"),
                    rx.text("Reason", class_name="table-heading"),
                    rx.text("Actions", class_name="table-heading"),
                    grid_template_columns=grid_columns,
                    class_name="table-header",
                ),
                rx.foreach(
                    OrganisationState.assignments,
                    lambda row: rx.grid(
                        rx.text(row[4], class_name="table-cell"),
                        rx.text(row[5], class_name="table-cell"),
                        rx.text(row[6], class_name="table-cell"),
                        rx.text(row[10], class_name="table-cell"),
                        rx.text(
                            rx.cond(row[8] == "", "Current", row[11]),
                            class_name="table-cell",
                        ),
                        rx.text(rx.cond(row[9] == "", "—", row[9]), class_name="table-cell"),
                        rx.button(
                            "Edit dates / transfer",
                            on_click=OrganisationState.edit_assignment(
                                row[0],
                                row[1],
                                row[2],
                                row[3],
                                row[5],
                                row[6],
                                row[7],
                                row[8],
                                row[9],
                            ),
                            class_name="secondary-button",
                        ),
                        grid_template_columns=grid_columns,
                        class_name="table-row",
                    ),
                ),
                class_name="table-content",
                align="stretch",
                spacing="0",
            ),
            class_name="table-scroll",
        ),
    )


def _organisation_page() -> rx.Component:
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("Outlet directory", class_name="section-title"),
                    rx.text("Create, edit, search, and deactivate outlets.", class_name="section-subtitle"),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                rx.link(
                    rx.button("Manage counties", class_name="secondary-button"),
                    href="/admin/counties",
                ),
                rx.button(
                    rx.icon("refresh-cw", size=16),
                    "Refresh",
                    on_click=OrganisationState.load_page("admin-organisation"),
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="section-heading",
            ),
            rx.hstack(
                rx.input(
                    placeholder="Search outlet, code, address, or county",
                    value=OrganisationState.search,
                    on_change=OrganisationState.set_search,
                    class_name="search-input",
                ),
                rx.select(
                    ["All statuses", "Active", "Inactive"],
                    value=OrganisationState.status_filter,
                    on_change=OrganisationState.set_status_filter,
                    class_name="admin-filter-select",
                ),
                rx.select(
                    OrganisationState.county_filter_options,
                    value=OrganisationState.county_filter,
                    on_change=OrganisationState.set_county_filter,
                    class_name="admin-filter-select",
                ),
                rx.button(
                    "Search",
                    on_click=OrganisationState.load_page("admin-organisation"),
                    is_disabled=OrganisationState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="table-toolbar admin-user-toolbar",
            ),
            _outlet_table(),
            class_name="content-panel",
        ),
        _outlet_form(),
        _county_detail(),
        _assignment_form(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("Assignment history", class_name="section-title"),
                    rx.text("All effective-dated person and vehicle assignments.", class_name="section-subtitle"),
                    align="start",
                    spacing="1",
                ),
                align="center",
                class_name="section-heading",
            ),
            _assignment_table(),
            class_name="content-panel",
        ),
        align="stretch",
        spacing="4",
    )


def organisation_management_page(page_key: str) -> rx.Component:
    if page_key == "admin-counties":
        return _counties_page()
    return _organisation_page()
