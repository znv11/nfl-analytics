# NFL Player Analytics Platform

A personal project for exploring NFL players, contracts and draft prospects: a Python data pipeline, a DuckDB database, XGBoost models, a FastAPI backend and a React frontend.

> **Status (December 2026): paused.** The original models used licensed player grades that I no longer have access to. That data, and every model and ranking built from it, has been removed. The code is here to show how the system works. **No data is included in this repo.**

## What works today

With the non-licensed data files built locally:

- Player search with fuzzy name matching, and player reports covering contract, tracking stats, college and injury history
- A 2026 draft class board
- Team pages with roster and schedule context
- A DuckDB database of 31 tables, built from CSV and Parquet files

## What needs rebuilding

These pages load but are empty until the models are rebuilt on open data:

- Surplus value rankings (predicted market value compared with actual cap hit)
- Player grades and team strength
- Rookie projections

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
scripts/      Data pulls, dataset builds, model training, checks
api/          FastAPI app
frontend/     React + Vite app
notebooks/    Model development (saved results removed)
research/     Rookie backtest and my senior thesis on NFL salary cap spending
```

`scripts/pipeline.py` describes the original full pipeline. Some of its steps depended on the removed data or on scripts not included here, so it won't run from start to finish.

## Run it

```bash
pip install -r requirements.txt
python3 scripts/build_duckdb.py             # builds the database from local data files
python3 -m uvicorn api.main:app --reload    # API on :8000
cd frontend && npm install && npm run dev   # app on :5173
```

Without the data files, the app starts but has little to show.

## Data sources

The working parts use [nflverse](https://github.com/nflverse), [CollegeFootballData.com](https://collegefootballdata.com), Next Gen Stats and contract data from Over the Cap. Each source has its own terms, so check them before reusing any data.

This project isn't affiliated with the NFL or any data provider.
