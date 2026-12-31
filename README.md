# NFL Player Analytics Platform

> **Status, 2026-12-31:** PFF data, and the grades, models and rankings built from it, were removed. Features that depended on them don't work until rebuilt on other data. Some sections below describe the earlier version. See `docs/pff-removal/NOTES.md`.

End-to-end system for evaluating NFL player value, internal grades, rookie projections, availability risk, and team strength from local NFL datasets. Serves results through a FastAPI backend and React frontend.

Before making meaningful changes, read `PROJECT_CHARTER.md`. It contains the project purpose, safety rules, current stable base, model philosophy, and near-term plan.

## What It Does

- **Surplus value modeling** — predicts what a player is worth on the open market vs. their actual cap hit, for offense, defense, and offensive line separately
- **Rookie projection** — projects 3-year PFF grade averages using pre-draft signals (combine, college PFF grades, recruiting ranking, draft capital)
- **Team roster audit** — scores each of the 32 teams against a championship-caliber template across the unit grades available in the local gap model
- **Internal grades** — position-aware local grade v1 for current and historical players
- **Availability risk** — historical games-played based availability risk prototype
- **Schedule/rest context** — 2026 team schedule layer with rest differential, short-rest games, preview market wins, and approximate travel load
- **2026 preview index** — additive search/profile layer for current rookies, depth-chart players, free agents, and UDFAs without mutating the trusted player index
- **2026 draft board** — prospect search/profile view for the candidate 2026 class, kept separate from 2025 rookies and NFL roster truth
- **Player intelligence reports** — single endpoint returns the best available local data for modeled and index-only players

## Stack

- **Data**: nflverse, Pro Football Focus, Next Gen Stats, Over the Cap, 538 ELO, college football APIs, Pro Football Reference
- **Pipeline**: Python (pandas, nfl-data-py), 16-step orchestrated ingestion → master dataset build → feature engineering → model training
- **Database**: DuckDB central query layer built from local CSV/Parquet files; output stored in `data/master/sports_analytics.duckdb`
- **Models**: XGBoost surplus models, rookie projection model, Rookie/Draft Model v1, internal grade v1, availability risk v0, team strength v0, Team Strength 2026 v1, Team Schedule Context 2026 v1
- **API**: FastAPI with local player index search and fuzzy fallback matching
- **Frontend**: React + Vite

## Data

Local data is not tracked in git. On the Mac Mini checked on 2026-05-23:

- Project total: ~27GB
- `data/`: ~27GB, 21,553 files
- `models/`: ~15MB, 38 files
- `data/master/sports_analytics.duckdb`: central DuckDB database file (~298MB)
- Player index: 15,101 players
- Player-season index: 60,856 rows
- Internal grade v1: 6,301 players
- Availability risk v0: 15,016 players
- 2026 preview player index: 15,843 rows, including 742 preview-only players
- Preview validation: 1,393 rows need validation, with 0 remaining team conflicts after source-priority cleanup and 8 explicit source-labeled team overrides
- Preview identity overrides: 38 source-labeled position/team/status fixes without editing `players_master.csv`
- Preview missing identity triage: 21 rows total, 21 missing team, 0 missing position, 0 missing both; 7 are labeled free-agent/no-team rows and 14 are rookie/no-team rows
- Team Schedule Context 2026 v1: 32 teams, 544 team-game rows

The older `~70GB` figure was stale/uncorroborated for this machine.

| Source | Coverage | Use |
|--------|----------|-----|
| nflverse play-by-play / derived EPA | 1999–2025 in local derived player-season index | EPA, participation, snap counts |
| PFF grades | 2012–2024 | Offense, defense, OL, passing, coverage, pass rush |
| PFF NCAA grades | 2010–2024 | Pre-draft college performance |
| Next Gen Stats | 2016–2024 | Separation, RYOE, CPAE |
| Over the Cap | 2012–2024 | Cap hits, guaranteed money, contract structure |
| College Football API | 2010–2024 | PPA, usage, recruiting ratings |
| 538 ELO | 2000–2024 | Opponent quality |

Known current gap: the local app is not fully 2026-season current yet. Public checks found 2026 schedule, draft picks, combine, and depth charts available, but public 2026 weekly rosters, injuries, snap counts, and seasonal stats were not ready from the checked nflverse paths.

## Models

**Model 1 (Offense)** — predicts market value for QB/WR/RB/TE from local performance, usage, age/experience, and contract-related features. The checked 2024 ranking output has 560 rows.

**Model 1b (Defense)** — same framework for DL/LB/DB with position-specific grade columns.

**Model 1c (OL)** — pass block / run block grades as primary signals.

**Model 4 (Rookie Projection)** — predicts years 1–3 average PFF grade from draft position, pre-draft PFF grade, recruiting stars, college PPA, combine measurables. Covers QB/WR/RB/TE.

