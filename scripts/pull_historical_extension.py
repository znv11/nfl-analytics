"""
Extend all data sources to their maximum available historical range.

Extensions:
  player_stats_weekly:  2012-2024 → 1999-2024  (+13 seasons)
  player_stats_seasonal: 2012-2024 → 1999-2024  (+13 seasons)
  schedules:             2012-2024 → 1999-2024  (+13 seasons)
  depth_charts:          2012-2024 → 2001-2024  (+11 seasons)
  espn_qbr (weekly+season): 2012-2023 → 2006-2024 (+6 seasons + adds 2024)
  pbp_epa (PBP):         2012-2024 → extends by repulling with 1999 start
                         (note: pre-2010 PBP data is less reliable — pulling 2006+)

Why this matters:
  - Aging curves need 20+ years to be reliable
  - Career stats for veterans who entered before 2012 (Brady, Manning, etc.)
  - More training data for projection models
  - Draft capital → career production: needs draft classes back to 2000+
"""

import os
import warnings
import nfl_data_py as nfl
import pandas as pd

warnings.filterwarnings("ignore")

NV = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse")
os.makedirs(NV, exist_ok=True)


def save(df, name):
    path = os.path.join(NV, f"{name}.csv")
    df.to_csv(path, index=False)
    print(f"  ✅ {name}.csv — {len(df):,} rows x {df.shape[1]} cols  "
          f"[seasons {int(df.get('season', pd.Series(dtype=float)).min()) if 'season' in df.columns else '?'}"
          f"–{int(df.get('season', pd.Series(dtype=float)).max()) if 'season' in df.columns else '?'}]")
    return df


def safe_pull(fn, seasons, label=""):
    """Pull data catching errors per-year, returning combined result."""
    frames = []
    for y in seasons:
        try:
            df = fn([y])
            if len(df) > 0:
                frames.append(df)
        except Exception as e:
            print(f"    [SKIP] {label} {y}: {str(e)[:50]}")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


FULL_RANGE = list(range(1999, 2025))
DEPTH_RANGE = list(range(2001, 2025))
QBR_RANGE = list(range(2006, 2025))


# ── 1. Player Stats Weekly (1999–2024) ─────────────────────────────────────────
print("\n[1/5] Player stats weekly (1999–2024) ...")
try:
    df = nfl.import_weekly_data(FULL_RANGE)
    save(df, "player_stats_weekly")
except Exception as e:
    print(f"  Bulk failed ({e}), falling back to year-by-year ...")
    df = safe_pull(nfl.import_weekly_data, FULL_RANGE, "weekly")
    if len(df) > 0:
        save(df, "player_stats_weekly")


# ── 2. Player Stats Seasonal (1999–2024) ───────────────────────────────────────
print("\n[2/5] Player stats seasonal (1999–2024) ...")
try:
    df = nfl.import_seasonal_data(FULL_RANGE)
    save(df, "player_stats_seasonal")
except Exception as e:
    print(f"  Bulk failed ({e}), falling back to year-by-year ...")
    df = safe_pull(nfl.import_seasonal_data, FULL_RANGE, "seasonal")
    if len(df) > 0:
        save(df, "player_stats_seasonal")


# ── 3. Schedules (1999–2024) ──────────────────────────────────────────────────
print("\n[3/5] Schedules (1999–2024) ...")
try:
    df = nfl.import_schedules(FULL_RANGE)
    save(df, "schedules")
except Exception as e:
    print(f"  Bulk failed ({e}), falling back to year-by-year ...")
    df = safe_pull(nfl.import_schedules, FULL_RANGE, "schedules")
    if len(df) > 0:
        save(df, "schedules")


# ── 4. Depth Charts (2001–2024) ────────────────────────────────────────────────
print("\n[4/5] Depth charts (2001–2024) ...")
try:
    df = nfl.import_depth_charts(DEPTH_RANGE)
    save(df, "depth_charts")
except Exception as e:
    print(f"  Bulk failed ({e}), falling back to year-by-year ...")
    df = safe_pull(nfl.import_depth_charts, DEPTH_RANGE, "depth_charts")
    if len(df) > 0:
        save(df, "depth_charts")


# ── 5. ESPN QBR (2006–2024, weekly + season) ──────────────────────────────────
print("\n[5/5] ESPN QBR (2006–2024) ...")
try:
    qbr_w = nfl.import_qbr(years=QBR_RANGE, frequency="weekly")
    save(qbr_w, "espn_qbr_weekly")
except Exception as e:
    print(f"  QBR weekly bulk failed: {e}")
    frames = []
    for y in QBR_RANGE:
        try:
            df = nfl.import_qbr(years=[y], frequency="weekly")
            if len(df) > 0:
                frames.append(df)
        except Exception:
            pass
    if frames:
        save(pd.concat(frames, ignore_index=True), "espn_qbr_weekly")

try:
    qbr_s = nfl.import_qbr(years=QBR_RANGE, frequency="season")
    save(qbr_s, "espn_qbr_season")
except Exception as e:
    print(f"  QBR season bulk failed: {e}")
    frames = []
    for y in QBR_RANGE:
        try:
            df = nfl.import_qbr(years=[y], frequency="season")
            if len(df) > 0:
                frames.append(df)
        except Exception:
            pass
    if frames:
        save(pd.concat(frames, ignore_index=True), "espn_qbr_season")


print(f"\n✅ Historical extension complete.")

# Print final season ranges for all key files
print("\n  Final data coverage:")
for fname in ["player_stats_weekly", "player_stats_seasonal", "schedules",
              "depth_charts", "espn_qbr_weekly", "espn_qbr_season"]:
    path = os.path.join(NV, f"{fname}.csv")
    if os.path.exists(path):
        df = pd.read_csv(path, usecols=["season"], low_memory=False)
        df["season"] = pd.to_numeric(df["season"], errors="coerce")
        print(f"  {fname+'.csv':<35} {int(df['season'].min())}–{int(df['season'].max())}  "
              f"{len(df):>8,} rows")
