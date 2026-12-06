# DealerVanApp Implementation Progress

Statuses distinguish implementation, automated/local tests, and live verification. `LIVE VERIFIED` requires an actual application integration run, not compilation or automated tests.

**Database status correction (5 December 2026):** The seven previously pending documents, fleet, and trips migrations are now recorded as applied on the configured `dealervanapp` database. Their expected columns, indexes, constraints, and trip-history table were observed, with FORCE RLS and the audit trigger still enabled. The actor and backup/restore verification preceding their application are unknown. Earlier entries below describing those migrations as pending describe the state before this observation, not the current database state.

## UI refresh restoration

- **Status:** Implemented locally; not deployed or live verified.
- Restored the shared light palette, typography, dashboard styling, responsive layouts, input focus glow, mobile navigation close control, and Driver assigned-vehicle cards while preserving the current logo and hosting ports.
- **Validation:** Reflex 0.11.0 dry compilation passed, targeted Ruff checks passed with the existing E501 exception, and Pylance syntax checks passed for the changed Python files. The earlier visual checks were performed on the previous project layout; the restored version has not been rechecked in a browser. The populated Driver card, forced-colors focus, and end-to-end live behavior remain unverified.
- No production database changes or deployment were made as part of this restoration.

## Module 1 — Organisation management

- **Overall status:** TESTED
- **Backend status:** TESTED
- **Frontend status:** IMPLEMENTED
- **Backend implementation:** Administrator-only county and outlet list, detail, create, update, search, and filter APIs. Existing ambassador and driver assignments and Fleet vehicle assignments are now managed through effective-dated APIs with role, activity, relationship, date-range, and overlap validation. Assignment and organisation changes create append-only audit events. Records cannot be deleted.
- **Frontend implementation:** County management and detail panel; outlet management, county/status filters and detail panel; assignment creation, date updates and history tables. Transfers are performed by ending an assignment and creating the next one.
- **Database changes:** Added indexes and valid-date check constraints for existing Fleet vehicle assignment models in `backend/apps/fleet/migrations/0002_vehicledriverassignment_fleet_vehic_vehicle_3037a5_idx_and_more.py`. The migration was applied to the temporary test database. It has not been applied to a persistent development or production database.
- **Permissions and security:** All organisation write, detail, listing, assignment-history, and assignment-option endpoints require an active Administrator. Related users must be active and have the expected role; assignments require an active outlet in an active county. Transactions, subject-row locks, and audit writes protect assignment changes.
- **Automated checks:** Django system check passed; migration consistency check passed; 8 organisation/trip tests passed; Reflex frontend export/production compilation passed; Ruff passed with `RUF012` ignored for Django/DRF class configuration declarations.
- **Live integration test:** NOT RUN. No browser interaction against a running Django service or persistent database was performed.
- **Remaining gaps:** Inspect existing vehicle assignment date ranges before applying the new check constraints; persistent data was not examined. Apply the migration through the normal development deployment process, then run a browser-to-Django integration check against that database. The Reflex compilation confirms the page builds but does not verify interactive browser behavior or a live database connection.

## Stage 1 — PostgreSQL actor context and RLS

- **Status:** TESTED
- **Implementation:** `ActorContextMiddleware` now sets actor id and role as connection-level PostgreSQL settings before request handling and resets both to anonymous values in `finally`. This keeps context available to view SQL while preventing identity reuse across requests, including when a request raises. Non-PostgreSQL behavior is unchanged.
- **RLS preservation:** No RLS policy, FORCE RLS setting, database permission, or bypass role was changed.
- **PostgreSQL integration tests:** `apps.audit.tests.ActorContextRlsTests` ran against the isolated PostgreSQL test database `test_dealervanapp_actorctx_20261204_2015`. Both `trips_trip` and `notifications_notification` were confirmed to have RLS enabled and forced. Administrator, Brand Ambassador, Driver, and anonymous query visibility passed; sequential requests and exception cleanup confirmed actor context reset.
- **Test database:** The test runner created this previously absent database, applied migrations there (including Fleet 0002), and retained it with `--keepdb`. The existing `dealervanapp` database was not migrated or written to.
- **Checks:** `manage.py check` passed; Ruff passed for the changed Python files; `git diff --check` passed; Pylance reported no diagnostics in either changed Python file.