**Internal Grade v1** — position-specific local scoring using available PFF grade, EPA percentile, and availability.

**Availability Risk v0** — games-history based availability prototype. This does not use private medical assumptions.

**Team Strength v0** — early team ranking from local internal player grades and availability. Does not yet include live 2026 rosters, injuries, or coaching changes.

**Team Strength 2026 v1** — preview-aware team strength from 2026 preview rosters/depth, internal player grades, availability, rookie priors, and validation penalties. Not a win-total or Super Bowl probability model yet.

**Team Schedule Context 2026 v1** — schedule/rest/travel context from local 2026 schedule rows. Includes market-win context where preview moneylines exist, rest differentials, short-rest games, neutral games, and approximate road travel. This is schedule context, not team quality by itself.

**2026 Preview Player Index** — separate current-context layer built from local preview outputs. It flags known rookies, 2026 depth-chart appearances, roster movement, preview-only players, confidence, roster-status context, and validation needs. It does not overwrite `players_master.csv`.

Explicit preview-team overrides live in `scripts/preview_2026_team_overrides.csv`. They are only used when newer/high-priority preview sources agree over older or conflicting local rows, and the builder records `team_override_applied_2026` plus the reason/source labels in the derived preview output.

Preview identity overrides live in `scripts/preview_2026_identity_overrides.csv`. They fill source-labeled position/team/status gaps in the additive preview layer only; they do not mutate the trusted local player index. Free-agent, unassigned-rookie, and retired-before-roster labels should be surfaced in search and team preview tables so unknown team context is visible instead of silently looking complete.

## API Endpoints

```
GET /player/{name}     Full player report — fuzzy name match, works with partial names
GET /players/search    Player autocomplete/search from local player index
GET /preview/players   2026 preview watchlist for validation/no-team/free-agent rows
GET /rookies           Draft/prospect board by year; 2026 prospects, 2025 current rookies, historical model
GET /internal-rankings Internal grade v1 rankings
GET /team-strength     Early team strength v0 rankings
GET /rankings          Surplus value rankings — filter by position, team, side, confidence
GET /team/{abbr}       Team roster audit vs championship template
GET /teams             All 32 teams ranked by roster gap score
GET /health            Data load status
```

Run locally:
```bash
pip install -r requirements.txt
python3 -m uvicorn api.main:app --reload       # API on :8000
cd frontend && npm install && npm run dev   # Frontend on :5173
```

## Project Structure

```
scripts/
  pipeline.py              Orchestrates all 16 pipeline steps
  pull_*.py                Data ingestion (nflverse, PFF, college, contracts, external)
  build_*.py               Master dataset construction (v3 → v4 → v5)
  build_2026_preview_index.py  Additive 2026 preview search/profile index
  audit_2026_preview_index.py  Preview validation report and samples
  build_team_schedule_context_2026_v1.py  Additive 2026 schedule/rest/travel context
  audit_player_identity.py     Stable player-key / duplicate-name routing audit
  triage_2026_preview_validation.py  Report-only triage for preview conflicts and missing identity rows
  smoke_preview_api.py     Fast API/search smoke checks
  smoke_ui_contract.py     Guardrails for visible UI/API route regressions
  quality_gate.sh          One-command backend/frontend regression check
  train_model*.py          Model training
  player_report.py         Player intelligence report generator
  team_audit.py            Team roster gap analysis
api/
  main.py                  FastAPI app — all endpoints
frontend/
  src/                     React components, pages, API client
notebooks/
  model1_contract_surplus.ipynb
  model1b_defense_surplus.ipynb
  model2_team_win_model.ipynb
  model3_aging_curves.ipynb
  model4_rookie_projection.ipynb
  model5_scheme_fit.ipynb
  roster_optimizer.ipynb
models/                    Model outputs and feature matrices (generated, not tracked)
data/                      Raw and processed data (not tracked)
data_sources.yaml          Registry of all sources, join keys, refresh cadence
```

The folders above exist on this Mac Mini. Some older training/pipeline claims may still describe the original project intent rather than a freshly re-run pipeline; see `data/reports/session_handoff_2026-05-23.md` and `data/reports/model_suite_v1.md` for current verified outputs.

## Generated Reports

Useful local reports live under `data/reports/`:

- `data_audit.md`
- `internal_model_viability.md`
- `model_suite_v1.md`
- `external_data_probe_2026.md`
- `players_preview_2026_report.md`
- `players_preview_2026_validation.md`
- `rookie_model_v1.md`
- `team_schedule_context_2026_v1.md`
- `player_identity_collision_audit.md`
- `preview_2026_validation_triage.md`
- `session_handoff_2026-05-23.md`
