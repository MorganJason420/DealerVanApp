# DealerVanApp
An integrated field-operations management platform for administering Brand Ambassadors, SIM/line distribution and registration, vehicles, Drivers, trips, field activities, incidents, operational expenses and management reporting

## Frontend API URL

The Reflex frontend reads `DEALERVAN_API_URL` when it is built. If unset, API requests
use the current origin, which is suitable when the frontend and Django API share a
reverse-proxied origin. For local development, set the variable before starting or
exporting Reflex, for example in PowerShell:

```powershell
$env:DEALERVAN_API_URL = "http://localhost:8000"
```

## Running the backend tests

Tests run against an in-memory SQLite database automatically (no PostgreSQL needed).
From `backend/`, either runner works:

```bash
python -m pytest
python manage.py test
```

PostgreSQL-only checks (row-level security in `apps/audit`) are skipped on SQLite.
Set `TESTING=0` to force the configured PostgreSQL database.
