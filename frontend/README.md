# Sports Analytics Frontend

React + Vite frontend for the local NFL analytics app.

## Run

From `frontend/`:

```bash
npm run dev
```

The app talks to the FastAPI backend through `/api`, so the API should also be running from the project root:

```bash
python3 -m uvicorn api.main:app --reload
```

## Current Screens

- Home/search
- Player reports
- Rankings with Internal Grade and Contract Value modes
- Rookie projections
- Team views with 2026 roster strength and schedule/rest context

## Notes

- Search uses the local player index and autocomplete API.
- Player navigation should use stable `player_key` values when available; run `python3 scripts/audit_player_identity.py` from the repo root after changing player links.
- Player reports can show Internal Grade v1 and Availability Risk v0 when available.
- Missing data is expected for some historical, rookie, and not-yet-current 2026 records.
