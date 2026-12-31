# NFL Player Analytics Platform

A personal project for exploring NFL players, contracts and draft classes: a Python data pipeline, a DuckDB database, a FastAPI backend and a React frontend.

> **Status (December 2026): paused.** The original models used licensed player grades that I no longer have access to. That data, and every model and ranking built from it, has been removed. The app now runs only on data that doesn't need that licence. **No data is included in this repo.**

## What works

With the data files built locally:

- Player search with fuzzy name matching
- Player reports: career stats, current contract, Next Gen Stats, college stats, recruiting and an availability score
- The 2026 draft class and the 2025 rookies
- 2026 team pages with roster preview and schedule context
- A DuckDB database of 32 tables, built from CSV and Parquet files

NFL and college stats run through the 2025 season. The 2026 pages are a snapshot from May 2026.

## What was removed

Contract value rankings, player grades, team strength and rookie projections all depended on the licensed grades. The code is in `archive/` for reference and doesn't run.

## Rookie projection test

Before rebuilding the rookie model, I tested whether college stats predict a player's first three NFL seasons better than draft position does. The test covers 744 drafted QBs, RBs, WRs and TEs from the 2013-2022 classes. Each class was predicted using only earlier classes.

| Method | Rank correlation with actual fantasy points |
|---|---|
| Draft position alone | 0.64 |
| College stats alone | 0.32 |
| Both together | 0.52 to 0.56 |
| Draft position, adjusted by college stats | 0.63 |

**College stats did not beat draft position.** Limits: college stats were missing for the 2006-2009 classes and some later players, and player age wasn't tested. The code is in `research/draft_backtest/`.

## How it's built

```
scripts/      Data downloads, dataset builds and checks
api/          FastAPI app
frontend/     React + Vite app
research/     Rookie backtest and my senior thesis on NFL salary cap spending
archive/      Older model code and notebooks (does not run)
```

`python3 scripts/pipeline.py --list` shows every step in order. All steps were run and checked in December 2026. If a download fails, the script keeps the old file and stops with an error. If one season comes back too short, it keeps the old rows for that season and prints a note.

## Run it

```bash
pip install -r requirements.txt
python3 scripts/pipeline.py                 # downloads data and builds the local files
python3 -m uvicorn api.main:app --reload    # API on :8000
cd frontend && npm install && npm run dev   # app on :5173
```

College data needs a free key from CollegeFootballData.com, saved as `CFB_API_KEY` in a `.env` file. The 2026 preview needs two more downloads first: `pull_2026_preview.py` and `pull_2026_web_preview.py`. Without the data files, the app starts but has nothing to show.

`bash scripts/quality_gate.sh` runs the checks.

## Data sources

The working parts use [nflverse](https://github.com/nflverse), [CollegeFootballData.com](https://collegefootballdata.com), Next Gen Stats and contract data from Over the Cap. Each source has its own terms, so check them before reusing any data.

This project isn't affiliated with the NFL or any data provider.