## Stage 2 — Migration safety

- **Status:** BLOCKED — do not migrate the existing `dealervanapp` database yet.
- **Read-only database check:** Fleet 0002 remains unapplied. The current counts for assignment rows violating the new effective-date constraints are zero in both Fleet assignment tables. Trips and notifications still have RLS enabled and forced.
- **Migration effect:** Fleet 0002 adds three indexes and two effective-date check constraints. The zero invalid-row counts address the known data constraint risk, but do not replace a verified backup and restore.
- **Backup status:** Two local dump files are zero bytes and one is 149,838 bytes; none has been validated or restored. `pg_dump`, `pg_restore`, and `psql` are unavailable on PATH. The connected PostgreSQL 18.7 role is not a superuser and does not have `BYPASSRLS`; no privilege or RLS changes will be made to work around this.
- **Required procedure before migrating the existing database:**
  1. Use approved PostgreSQL client tools and an already-authorized backup identity able to capture every row despite FORCE RLS; do not use row-security-filtered dumps as a full backup and do not weaken RLS or grant bypass privileges.
  2. Create a new custom-format database backup and verify the archive can be listed/read with `pg_restore`.
  3. Restore the backup to a separate disposable PostgreSQL database using fail-fast restore options. Compare schema, table/large-object coverage, row counts, sequences, RLS policies/FORCE flags, and audit triggers with the source.
  4. Only after restore completeness is established, apply Fleet 0002 to that restored copy and verify constraints/indexes and application tests there.
  5. Migrate the existing database only after the verified restore and migration-on-copy results are available, through the approved maintenance procedure.
- **Current action:** No migration was applied to the existing database.

## Remaining modules

| Module | Status |
|---|---|
| 2 — SIM inventory and batches | TESTED — browser/live integration not verified |
| 3 — Fleet, maintenance and compliance | TESTED — browser/live integration not verified |
| 4 — Trips and incidents | TESTED — PostgreSQL backend tests pass; live browser verification remains |
| 5 — Expenses | TESTED — focused API tests and Reflex compilation pass; live browser verification remains |
| 6 — Documents and notifications | TESTED — focused PostgreSQL API tests and no-SSR Reflex export pass; live browser verification remains |
| 8 — Reporting and audit | TESTED — live verification not run |
| 9 — Authentication and frontend completion | IN PROGRESS — API tests and Reflex compilation pass; live verification not run |

## Stage 3 — SIM/line management

- **Status:** TESTED; not live verified.
- **Backend implementation:** Administrator APIs support batch create/edit, single and bulk line creation, single and bulk allocation, transfer, deactivation, and allocation history. Brand Ambassadors can register only lines currently allocated to them. Serial numbers are normalized; duplicate entries and invalid lifecycle transitions are rejected atomically. Transfers close the prior effective-dated allocation and create a new history record while preserving registration history.
- **Frontend implementation:** Administrator screens provide batch management, bulk inventory entry, inventory search/status/batch filters, single allocation/transfer/deactivation, bulk allocation selection, and allocation history. Brand Ambassadors can search allocated lines and register by manual serial entry or browser QR/Code 128 scanning when `BarcodeDetector` and camera permissions are available.
- **Database changes:** No model changes or migrations were introduced.
- **Permissions and security:** Administrator-only write and history endpoints; active-user inventory reads are scoped to the Administrator or the authenticated Brand Ambassador's own lines; registration requires an active Brand Ambassador, current ownership, active allocation history, and explicit activation confirmation. Sensitive operations are transaction-wrapped and audited.
- **Automated verification:** 7 PostgreSQL integration tests passed across RLS actor-context and SIM lifecycle suites; Django system check and migration consistency check passed; Ruff passed for changed backend and frontend Python files; Reflex production export/compile passed; `git diff --check` passed.
- **Live integration:** NOT RUN. The SIM UI has not been exercised in a browser against a running Django API. Camera scanning behavior is also unverified on a supported device/browser.
- **Remaining gaps:** No external carrier activation integration exists; registration records the Brand Ambassador's activation confirmation. Browser interaction, scanner permissions/support, and end-to-end frontend-to-API workflows remain to be verified. The existing PostgreSQL `dealervanapp` database remains untouched; Fleet 0002 is still blocked by the backup/restore gate documented above.

