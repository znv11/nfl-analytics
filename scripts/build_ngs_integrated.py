"""
Step 13: build_ngs_integrated.py
=================================
Combine ngs_passing, ngs_rushing, and ngs_receiving into one player-season
NGS table and save to data/nflverse/ngs_integrated.csv.

NGS files contain weekly rows (week > 0) and season-total rows (week == 0).
We keep only season totals (week == 0) so we get one row per player per season.

The player ID in NGS files is `player_gsis_id` (GSIS format: 00-XXXXXXX).
Columns are prefixed ngs_pass_*, ngs_rush_*, ngs_recv_* respectively.
"""

import os
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NFLVERSE_DIR = os.path.join(PROJECT_ROOT, "data", "nflverse")
OUT_PATH = os.path.join(NFLVERSE_DIR, "ngs_integrated.csv")

# NGS player ID column (consistent across all three files)
PLAYER_ID_COL = "player_gsis_id"
MERGE_KEYS = [PLAYER_ID_COL, "season"]

# Columns that are metadata / identity — do not prefix these
IDENTITY_COLS = {
    PLAYER_ID_COL,
    "season",
    "season_type",
    "week",
    "player_display_name",
    "player_position",
    "team_abbr",
    "player_first_name",
    "player_last_name",
    "player_jersey_number",
    "player_short_name",
}

FILE_CONFIG = [
    ("ngs_passing.csv",   "ngs_pass"),
    ("ngs_rushing.csv",   "ngs_rush"),
    ("ngs_receiving.csv", "ngs_recv"),
]


def load_ngs_file(filename, prefix):
    """
    Load an NGS CSV, filter to season totals (week == 0, season_type == REG),
    prefix non-key columns, and return one row per player per season.
    """
    path = os.path.join(NFLVERSE_DIR, filename)
    if not os.path.exists(path):
        print(f"  [SKIP] {filename} not found")
        return None

    df = pd.read_csv(path, low_memory=False)
    print(f"  Loaded {filename} — {len(df):,} rows total, cols: {list(df.columns)}")

    if PLAYER_ID_COL not in df.columns:
        print(f"  [ERROR] {filename} missing column '{PLAYER_ID_COL}' — skipping")
        return None

    # Filter to season-level aggregates: week == 0 means full-season row
    if "week" in df.columns:
        season_df = df[df["week"] == 0].copy()
        if len(season_df) == 0:
            # Some versions may not have a week-0 aggregate; fall back to aggregating
            print(f"  [INFO] {filename}: no week==0 rows; aggregating from weekly data")
            num_cols = df.select_dtypes(include="number").columns.tolist()
            num_cols = [c for c in num_cols if c not in {"week", "season", "player_jersey_number"}]
            agg_dict = {c: "mean" for c in num_cols}
            # For identity strings, take first
            str_cols = [c for c in df.columns
                        if c not in {PLAYER_ID_COL, "season"} and c not in num_cols and "week" not in c]
            for c in str_cols:
                agg_dict[c] = "first"
            season_df = (
                df.groupby([PLAYER_ID_COL, "season"])
                  .agg(agg_dict)
                  .reset_index()
            )
        else:
            # Filter to regular season only if season_type column exists
            if "season_type" in season_df.columns:
                reg = season_df[season_df["season_type"] == "REG"]
                if len(reg) > 0:
                    season_df = reg
    else:
        season_df = df.copy()

    # Deduplicate
    before = len(season_df)
    season_df = season_df.drop_duplicates(subset=MERGE_KEYS, keep="last")
    after = len(season_df)
    if before != after:
        print(f"  [INFO] {filename} deduplicated {before} -> {after} rows")

    # Rename non-identity columns with prefix
    rename_map = {}
    for col in season_df.columns:
        if col not in IDENTITY_COLS:
            rename_map[col] = f"{prefix}_{col}"
    season_df = season_df.rename(columns=rename_map)

    # Drop week/season_type after filtering (they are redundant at this point)
    for drop_col in ["week", "season_type"]:
        if drop_col in season_df.columns:
            season_df = season_df.drop(columns=[drop_col])
        prefixed = f"{prefix}_{drop_col}"
        if prefixed in season_df.columns:
            season_df = season_df.drop(columns=[prefixed])

    print(f"  -> {filename}: {len(season_df):,} season rows, {len(season_df.columns)} cols after prefix")
    return season_df


def main():
    print("\n=== Step 13: Build NGS Integrated ===\n")

    merged = None

    for filename, prefix in FILE_CONFIG:
        df = load_ngs_file(filename, prefix)
        if df is None:
            continue

        if merged is None:
            merged = df
        else:
            # Merge on player_gsis_id + season; avoid duplicating identity columns
            shared_identity = [c for c in IDENTITY_COLS if c in merged.columns and c in df.columns
                               and c not in MERGE_KEYS]
            # Drop shared identity cols from right df to avoid _x/_y suffixes
            df_to_merge = df.drop(columns=shared_identity, errors="ignore")
            merged = pd.merge(merged, df_to_merge, on=MERGE_KEYS, how="outer")
            print(f"  -> After merge: {len(merged):,} rows, {len(merged.columns)} cols")

    if merged is None:
        print("ERROR: No NGS files loaded. Check data/nflverse/ directory.")
        return

    merged["season"] = pd.to_numeric(merged["season"], errors="coerce")
    merged = merged.sort_values([PLAYER_ID_COL, "season"], na_position="last").reset_index(drop=True)

    merged.to_csv(OUT_PATH, index=False)
    print(f"\nSaved: {OUT_PATH}")
    print(f"Shape: {merged.shape[0]:,} rows x {merged.shape[1]} cols")


if __name__ == "__main__":
    main()
