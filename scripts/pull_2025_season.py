"""
Pull 2025 NFL season data (2025-26 season, Super Bowl Feb 2026).
Extends all datasets to include the most recent completed season.

Note: import_weekly_data/seasonal_data return 404 for 2025 via nfl_data_py,
      so player stats are derived from play-by-play aggregation instead.
"""

import os
import warnings
import pandas as pd
import nfl_data_py as nfl

warnings.filterwarnings("ignore")

NV = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse")
PBP_DIR = os.path.join(NV, "pbp_raw")
os.makedirs(NV, exist_ok=True)
os.makedirs(PBP_DIR, exist_ok=True)

SEASON = 2025


def append_or_replace(df_new, name, key_cols=None):
    """Append new season rows to existing CSV, replacing any prior rows for SEASON."""
    path = os.path.join(NV, f"{name}.csv")
    if os.path.exists(path):
        existing = pd.read_csv(path, low_memory=False)
        if "season" in existing.columns:
            existing["season"] = pd.to_numeric(existing["season"], errors="coerce")
            existing = existing[
                existing["season"] != SEASON
            ]
        combined = pd.concat([existing, df_new], ignore_index=True)
    else:
        combined = df_new
    combined.to_csv(path, index=False)
    print(f"  {name}.csv updated -- {len(combined):,} rows total")
    return combined


# -- 1. Schedules --------------------------------------------------------------
print("\n[1/7] Schedules 2025 ...")
try:
    sched = nfl.import_schedules([SEASON])
    types = sched["game_type"].value_counts().to_dict()
    print(f"  Games: {len(sched)} -- types: {types}")
    append_or_replace(sched, "schedules", ["game_id"])
except Exception as e:
    print(f"  [ERROR] {e}")

# -- 2. Rosters ----------------------------------------------------------------
print("\n[2/7] Rosters 2025 ...")
try:
    rosters = nfl.import_weekly_rosters([SEASON])
    print(f"  Roster rows: {len(rosters):,}")
    append_or_replace(rosters, "rosters", ["player_id", "season", "week"])
except Exception as e:
    print(f"  [ERROR] {e}")

# -- 3. Injuries ---------------------------------------------------------------
print("\n[3/7] Injuries 2025 ...")
try:
    injuries = nfl.import_injuries([SEASON])
    print(f"  Injury rows: {len(injuries):,}")
    append_or_replace(injuries, "injuries", ["game_id", "gsis_id"])
except Exception as e:
    print(f"  [ERROR] {e}")

# -- 4. Snap Counts ------------------------------------------------------------
print("\n[4/7] Snap counts 2025 ...")
try:
    snaps = nfl.import_snap_counts([SEASON])
    print(f"  Snap rows: {len(snaps):,}")
    append_or_replace(snaps, "snap_counts", ["pfr_player_id", "season", "week"])
except Exception as e:
    print(f"  [ERROR] {e}")

# -- 5. PFR Advanced Stats 2025 ------------------------------------------------
print("\n[5/7] PFR Advanced Stats 2025 ...")
for stype in ["pass", "rush", "rec", "def"]:
    for fn, prefix in [
        (nfl.import_seasonal_pfr, "seasonal"),
        (nfl.import_weekly_pfr, "weekly"),
    ]:
        try:
            df = fn(stype, years=[SEASON])
            if len(df) > 0:
                append_or_replace(df, f"pfr_{prefix}_{stype}")
                print(f"  pfr_{prefix}_{stype}: {len(df)} rows")
        except Exception as e:
            print(f"  [SKIP] pfr_{prefix}_{stype}: {str(e)[:50]}")

# -- 6. PBP EPA Aggregation for 2025 ------------------------------------------
print("\n[6/7] PBP EPA aggregation 2025 ...")

PBP_COLS = [
    "play_id", "game_id", "season", "week", "season_type",
    "posteam", "defteam",
    "play_type", "pass_attempt", "rush_attempt", "special_teams_play",
    "passer_player_id", "passer_player_name",
    "rusher_player_id", "rusher_player_name",
    "receiver_player_id", "receiver_player_name",
    "epa", "wpa", "success",
    "complete_pass", "air_epa", "yac_epa", "cpoe", "yards_gained",
    "air_yards", "yards_after_catch", "rushing_yards",
    "sack_player_id", "sack_player_name",
    "interception_player_id", "interception_player_name",
    "down", "ydstogo", "yardline_100", "score_differential",
    "qb_scramble", "shotgun",
]

cache_path = os.path.join(PBP_DIR, f"pbp_{SEASON}.parquet")
if os.path.exists(cache_path):
    print("  Loading cached 2025 PBP...")
    pbp = pd.read_parquet(cache_path)
else:
    print("  Pulling 2025 PBP...")
    try:
        available_cols = [c for c in PBP_COLS if c in nfl.see_pbp_cols()]
        pbp = nfl.import_pbp_data(
            [SEASON],
            columns=available_cols,
            include_participation=False,
            downcast=True,
        )
        pbp.to_parquet(cache_path, index=False)
        print(f"  Cached: {len(pbp):,} plays")
    except Exception as e:
        print(f"  [ERROR] PBP pull: {e}")
        pbp = pd.DataFrame()

