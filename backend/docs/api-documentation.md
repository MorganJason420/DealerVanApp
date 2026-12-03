# API v1

Versioned endpoints:

- `/api/v1/accounts/register/`, `login/`, `logout/`, `me/`, `password/change/`, `approvals/<id>/`
- `/api/v1/organisation/counties/`, `outlets/`
- `/api/v1/lines/`, `lines/batches/`
- `/api/v1/fleet/vehicles/`, `maintenance/`, `compliance/`, `incidents/`
- `/api/v1/trips/`, `<id>/start/`, `<id>/complete/`, `<id>/abort/`
- `/api/v1/expenses/`
- `/api/v1/notifications/`, `notifications/<id>/read/`, `notifications/read_all/`

DRF session authentication and CSRF are used. The normalised phone number is the login identifier.
