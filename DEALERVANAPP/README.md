# DealerVanApp
An integrated field-operations management platform for administering Brand Ambassadors, SIM/line distribution and registration, vehicles, Drivers, trips, field activities, incidents, operational expenses and management reporting

## Frontend API URL

The Reflex frontend reads `DEALERVAN_API_URL` when it is built. If unset, API requests
go to `http://localhost:8000`, which suits local development with Django's default
`runserver`. Set the variable before starting or exporting Reflex for any other
environment, including production, for example:

```bash
export DEALERVAN_API_URL="https://api.example.com"
```

```powershell
$env:DEALERVAN_API_URL = "https://api.example.com"
```