## Stage 4 — Fleet, maintenance, and compliance

- **Status:** TESTED; not live verified.
- **Backend implementation:** Vehicle create/edit/list/retrieve is Administrator-only for writes and provides Driver-scoped reads for currently assigned vehicles. Vehicle status changes require an explicit reason, use validated transitions, reject conflicting scheduled/active trips, require an active outlet assignment before setting `ASSIGNED`, and require assignments to be ended before setting `AVAILABLE` or retiring a vehicle. Status changes and vehicle creation are retained in status history and the audit log. Maintenance and compliance are append-only create/list/retrieve APIs with validation and audit events. Compliance alerts return expired records and records expiring within a requested 0–365 day window.
- **Assignment handling:** Existing effective-dated vehicle/outlet and vehicle/Driver APIs and the shared Organisation assignment UI are reused. New assignments are rejected for vehicles that are under maintenance, on a trip, out of service, or retired. Existing assignment history remains available through the organisation APIs and vehicle history endpoint.
- **Frontend implementation:** Added vehicle create/edit, status transition, history, maintenance entry/history, compliance entry/history, expiry-warning views, and a Driver-scoped assigned-vehicle page using the existing Reflex shell.
- **Database changes:** Added Fleet migration `0003_vehicle_under_maintenance_status.py` to map legacy `MAINTENANCE` values to `UNDER_MAINTENANCE` and update model choices. It depends on Fleet 0002. The test runner applied it only to the isolated PostgreSQL test database; neither 0002 nor 0003 was applied to the existing `dealervanapp` database.
- **Permissions and security:** Fleet management, history, maintenance, and compliance writes are Administrator-only. Driver vehicle reads are limited to effective-dated active vehicle/Driver assignments. Maintenance and compliance records cannot be updated or deleted through the API.
- **Automated verification:** 17 Fleet/trip/organisation PostgreSQL integration tests passed; Django system check and migration consistency check passed; Ruff passed for changed backend and frontend Python files; Reflex production export/compile passed; `git diff --check` passed.
- **Live integration:** NOT RUN. The pages have not been exercised in a browser against a running Django API or persistent operational database.
- **Remaining gaps:** Trip workflows do not yet drive the vehicle `ON_TRIP` transition; that integration belongs to Stage 5. Browser interaction and expiry-alert presentation remain unverified. Applying Fleet 0002/0003 to the existing database remains blocked by the backup/restore gate in Stage 2.

## Stage 5 — Trips and field operations

- **Status:** TESTED; PostgreSQL backend tests pass and Reflex frontend compiled, not live verified.
- **Backend implementation:** Administrator trip creation and assignment require an active Driver, matching active Driver/outlet and vehicle/outlet/Driver assignments, eligible vehicle status, current compliance, and no same-day Driver/vehicle conflict. Driver trip start, completion, and abort validate assignment, status, and odometer readings; update vehicle status and current odometer; and create append-only trip status and audit history. Administrators can cancel scheduled trips and intervene in active trips with a reason and end odometer. Trip stops support Administrator planning and Driver arrival/departure records. Drivers can report incidents only for vehicles assigned to them; incident status changes and history are Administrator-only and audited. Incidents support validated PDF/JPG/PNG/DOCX/XLSX attachments up to 10 MB, scoped metadata listing, and authenticated download through the incident's object-level access check.
- **Frontend implementation:** Added Administrator trip assignment/cancellation/intervention and stop planning; Driver trip start/completion/abort, stop events, and incident reporting with an optional attachment; trip and incident search, pagination, status/incident history, attachment download, loading, empty, error, and success states.
- **Database changes:** Added `backend/apps/trips/migrations/0002_trip_outlet_history.py` for protected outlet context, protected stops, and append-only trip status history. Added Fleet migrations `0004_vehicle_current_odometer.py` and `0005_protect_incident_history.py`. These migrations ran only on the isolated retained PostgreSQL test database; none was applied to the operational `dealervanapp` database.
- **Permissions and security:** Trip and stop queries are Administrator-wide or scoped to the signed-in Driver; only Administrators can create/assign, cancel, manage stops, and intervene. Incident reads are Administrator-wide or scoped to the reporting Driver; incident status changes require an Administrator. Request actor context remains request-scoped and is reset after every request. No RLS policy, FORCE RLS setting, role privilege, or operational database data was changed.
- **Automated verification:** Combined PostgreSQL tests: `manage.py test apps.trips.tests apps.fleet.tests apps.audit.tests --keepdb --verbosity 2` passed (20 tests, including incident attachment coverage). Django `check` and `makemigrations --check --dry-run` passed. Ruff `E`, `F`, and `I` checks passed for changed files when excluding the existing `E501` findings in `portal_state.py`. Reflex production frontend export/compile passed.
- **Live integration:** NOT RUN. The pages have not been exercised in a browser against a running Django service or persistent database.
- **Remaining gaps:** The end-to-end browser workflow has not been run. General operational document versioning, replacement, and access controls remain for Stage 7; incident file access is limited to the scoped incident endpoints added here. Migration application to the existing database remains blocked by the verified-backup-and-restore gate in Stage 2.

