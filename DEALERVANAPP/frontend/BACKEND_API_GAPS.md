# Frontend/backend integration status

The Reflex app uses the existing Django session endpoints and only displays operational data returned by Django. The `/auth-test` route is retained. The current UI does not claim that a write succeeded unless a backend response confirms it; workflows without an endpoint are labelled unavailable.

## Implemented frontend coverage

- Shared sign-in and role-specific navigation for Administrator, Brand Ambassador, and Driver.
- Session restore, active-account check, and logout through the existing Django CSRF/session endpoints.
- Responsive read-only tables with search on the current server page, server pagination, loading, empty, and error states.
- Live dashboards using existing user/line/trip/expense reports, fleet records, own-account activity, own-account incidents, and own-account notifications.
- Administrator user directory with server-side name/phone search, role/status filters, pagination, profile and current organisation details, account history, pending account creation, and approval/status actions.
- Read-only organisation, fleet, trip, expense, document, incident, notification, and audit views where the corresponding APIs exist.
- CSV/XLSX report download links for the four existing report types.

## Remaining backend/API work

- **Account history backfill:** account registrations and status actions are now recorded in the existing immutable audit log. Older status changes were not recorded by the prior implementation, so they cannot be shown or reconstructed.
- **Organisation assignments:** add read/write APIs for Brand Ambassador and Driver outlet assignments, plus county/outlet administration. Existing county/outlet endpoints are read-only and return active records only.
- **SIM workflows:** add safe allocation, transfer, deactivation, registration, and registration-history endpoints. The existing lines list scopes Brand Ambassadors to their own allocations, but does not expose SIM registration or administrative allocation actions.
- **Driver vehicle/profile:** add a driver-scoped current vehicle and assignment endpoint, with compliance details. The frontend intentionally does not query the unscoped fleet list for Drivers.
- **Trips:** expose trip stops and administrative intervention history. Driver start/complete/abort API actions exist but are not yet wired to frontend forms.
- **Incidents and field activities:** add administrative incident-response actions and outlet assignment data needed for Brand Ambassador activity entry. Read APIs are scoped by the current user where applicable.
- **Documents:** add expiry metadata/tracking and finish the upload/version-management UI. Existing document APIs provide authenticated CRUD and controlled replacement/deletion actions.
- **Reports:** PDF export and date/organisation filters are not provided. Existing report downloads support CSV and XLSX.
- **Dashboard summaries:** add server-side status/assignment/expiry aggregates so the UI can show active-account, pending-approval, registration-progress, compliance-expiry, and period-based metrics without inferring them from paginated rows.

## Development environment requirement

Browser requests use `http://localhost:8000` and include Django session cookies. Configure the Django environment with the Reflex origin in `CORS_ALLOWED_ORIGINS` (for example `http://localhost:3000`) and `CSRF_TRUSTED_ORIGINS`; keep `CORS_ALLOW_CREDENTIALS` enabled. The backend currently defaults `CORS_ALLOWED_ORIGINS` to an empty list, so cross-origin browser requests will fail until the local/deployed frontend origin is configured.
