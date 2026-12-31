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

## Status (December 2026)

The licensed grade data and the models built from it were removed. The Rankings screen, internal grades, team strength, rookie projections, historical draft years and the 2024 team view are empty until those models are rebuilt on open data. Search, player reports, the 2026 draft board, 2026 team pages and the preview watchlist still work with local data.

## Screens

- Home/search with autocomplete from local NFL, 2026 preview, and draft-prospect layers
- Player reports with career tables, college/source coverage, current contract card, return summaries when seeded, and 2026 preview context
- Rankings with Internal Grade and Contract Value modes
- Draft class view with all historical model years, 2025 rookie/current roster context, and 2026 prospect board kept separate
- Team views with 2026 roster strength and schedule/rest context kept separate from the 2024 championship-template model
- Preview watchlist for 2026 validation/no-team/free-agent/unassigned rows

## Notes

- Search uses the local player index and autocomplete API.
- Autocomplete badges should distinguish `2026 Draft`, `2025 Rookie`, `2026 Preview`, `2026 Depth`, `Free Agent`, `Unassigned`, `Retired`, `Needs Check`, and `Current` instead of collapsing everything into generic labels.
- Player navigation should use stable `player_key` values when available; run `python3 scripts/audit_player_identity.py` from the repo root after changing player links.
- Exact player-key and exact normalized-name matches must win before fuzzy/model lookup. This prevents wrong-player reports such as a preview-only player resolving to a similarly named historical player.
- Player reports can show Internal Grade v1 and Availability Risk v0 when available.
- 2026 preview cards and team preview tables should show validation flags, roster-status context, preview/local team differences, and source-labeled team override reasons when available.
- The Teams page must preserve season context: 2026 links should open 2026 preview pages, not fall back to 2024 team cards.
- Team badges should preserve the page's season context when the source screen is season-specific.
- The Draft page must keep access to historical model years while clearly labeling 2026 Draft Class and 2025 Draft Class views.
- The Preview page is an audit/worklist view. It should expose uncertainty clearly and must not imply unvalidated rows are trusted roster truth.
- Missing data is expected for some historical, rookie, and not-yet-current 2026 records.
