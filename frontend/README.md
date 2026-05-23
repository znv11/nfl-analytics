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
- Team views

## Notes

- Search uses the local player index and autocomplete API.
- Player reports can show Internal Grade v1 and Availability Risk v0 when available.
- Missing data is expected for some historical, rookie, and not-yet-current 2026 records.
