"""
Step 14: build_participation_aggregated.py
==========================================
Aggregate play-level PBP participation data to player-season level.
Save to data/nflverse/participation_season.csv.

Schema of pbp_participation.csv (play-level):
  nflverse_game_id, old_game_id, play_id, possession_team,
  offense_formation, offense_personnel, defenders_in_box,
  defense_personnel, number_of_pass_rushers,
  players_on_play,        <- all player IDs (semicolon-delimited)
  offense_players,        <- offense GSIS IDs (semicolon-delimited)
  defense_players,        <- defense GSIS IDs (semicolon-delimited)
  n_offense, n_defense,
  ngs_air_yards, time_to_throw, was_pressure,
  route, defense_man_zone_type, defense_coverage_type,
  season,
  offense_names, defense_names, offense_positions, defense_positions,
  offense_numbers, defense_numbers

Because players_on_play / offense_players / defense_players are
semicolon-delimited lists of GSIS IDs, this script:
  1. Explodes offense_players to get one row per (game, play, player).
  2. Extracts season from the nflverse_game_id or uses the 'season' column.
  3. Aggregates per player per season.

Output columns are prefixed with 'part_'.

NOTE: If the data is already play-level without per-player breakout
(i.e. offense_players is NaN everywhere), the script falls back to a
game-level aggregation keyed on (game_id, season) and notes this clearly.
"""

import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NFLVERSE_DIR = os.path.join(PROJECT_ROOT, "data", "nflverse")
IN_PATH = os.path.join(NFLVERSE_DIR, "pbp_participation.csv")
OUT_PATH = os.path.join(NFLVERSE_DIR, "participation_season.csv")

PLAYER_ID_COL = "player_gsis_id"  # output column name for the exploded player ID


def mode_or_nan(series):
    """Return mode (most common value) or NaN if empty."""
    s = series.dropna()
    if len(s) == 0:
        return np.nan
    return s.mode().iloc[0]