## Stage 6 — Expenses

- **Status:** TESTED; backend API tests pass and Reflex frontend compiles, not live verified.
- **Backend implementation:** Administrator-only expense listing, creation, and detail access with category/date/vehicle/outlet/status filters and text search. Fuel expenses require liters, unit price, a vehicle/outlet assignment valid on the expense date, and an amount matching the rounded product. Airtime expenses require a valid international-format recipient number and network. Corrections use an atomic void-and-replace action that preserves both expense rows, requires a reason, prevents replacing an already-voided expense, and writes audit events for both records.
- **Frontend implementation:** Added and wired an Administrator expense register with search, category/date filters, pagination, vehicle/outlet selection, fuel and airtime details, success/error/loading/empty states, and a confirmed void-and-replace form.
- **Database changes:** No new models or migrations.
- **Permissions and security:** Expense APIs require an active Administrator. Update and delete methods are disabled; corrections are preserved through the transactional replacement endpoint. Expense creation and replacement are audit logged.
- **Automated verification:** Four expense API tests passed, covering fuel reconciliation, airtime validation, void-and-replace history/audit/report behavior, and non-Administrator restrictions. Django `check` and `makemigrations --check --dry-run` passed. Ruff `E`, `F`, and `I` checks passed for changed expense modules. Reflex production frontend export/compile passed.
- **Live integration:** NOT RUN. No browser interaction against a running Django API or persistent operational database was performed.
- **Remaining gaps:** Expense form interactions and reporting filters have not been exercised in a browser. Receipt/file handling is not part of this stage and remains subject to Stage 7's private-document workflow. Migration application to the existing database remains blocked by the verified-backup-and-restore gate in Stage 2.

## Stage 7 — Documents and notifications

