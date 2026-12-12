import reflex as rx

from .document_state import DocumentState


def _feedback() -> rx.Component:
    return rx.vstack(
        rx.cond(
            DocumentState.loading,
            rx.box(
                rx.spinner(size="2"),
                rx.text("Loading document records...", class_name="state-text"),
                class_name="state-panel",
            ),
        ),
        rx.cond(
            DocumentState.error != "",
            rx.box(
                rx.icon("circle-alert", size=18),
                rx.text(DocumentState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
        ),
        rx.cond(
            DocumentState.success != "",
            rx.box(
                rx.icon("circle-check", size=18),
                rx.text(DocumentState.success, class_name="state-text"),
                class_name="state-panel state-success",
            ),
        ),
        align="stretch",
        spacing="2",
    )


def _document_row(row: rx.Var) -> rx.Component:
    columns = (
        "minmax(190px, 1fr) minmax(110px, .6fr) minmax(180px, 1fr) "
        "minmax(160px, .8fr) minmax(180px, 1fr) minmax(250px, 1.4fr)"
    )
    return rx.grid(
        rx.vstack(
            rx.text(row[1], class_name="table-cell"),
            rx.text(row[3], class_name="table-cell"),
            align="start",
            spacing="1",
        ),
        rx.text(row[2], class_name="table-cell"),
        rx.text(row[4] + " · " + row[5] + " bytes", class_name="table-cell"),
        rx.text(row[6], class_name="table-cell"),
        rx.text(
            "Vehicle #" + row[7] + " · Trip #" + row[8] +
            " · Expense #" + row[9] + " · Incident #" + row[10],
            class_name="table-cell",
        ),
        rx.hstack(
            rx.button(
                "Download",
                on_click=DocumentState.download_document(row[0]),
                class_name="secondary-button",
            ),
            rx.button(
                "Versions (" + row[11] + ")",
                on_click=DocumentState.load_versions(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.button(
                "Replace",
                on_click=DocumentState.select_document(row[0], row[1]),
                class_name="secondary-button",
            ),
            rx.button(
                "Retire",
                on_click=DocumentState.delete_document(row[0]),
                class_name="secondary-button",
            ),
            align="center",
            spacing="2",
        ),
        grid_template_columns=columns,
        class_name="table-row",
    )


def _documents_table() -> rx.Component:
    columns = (
        "minmax(190px, 1fr) minmax(110px, .6fr) minmax(180px, 1fr) "
        "minmax(160px, .8fr) minmax(180px, 1fr) minmax(250px, 1.4fr)"
    )
    return rx.cond(
        DocumentState.loading,
        rx.box(
            rx.spinner(size="3"),
            rx.text("Loading documents...", class_name="state-text"),
            class_name="state-panel",
        ),
        rx.cond(
            DocumentState.error != "",
            rx.box(
                rx.text(DocumentState.error, class_name="state-text"),
                class_name="state-panel state-error",
            ),
            rx.cond(
                (DocumentState.records.length() == 0),
                rx.box(
                    rx.icon("inbox", size=20),
                    rx.text("No documents match these filters.", class_name="state-text"),
                    class_name="state-panel",
                ),
                rx.box(
                    rx.vstack(
                        rx.grid(
                            *[
                                rx.text(header, class_name="table-heading")
                                for header in [
                                    "Document",
                                    "Category",
                                    "File details",
                                    "Uploaded by",
                                    "Linked records",
                                    "Actions",
                                ]
                            ],
                            grid_template_columns=columns,
                            class_name="table-header",
                        ),
                        rx.foreach(DocumentState.records, _document_row),
                        align="stretch",
                        spacing="0",
                        class_name="table-content",
                    ),
                    class_name="table-scroll",
                ),
            ),
        ),
    )


def _upload_form() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.text("Upload an operational document", class_name="section-title"),
            rx.text(
                "Accepted content: PDF, JPG, PNG, DOCX, or XLSX; maximum size 10 MB.",
                class_name="section-subtitle",
            ),
            rx.input(
                id="document-title",
                placeholder="Document title",
                class_name="search-input",
            ),
            rx.select(
                ["INSURANCE", "INSPECTION", "MAINTENANCE", "TRIP", "EXPENSE", "OTHER"],
                id="document-category",
                placeholder="Category",
                class_name="admin-filter-select",
            ),
            rx.input(
                id="document-file",
                type="file",
                accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx",
                class_name="search-input",
            ),
            rx.text("Optional linked record IDs", class_name="stat-label"),
            rx.grid(
                rx.input(id="document-vehicle", type="number", min="1", placeholder="Vehicle ID", class_name="search-input"),
                rx.input(id="document-trip", type="number", min="1", placeholder="Trip ID", class_name="search-input"),
                rx.input(id="document-expense", type="number", min="1", placeholder="Expense ID", class_name="search-input"),
                rx.input(id="document-incident", type="number", min="1", placeholder="Incident ID", class_name="search-input"),
                class_name="admin-user-form-grid",
            ),
            rx.hstack(
                rx.button(
                    "Upload privately",
                    on_click=DocumentState.upload_document,
                    is_disabled=DocumentState.loading,
                    class_name="primary-button",
                ),
                rx.button(
                    "Clear",
                    on_click=DocumentState.clear_upload,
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


def _replacement_form() -> rx.Component:
    return rx.cond(
        DocumentState.selected_document_id != "",
        rx.box(
            rx.vstack(
                rx.text(
                    "Replace: " + DocumentState.selected_document_title,
                    class_name="section-title",
                ),
                rx.text(
                    "The current file is preserved as a private historical version.",
                    class_name="section-subtitle",
                ),
                rx.input(
                    id="document-replacement-file",
                    type="file",
                    accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx",
                    class_name="search-input",
                ),
                rx.input(
                    id="document-replacement-reason",
                    placeholder="Required reason for replacement",
                    class_name="search-input",
                ),
                rx.hstack(
                    rx.button(
                        "Save new version",
                        on_click=DocumentState.replace_document,
                        is_disabled=DocumentState.loading,
                        class_name="primary-button",
                    ),
                    rx.button(
                        "Cancel",
                        on_click=DocumentState.clear_selection,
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


def _version_history() -> rx.Component:
    columns = (
        "90px minmax(180px, 1fr) minmax(160px, .8fr) "
        "minmax(220px, 1.3fr) minmax(180px, 1fr) minmax(250px, 1.4fr)"
    )
    return rx.cond(
        DocumentState.selected_document_id != "",
        rx.box(
            rx.vstack(
                rx.text(
                    "Version history — " + DocumentState.selected_document_title,
                    class_name="section-title",
                ),
                rx.cond(
                    (DocumentState.versions.length() == 0),
                    rx.box(
                        rx.text("No previous versions have been recorded.", class_name="state-text"),
                        class_name="state-panel",
                    ),
                    rx.box(
                        rx.vstack(
                            rx.grid(
                                *[
                                    rx.text(header, class_name="table-heading")
                                    for header in [
                                        "Version",
                                        "File",
                                        "File details",
                                        "Reason",
                                        "Uploaded by",
                                        "Created / download",
                                    ]
                                ],
                                grid_template_columns=columns,
                                class_name="table-header",
                            ),
                            rx.foreach(
                                DocumentState.versions,
                                lambda row: rx.grid(
                                    rx.text("#", row[1], class_name="table-cell"),
                                    rx.text(row[2], class_name="table-cell"),
                                    rx.text(row[3] + " · " + row[4] + " bytes", class_name="table-cell"),
                                    rx.text(row[5], class_name="table-cell"),
                                    rx.text(row[6], class_name="table-cell"),
                                    rx.hstack(
                                        rx.text(row[7], class_name="table-cell"),
                                        rx.button(
                                            "Download",
                                            on_click=DocumentState.download_version(
                                                DocumentState.selected_document_id,
                                                row[0],
                                            ),
                                            class_name="secondary-button",
                                        ),
                                        align="center",
                                        spacing="2",
                                    ),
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
            class_name="content-panel",
        ),
    )


def document_management_page() -> rx.Component:
    return rx.vstack(
        _feedback(),
        rx.box(
            rx.hstack(
                rx.vstack(
                    rx.text("Private document register", class_name="section-title"),
                    rx.text(
                        "Files are stored privately and downloaded only through authenticated access checks.",
                        class_name="section-subtitle",
                    ),
                    align="start",
                    spacing="1",
                ),
                rx.spacer(),
                rx.button(
                    "Refresh",
                    on_click=DocumentState.load_page(DocumentState.page_number),
                    is_disabled=DocumentState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="section-heading",
            ),
            rx.hstack(
                rx.input(
                    placeholder="Search title or category",
                    value=DocumentState.search,
                    on_change=DocumentState.set_search,
                    class_name="search-input",
                ),
                rx.input(
                    placeholder="Exact category",
                    value=DocumentState.category_filter,
                    on_change=DocumentState.set_category_filter,
                    class_name="search-input",
                ),
                rx.button(
                    "Search",
                    on_click=DocumentState.load_page(1),
                    is_disabled=DocumentState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="table-toolbar line-toolbar",
            ),
            _documents_table(),
            rx.hstack(
                rx.text("Matching documents: ", DocumentState.total_records, class_name="pagination-label"),
                rx.spacer(),
                rx.button(
                    "Previous",
                    on_click=DocumentState.load_page(DocumentState.page_number - 1),
                    is_disabled=(DocumentState.page_number <= 1) | DocumentState.loading,
                    class_name="secondary-button",
                ),
                rx.text("Page ", DocumentState.page_number, class_name="pagination-label"),
                rx.button(
                    "Next",
                    on_click=DocumentState.load_page(DocumentState.page_number + 1),
                    is_disabled=(~DocumentState.has_next) | DocumentState.loading,
                    class_name="secondary-button",
                ),
                align="center",
                class_name="pagination-bar",
            ),
            class_name="content-panel",
        ),
        _upload_form(),
        _replacement_form(),
        _version_history(),
        align="stretch",
        spacing="4",
    )