def main():
    print("\n=== Step 14: Build Participation Aggregated ===\n")

    if not os.path.exists(IN_PATH):
        print(f"ERROR: {IN_PATH} not found.")
        return

    # Load in chunks if file is large; participation files can be multi-GB
    print(f"Loading {IN_PATH} ...")
    try:
        df = pd.read_csv(IN_PATH, low_memory=False)
    except MemoryError:
        print("  File too large for full load; loading with chunksize=200000")
        chunks = []
        for chunk in pd.read_csv(IN_PATH, low_memory=False, chunksize=200_000):
            chunks.append(chunk)
        df = pd.concat(chunks, ignore_index=True)

    print(f"  Loaded: {len(df):,} rows, {len(df.columns)} cols")
    print(f"  Columns: {list(df.columns)}")

    # ------------------------------------------------------------------ #
    # Extract season
    # ------------------------------------------------------------------ #
    if "season" in df.columns:
        df["season"] = pd.to_numeric(df["season"], errors="coerce")
    elif "nflverse_game_id" in df.columns:
        # nflverse_game_id format: 2016_01_CAR_DEN  -> first 4 chars = season
        df["season"] = df["nflverse_game_id"].str[:4].astype(float)
    else:
        print("  [WARN] Cannot determine season — no 'season' or 'nflverse_game_id' column")
        df["season"] = np.nan

    # ------------------------------------------------------------------ #
    # Determine if player-level breakout is possible
    # ------------------------------------------------------------------ #
    has_offense_players = (
        "offense_players" in df.columns
        and df["offense_players"].notna().any()
    )

    if has_offense_players:
        print("  Exploding offense_players column to per-player rows ...")

        # offense_players is a semicolon-delimited list of GSIS IDs
        # e.g. "00-0029731;00-0032891;00-0031596;..."
        df_off = df[df["offense_players"].notna()].copy()

        # Explode: split on semicolons then explode
        df_off[PLAYER_ID_COL] = df_off["offense_players"].str.split(";")
        df_off = df_off.explode(PLAYER_ID_COL)
        df_off[PLAYER_ID_COL] = df_off[PLAYER_ID_COL].str.strip()
        df_off = df_off[df_off[PLAYER_ID_COL].notna() & (df_off[PLAYER_ID_COL] != "")]

        print(f"  Exploded to {len(df_off):,} player-play rows")

        # Numeric columns to aggregate
        numeric_cols = {
            "ngs_air_yards":       "mean",
            "time_to_throw":       "mean",
            "was_pressure":        "mean",
            "n_offense":           "mean",
            "n_defense":           "mean",
            "defenders_in_box":    "mean",
            "number_of_pass_rushers": "mean",
        }

        # Categorical columns to aggregate (mode)
        mode_cols = [
            "route",
            "defense_coverage_type",
            "defense_man_zone_type",
            "offense_formation",
            "offense_personnel",
            "defense_personnel",
        ]

        # Count plays
        df_off["_play_count"] = 1

        agg_dict = {"_play_count": "sum"}
        for col, func in numeric_cols.items():
            if col in df_off.columns:
                agg_dict[col] = func

        # Build groupby result
        group_keys = [PLAYER_ID_COL, "season"]
        grouped_numeric = (
            df_off.groupby(group_keys)
            .agg({k: v for k, v in agg_dict.items() if k in df_off.columns})
            .reset_index()
        )

        # Mode columns — compute separately
        mode_results = {}
        for col in mode_cols:
            if col in df_off.columns:
                mode_series = (
                    df_off.groupby(group_keys)[col]
                    .agg(mode_or_nan)
                    .reset_index()
                    .rename(columns={col: f"mode_{col}"})
                )
                mode_results[col] = mode_series

        result = grouped_numeric
        for col, mode_df in mode_results.items():
            result = pd.merge(result, mode_df, on=group_keys, how="left")

        # Rename columns with part_ prefix
        rename_map = {}
        for col in result.columns:
            if col not in {PLAYER_ID_COL, "season"}:
                new_name = col.replace("mode_", "")
                rename_map[col] = f"part_{new_name}"
        result = result.rename(columns=rename_map)

        print(f"  Aggregated to {len(result):,} player-season rows")

    else:
        # Fallback: no per-player breakout — aggregate at game level
        print("  [INFO] offense_players column absent or empty — falling back to game-level aggregation")
        print("  [NOTE] Output will be keyed on (nflverse_game_id, season), NOT per player")

        game_id_col = "nflverse_game_id" if "nflverse_game_id" in df.columns else "old_game_id"

        numeric_cols = {
            "ngs_air_yards":          "mean",
            "time_to_throw":          "mean",
            "was_pressure":           "mean",
            "n_offense":              "mean",
            "n_defense":              "mean",
            "defenders_in_box":       "mean",
            "number_of_pass_rushers": "mean",
        }

        mode_cols = [
            "route",
            "defense_coverage_type",
            "defense_man_zone_type",
            "offense_formation",
            "offense_personnel",
            "defense_personnel",
        ]

        df["_play_count"] = 1
        agg_dict = {"_play_count": "sum"}
        for col, func in numeric_cols.items():
            if col in df.columns:
                agg_dict[col] = func

        group_keys = [game_id_col, "season"]
        grouped = df.groupby(group_keys).agg(agg_dict).reset_index()

        for col in mode_cols:
            if col in df.columns:
                mode_series = (
                    df.groupby(group_keys)[col]
                    .agg(mode_or_nan)
                    .reset_index()
                    .rename(columns={col: col})
                )
                grouped = pd.merge(grouped, mode_series, on=group_keys, how="left")

        rename_map = {
            col: f"part_{col}"
            for col in grouped.columns
            if col not in {game_id_col, "season"}
        }
        result = grouped.rename(columns=rename_map)

        print(f"  Game-level aggregation: {len(result):,} rows")

    result["season"] = pd.to_numeric(result["season"], errors="coerce")
    result = result.sort_values(list(result.columns[:2])).reset_index(drop=True)

    result.to_csv(OUT_PATH, index=False)
    print(f"\nSaved: {OUT_PATH}")
    print(f"Shape: {result.shape[0]:,} rows x {result.shape[1]} cols")
    print(f"Columns: {list(result.columns)}")


if __name__ == "__main__":
    main()