- **Status:** TESTED; focused PostgreSQL API tests and no-SSR Reflex export pass, not live verified.
- **Document backend:** Added a dedicated private local storage root and configured Django 5.2 `STORAGES` for the existing private S3 option. Document and version serializers no longer expose file URLs. Authenticated downloads enforce Administrator-or-owner visibility; uploads are checked by file content and capped at 10 MB. Replacement snapshots the previous file and metadata, records a reason, stores version metadata, and audits the change. Controlled retirement is Administrator-only, reason-required, soft-deletes metadata, retains files/history, and is audited.
- **Document frontend:** Added the Administrator document register, search/category filters, multipart upload with optional record links, authenticated download, version history/download, replacement, and controlled retirement workflows.
- **Legacy file handling:** The private storage backend can still read existing local files that remain under the legacy `MEDIA_ROOT`, but does not relocate or delete them. The Django URL configuration does not expose a media route; a deployment must also ensure the web server does not serve the legacy media directory publicly and should plan a backed-up migration of historic files.
- **Notification backend:** Active users can list only their own notifications, filter/search, mark one or all as read, and view delivery history. Administrators can create persistent in-app notifications for active users. Recipient-row locking and optional dedupe keys make retries idempotent; notification creation and an in-app delivery record are persisted atomically and audited.
- **Notification frontend:** Added role-scoped inboxes for Administrators, Brand Ambassadors, and Drivers with read/unread filtering, per-message/read-all actions, delivery history, and an Administrator send form.
- **Database changes:** Added document storage state migration `backend/apps/documents/migrations/0002_alter_document_file_alter_documentversion_file.py` and document-version metadata migration `backend/apps/documents/migrations/0003_documentversion_checksum_documentversion_mime_type_and_more.py`. Both ran only on the retained PostgreSQL test database; no operational database was migrated.
- **Permissions and security:** Document reads/downloads are scoped to active Administrators or the uploader; non-Administrators cannot associate files with operational records or retire documents. Notifications are recipient-scoped; only Administrators may create them. Existing FORCE RLS settings and policies were not changed.
- **Automated verification:** `manage.py test apps.documents.tests apps.notifications.tests --keepdb --verbosity 2` passed (9 tests); Django `check` and `makemigrations --check --dry-run` passed; targeted Ruff checks passed; `reflex export --frontend-only --no-zip --no-ssr` passed. The default SSR export compiled but failed prerendering `/` due a timeout.
- **Live integration:** NOT RUN. No browser interaction against a running Django API or persistent operational database was performed.
- **Remaining gaps:** Operational trip/SIM/fleet events do not yet automatically generate notifications; notifications are currently created through the Administrator workflow. No external delivery/retry integrations were introduced. Legacy file relocation, production storage/S3 verification, browser testing, and migration application remain outstanding.

## Stage 8 — Reporting and audit

- **Status:** TESTED; PostgreSQL API tests and Reflex frontend compilation pass, not live verified.
- **Backend implementation:** Preserved the grouped summary response used by dashboard metrics and added detailed reports for users, SIM inventory, SIM registrations, trips, expenses, fleet, maintenance, compliance, incidents, and organisation assignments/field activity. Detailed reports accept applicable date, county, outlet, user, vehicle, batch, and trip filters. CSV, XLSX, and PDF exports use the same selected report filters; spreadsheet formula-leading text is escaped.
- **Frontend implementation:** Added Administrator report pages for every detailed report, date and record-ID filters, loading/empty/error states, and CSV/XLSX/PDF downloads. Report pages are registered in the existing navigation and retain the shared Reflex application shell.
- **Database changes:** No models or migrations were added. Fleet 0002/0003 and all other operational migrations remain unapplied to the existing `dealervanapp` database under the backup/restore safety gate.
- **Permissions and audit:** Report endpoints require Administrator permission. The existing read-only Administrator audit endpoint and PostgreSQL append-only audit trigger remain unchanged; no RLS, audit trigger, or database privileges were weakened.
- **Automated verification:** `manage.py test apps.reporting.tests --keepdb --verbosity 2` passed (4 tests) against the retained PostgreSQL test database, including filter behavior, report permission checks, summary compatibility, and CSV/XLSX/PDF output. `manage.py check` and `manage.py makemigrations --check --dry-run` passed. Ruff passed for the changed reporting backend and Reflex files. `reflex export --frontend-only --no-zip --no-ssr` passed.
- **Live integration:** NOT RUN. Report pages and download links have not been exercised in a browser against a running Django service and persistent operational database.
- **Remaining gaps:** Browser verification and any production-sized export/load testing remain outstanding. Filters accept record IDs rather than loading labelled county/outlet/user/vehicle/batch selectors. Audit immutability relies on the existing PostgreSQL trigger and has not been independently re-tested against the live database.

## Stage 9 — Authentication and frontend completion

