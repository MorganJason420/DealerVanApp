import json

import reflex as rx

from .portal_state import API_BASE, CSRF_URL, PortalState

DOCUMENTS_URL = f"{API_BASE}/api/v1/documents/"


class DocumentState(rx.State):
    loading: bool = False
    error: str = ""
    success: str = ""
    search: str = ""
    category_filter: str = ""
    page_number: int = 1
    total_records: int = 0
    has_next: bool = False
    records: list[list[str]] = rx.field(default_factory=list)
    selected_document_id: str = ""
    selected_document_title: str = ""
    versions: list[list[str]] = rx.field(default_factory=list)

    @rx.event
    def load_page(self, page_number: int = 1):
        self.page_number = max(1, page_number)
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            const apiBase = {json.dumps(API_BASE)};
            const fetchJson = async (path) => {{
                const response = await fetch(apiBase + path, {{ credentials: 'include' }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) {{
                    const detail = data.detail;
                    const messages = detail && typeof detail === 'object'
                        ? Object.values(detail).flat(Infinity)
                        : Object.values(data).flat(Infinity);
                    throw new Error((typeof detail === 'string' && detail) ||
                        (messages.length ? String(messages[0]) :
                        'Request failed (HTTP ' + response.status + ').'));
                }}
                return data;
            }};
            try {{
                // Start loading the data while the session is checked.
                const dataPromise = (async () => {{
                    const params = new URLSearchParams({{
                        page_size: '50',
                        page: String({json.dumps(self.page_number)})
                    }});
                    if ({json.dumps(self.search.strip())}) {{
                        params.set('search', {json.dumps(self.search.strip())});
                    }}
                    if ({json.dumps(self.category_filter.strip())}) {{
                        params.set('category', {json.dumps(self.category_filter.strip())});
                    }}
                    const result = await fetchJson('/api/v1/documents/?' + params.toString());
                    const rows = (Array.isArray(result.results) ? result.results : []).map((doc) => [
                        String(doc.id), doc.title || '', doc.category || '',
                        doc.file_name || '', doc.mime_type || '', String(doc.size || 0),
                        doc.uploaded_by_name || '', doc.vehicle == null ? '' : String(doc.vehicle),
                        doc.trip == null ? '' : String(doc.trip),
                        doc.expense == null ? '' : String(doc.expense),
                        doc.incident == null ? '' : String(doc.incident),
                        String(doc.version_count || 0), doc.created_at || '',
                        doc.download_url || ''
                    ]);
                    return JSON.stringify({{
                        status: 'ok',
                        rows,
                        count: Number(result.count || 0),
                        has_next: Boolean(result.next)
                    }});
                }})();
                dataPromise.catch(() => {{}});
                const user = await fetchJson('/api/v1/accounts/me/');
                if (user.status !== 'ACTIVE') return JSON.stringify({{ status: 'inactive' }});
                if (user.role !== 'ADMINISTRATOR') return JSON.stringify({{ status: 'forbidden' }});
                return await dataPromise;
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message }});
            }}
        }})()
        """
        return rx.call_script(script, callback=DocumentState.handle_load_result)

    @rx.event
    def handle_load_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The document response could not be read."
            return
        if data.get("status") in ("inactive", "anonymous"):
            self.error = "Your active account session is required."
            # Let the portal confirm the session and show the sign-in screen.
            return PortalState.recheck_session
        if data.get("status") == "forbidden":
            self.error = "Document management is only available to Administrators."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Documents could not be loaded.")
            return
        self.records = data.get("rows", [])
        self.total_records = int(data.get("count", len(self.records)))
        self.has_next = bool(data.get("has_next", False))
        self.error = ""

    @rx.event
    def set_search(self, value: str):
        self.search = value
        self.page_number = 1

    @rx.event
    def set_category_filter(self, value: str):
        self.category_filter = value
        self.page_number = 1

    @rx.event
    def upload_document(self):
        self.loading = True
        self.error = ""
        script = f"""
        (async () => {{
            try {{
                const file = document.getElementById('document-file').files[0];
                const title = document.getElementById('document-title').value.trim();
                const category = document.getElementById('document-category').value;
                if (!file || !title || !category) {{
                    return JSON.stringify({{ status: 'error', message: 'Enter a title and category and choose a file.' }});
                }}
                if (file.size > 10 * 1024 * 1024) {{
                    return JSON.stringify({{ status: 'error', message: 'The file exceeds the 10 MB limit.' }});
                }}
                const data = new FormData();
                data.append('title', title);
                data.append('category', category);
                data.append('file', file);
                for (const field of ['vehicle', 'trip', 'expense', 'incident']) {{
                    const value = document.getElementById('document-' + field).value.trim();
                    if (value) data.append(field, value);
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) throw new Error('Could not obtain a CSRF token.');
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(DOCUMENTS_URL)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'X-CSRFToken': csrf.csrfToken }},
                    body: data
                }});
                let result = {{}};
                try {{ result = await response.json(); }} catch (error) {{ result = {{}}; }}
                if (!response.ok) {{
                    const detail = result.detail;
                    const message = (detail && typeof detail === 'string') ||
                        (Object.values(result).flat(Infinity)[0]) ||
                        ('Upload failed (HTTP ' + response.status + ').');
                    throw new Error(String(message));
                }}
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message || 'Document upload failed.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=DocumentState.handle_mutation_result)

    @rx.event
    def replace_document(self):
        if not self.selected_document_id:
            self.error = "Choose a document to replace."
            return
        self.loading = True
        self.error = ""
        url = f"{DOCUMENTS_URL}{self.selected_document_id}/replace/"
        script = f"""
        (async () => {{
            try {{
                const file = document.getElementById('document-replacement-file').files[0];
                const reason = document.getElementById('document-replacement-reason').value.trim();
                if (!file || !reason) {{
                    return JSON.stringify({{ status: 'error', message: 'Choose a replacement file and enter the reason.' }});
                }}
                if (file.size > 10 * 1024 * 1024) {{
                    return JSON.stringify({{ status: 'error', message: 'The file exceeds the 10 MB limit.' }});
                }}
                if (!window.confirm('Save a new version and preserve the current document?')) {{
                    return JSON.stringify({{ status: 'cancelled' }});
                }}
                const data = new FormData();
                data.append('file', file);
                data.append('reason', reason);
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) throw new Error('Could not obtain a CSRF token.');
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(url)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'X-CSRFToken': csrf.csrfToken }},
                    body: data
                }});
                let result = {{}};
                try {{ result = await response.json(); }} catch (error) {{ result = {{}}; }}
                if (!response.ok) {{
                    const detail = result.detail;
                    throw new Error((detail && typeof detail === 'string') ||
                        String(Object.values(result).flat(Infinity)[0] || 'Replacement failed.'));
                }}
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message || 'Replacement failed.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=DocumentState.handle_mutation_result)

    @rx.event
    def delete_document(self, document_id: str):
        self.loading = True
        self.error = ""
        url = f"{DOCUMENTS_URL}{document_id}/delete_controlled/"
        script = f"""
        (async () => {{
            try {{
                const reason = window.prompt('Reason for retiring this document:');
                if (reason === null) return JSON.stringify({{ status: 'cancelled' }});
                if (!reason.trim()) return JSON.stringify({{ status: 'error', message: 'A reason is required.' }});
                if (!window.confirm('Retire this document? Its stored files and history will be preserved.')) {{
                    return JSON.stringify({{ status: 'cancelled' }});
                }}
                const csrfResponse = await fetch({json.dumps(CSRF_URL)}, {{ credentials: 'include' }});
                if (!csrfResponse.ok) throw new Error('Could not obtain a CSRF token.');
                const csrf = await csrfResponse.json();
                const response = await fetch({json.dumps(url)}, {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{ 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrfToken }},
                    body: JSON.stringify({{ reason: reason.trim() }})
                }});
                let result = {{}};
                try {{ result = await response.json(); }} catch (error) {{ result = {{}}; }}
                if (!response.ok) throw new Error(result.detail || 'Document retirement failed.');
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message || 'Document retirement failed.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=DocumentState.handle_mutation_result)

    @rx.event
    def download_document(self, document_id: str):
        return self._download(
            f"{DOCUMENTS_URL}{document_id}/download/"
        )

    @rx.event
    def download_version(self, document_id: str, version_id: str):
        return self._download(
            f"{DOCUMENTS_URL}{document_id}/versions/{version_id}/download/"
        )

    def _download(self, path: str):
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(path)}, {{ credentials: 'include' }});
                if (!response.ok) throw new Error('Download failed (HTTP ' + response.status + ').');
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = response.headers.get('Content-Disposition')?.split('filename=')[1]?.replaceAll('"', '') || 'document';
                link.click();
                window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
                return JSON.stringify({{ status: 'ok' }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message || 'Download failed.' }});
            }}
        }})()
        """
        return rx.call_script(script, callback=DocumentState.handle_download_result)

    @rx.event
    def handle_download_result(self, result: str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The download response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The document download failed.")

    @rx.event
    def load_versions(self, document_id: str, title: str):
        self.loading = True
        self.error = ""
        url = f"{DOCUMENTS_URL}{document_id}/versions/"
        script = f"""
        (async () => {{
            try {{
                const response = await fetch({json.dumps(url)}, {{ credentials: 'include' }});
                let data = {{}};
                try {{ data = await response.json(); }} catch (error) {{ data = {{}}; }}
                if (!response.ok) throw new Error(data.detail || 'Version history could not be loaded.');
                return JSON.stringify({{
                    status: 'ok',
                    rows: data.map((version) => [
                        String(version.id), String(version.version), version.file_name || '',
                        version.mime_type || '', String(version.size || 0),
                        version.reason || '', version.uploaded_by_name || '',
                        version.created_at || ''
                    ])
                }});
            }} catch (error) {{
                return JSON.stringify({{ status: 'error', message: error.message }});
            }}
        }})()
        """
        self.selected_document_id = document_id
        self.selected_document_title = title
        return rx.call_script(script, callback=DocumentState.handle_versions_result)

    @rx.event
    def select_document(self, document_id: str, title: str):
        self.selected_document_id = document_id
        self.selected_document_title = title
        self.versions = []

    @rx.event
    def handle_versions_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The document history response could not be read."
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "Document history could not be loaded.")
            return
        self.versions = data.get("rows", [])
        self.error = ""

    @rx.event
    def clear_upload(self):
        self.error = ""
        return rx.call_script(
            "['document-title','document-category','document-file','document-vehicle',"
            "'document-trip','document-expense','document-incident'].forEach((id) => { "
            "const field = document.getElementById(id); if (field) field.value = ''; });"
        )

    @rx.event
    def clear_selection(self):
        self.selected_document_id = ""
        self.selected_document_title = ""
        self.versions = []
        return rx.call_script(
            "['document-replacement-file','document-replacement-reason'].forEach((id) => { "
            "const field = document.getElementById(id); if (field) field.value = ''; });"
        )

    @rx.event
    def handle_mutation_result(self, result: str):
        self.loading = False
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            self.error = "The document operation response could not be read."
            return
        if data.get("status") == "cancelled":
            return
        if data.get("status") != "ok":
            self.error = data.get("message", "The document operation failed.")
            return
        self.success = "Document operation completed."
        self.error = ""
        self.selected_document_id = ""
        self.selected_document_title = ""
        self.versions = []
        return DocumentState.load_page(self.page_number)