if len(pbp) > 0:
    reg = pbp[pbp["season_type"] == "REG"].copy()
    print(f"  REG plays: {len(reg):,}")

    # QB EPA
    pass_plays = reg[reg["pass_attempt"] == 1].copy()
    qb_agg = pass_plays.groupby(
        ["season", "passer_player_id", "passer_player_name", "posteam"]
    ).agg(
        qb_dropbacks=("play_id", "count"),
        qb_epa_total=("epa", "sum"),
        qb_epa_per_play=("epa", "mean"),
        qb_wpa_total=("wpa", "sum"),
        qb_success_rate=("success", "mean"),
        qb_cpoe_mean=("cpoe", "mean"),
    ).reset_index().rename(columns={
        "passer_player_id": "player_id",
        "passer_player_name": "player_name",
        "posteam": "team",
    })
    qb_agg["position_group"] = "QB"
    append_or_replace(qb_agg, "pbp_epa_qb", ["player_id", "season"])

    # Rusher EPA (exclude QB scrambles)
    no_scramble = (
        reg["qb_scramble"] == 0 if "qb_scramble" in reg.columns else True
    )
    rush_plays = reg[(reg["rush_attempt"] == 1) & no_scramble].copy()
    rb_agg = rush_plays.groupby(
        ["season", "rusher_player_id", "rusher_player_name", "posteam"]
    ).agg(
        rush_attempts=("play_id", "count"),
        rush_epa_total=("epa", "sum"),
        rush_epa_per_play=("epa", "mean"),
        rush_wpa_total=("wpa", "sum"),
        rush_success_rate=("success", "mean"),
    ).reset_index().rename(columns={
        "rusher_player_id": "player_id",
        "rusher_player_name": "player_name",
        "posteam": "team",
    })
    rb_agg["position_group"] = "RB"
    append_or_replace(rb_agg, "pbp_epa_rusher", ["player_id", "season"])

    # Receiver EPA
    recv_plays = reg[reg["receiver_player_id"].notna()].copy()
    wr_agg = recv_plays.groupby(
        ["season", "receiver_player_id", "receiver_player_name", "posteam"]
    ).agg(
        targets=("play_id", "count"),
        receptions=("complete_pass", "sum"),
        recv_epa_total=("epa", "sum"),
        recv_epa_per_play=("epa", "mean"),
        recv_wpa_total=("wpa", "sum"),
        recv_success_rate=("success", "mean"),
    ).reset_index().rename(columns={
        "receiver_player_id": "player_id",
        "receiver_player_name": "player_name",
        "posteam": "team",
    })
    wr_agg["position_group"] = "RECV"
    append_or_replace(wr_agg, "pbp_epa_receiver", ["player_id", "season"])

    # Team EPA
    team_off = reg[reg["play_type"].isin(["pass", "run"])].groupby(
        ["season", "posteam"]
    ).agg(
        off_plays=("play_id", "count"),
        off_epa_total=("epa", "sum"),
        off_epa_per_play=("epa", "mean"),
        off_success_rate=("success", "mean"),
        off_wpa_total=("wpa", "sum"),
    ).reset_index().rename(columns={"posteam": "team"})
    append_or_replace(team_off, "pbp_epa_team", ["team", "season"])

    print("  EPA files updated for 2025")

# -- 7. Depth Charts -----------------------------------------------------------
# import_depth_charts(2025) returns a different schema (no season/week cols).
# Save separately to avoid corrupting the 2001-2024 historical file.
print("\n[7/7] Depth Charts 2025 ...")
try:
    depth = nfl.import_depth_charts([SEASON])
    print(f"  Depth chart rows: {len(depth):,}")
    if "season" not in depth.columns or depth["season"].isna().all():
        depth["season"] = SEASON
        out = os.path.join(NV, f"depth_charts_{SEASON}.csv")
        depth.to_csv(out, index=False)
        print(f"  Schema mismatch -- saved as depth_charts_{SEASON}.csv")
    else:
        append_or_replace(depth, "depth_charts", ["gsis_id", "season", "week"])
except Exception as e:
    print(f"  [ERROR] {e}")

print("\n2025 season data integrated.")

# Final summary
print("\n  Updated file ranges:")
for fname in ["schedules", "rosters", "injuries", "player_stats_weekly",
              "pbp_epa_qb", "depth_charts"]:
    path = os.path.join(NV, f"{fname}.csv")
    if os.path.exists(path):
        try:
            df = pd.read_csv(path, usecols=["season"], low_memory=False)
            df["season"] = pd.to_numeric(df["season"], errors="coerce")
            mn, mx = int(df["season"].min()), int(df["season"].max())
            print(f"  {fname + '.csv':<35} {mn}-{mx}  {len(df):>9,} rows")
        except Exception:
            pass