- **Status:** IN PROGRESS; authentication API tests and Reflex frontend compilation pass, not live verified.
- **Authentication backend:** Added an audited Administrator-assisted temporary-password reset endpoint with required reason, self-reset prevention, Django password validation, and no password material in audit records. Public registration continues to create pending accounts and now rejects Administrator-role self-registration. Password changes retain the current session and append an audit event.
- **Authentication frontend:** Added a pending-registration form for Brand Ambassadors and Drivers, role-specific password-change pages, and a password-recovery panel in the Administrator user profile. Password fields remain in the browser DOM only, are cleared after requests, and are not put into Reflex state. The recovery UI instructs Administrators to verify identity and deliver temporary credentials over a verified private channel.
- **API configuration:** Frontend API requests now use `DEALERVAN_API_URL`; an unset value uses same-origin API paths. The root README documents setting the variable for local development.
- **Automated verification:** Combined `manage.py test apps.accounts.tests apps.reporting.tests --keepdb --verbosity 2` passed (18 PostgreSQL-backed tests). The full operational module suite later passed (63 tests; command recorded under Stage 10). Django `check` and migration consistency checks passed. Targeted Ruff `E`, `F`, and `I` checks passed (existing Django/DRF `RUF012` class-configuration warnings and repository `E501` exceptions excluded). Reflex no-SSR export/compile passed.
- **Live integration:** NOT RUN. Registration, login, password changes, and Administrator-assisted recovery have not been exercised in a browser against a running Django service.
- **Remaining gaps:** The reset flow does not enforce a password change on first use; it directs the user to the password-change page. Authentication and the new account pages need browser verification. Continue checking role navigation, frontend error states, mobile layout, and any remaining authentication requirements before marking this stage complete.

## Stage 10 — Final verification

- **Status:** AUTOMATED TESTS PASSED; browser and production verification remain outstanding.
- **Django checks:** `manage.py check` passed. `manage.py makemigrations --check --dry-run` reported no model changes requiring migrations.
- **PostgreSQL tests:** `manage.py test apps.accounts.tests apps.audit.tests apps.documents.tests apps.expenses.tests apps.fleet.tests apps.lines.tests apps.notifications.tests apps.organisation.tests apps.reporting.tests apps.trips.tests --keepdb --verbosity 1` passed all 63 tests against the retained PostgreSQL test database.
- **Lint and frontend:** Targeted Ruff checks passed for changed code, with documented existing `E501` and Django/DRF `RUF012` exceptions. `reflex export --frontend-only --no-zip --no-ssr` compiled successfully.
- **Database safety:** Test migrations ran only against the retained test database. No migration was applied to the operational `dealervanapp` database. Fleet and other pending migrations remain blocked until a full PostgreSQL backup is restored and verified on a disposable database.
- **Browser/live verification:** NOT RUN. No browser automation client was available in this session; export compilation does not prove browser behavior or live API integration.
- **Production readiness:** NOT VERIFIED. Backup/restore, pending operational migrations, storage deployment configuration, live PostgreSQL/RLS, and browser workflows remain release gates.

## Follow-up — Reporting and frontend reliability

- **Reporting backend:** Unsupported filters and filters on grouped summaries are rejected rather than silently ignored. Organisation reports no longer include rows unrelated to a requested user or vehicle, and combined user county/outlet filters must match the same assignment. XLSX exports serialize timezone-aware timestamps as ISO 8601 strings.
- **Frontend:** Report pages show only the filters supported by each report, and exports use the last successfully applied filters. Registration uses the selected role instead of reading a value from the select trigger. Protected pages now check the session before loading page-specific state, including on direct navigation and refresh.
- **Automated verification:** `TESTING=true python manage.py test apps.reporting.tests --verbosity 1` passed eight tests using an isolated in-memory SQLite database. This does not establish PostgreSQL integration. Django `check`, `makemigrations --check --dry-run`, targeted Ruff `E`, `F`, and `I` checks, `git diff --check`, and Pylance syntax checks passed.
- **Frontend verification blocker:** The Windows Application Control policy blocked `frontend\\.venv\\Scripts\\reflex.exe`, so this follow-up could not be compiled with Reflex. An existing frontend page on port 3000 was reachable, but its Reflex backend on port 8100 was unavailable; the browser displayed a WebSocket connection error. The new frontend changes and role workflows are not browser-verified.
- **Remaining:** Obtain an authorized complete database and media backup and verify a restore; verify storage and browser role journeys; resolve the blocked Reflex executable through the system administrator; rerun frontend compilation and investigate the earlier SSR timeout once authorized. Automatic operational notifications, recovery password-change enforcement, labelled report selectors, and production readiness remain incomplete.
