"""
Step 12: build_pff_integrated.py
================================
Read all NFL PFF CSV files from data/pff/ (excluding ncaa_* files and
games_by_week and team_overview), wide-join them into one row per player
per season, and save to data/pff/pff_nfl_integrated.csv.

Each file's non-key columns are prefixed with a short label so columns
from different files do not collide.
"""

import os
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PFF_DIR = os.path.join(PROJECT_ROOT, "data", "pff")
OUT_PATH = os.path.join(PFF_DIR, "pff_nfl_integrated.csv")

# Map filename stem -> column prefix (excludes games_by_week, team_overview, and all ncaa_*)
FILE_PREFIX_MAP = {
    "offense_summary":    "pff_off",
    "defense_summary":    "pff_def",
    "passing_summary":    "pff_pass",
    "passing_pressure":   "pff_press",
    "passing_concept":    "pff_pconcept",
    "passing_depth":      "pff_pdepth",
    "rushing_summary":    "pff_rush",
    "receiving_summary":  "pff_recv",
    "defense_pass_rush":  "pff_dpr",
    "defense_coverage":   "pff_dcov",
    "offense_blocking":   "pff_oblk",
    "offense_pass_blocking": "pff_opblk",
    "punting_summary":    "pff_punt",
}

MERGE_KEYS = ["player_id", "season"]


def load_pff_file(stem, prefix):
    """Load a PFF CSV, rename non-key columns with prefix, return DataFrame."""
    path = os.path.join(PFF_DIR, f"{stem}.csv")
    if not os.path.exists(path):
        print(f"  [SKIP] {stem}.csv not found")
        return None

    df = pd.read_csv(path, low_memory=False)

    # Verify required merge keys exist
    missing_keys = [k for k in MERGE_KEYS if k not in df.columns]
    if missing_keys:
        print(f"  [SKIP] {stem}.csv missing key columns: {missing_keys} — found: {list(df.columns)}")
        return None

    # Deduplicate: keep one row per player_id + season (last occurrence)
    before = len(df)
    df = df.drop_duplicates(subset=MERGE_KEYS, keep="last")
    after = len(df)
    if before != after:
        print(f"  [INFO] {stem}.csv deduplicated {before} -> {after} rows")

    # Rename non-key columns
    rename_map = {
        col: f"{prefix}_{col}"
        for col in df.columns
        if col not in MERGE_KEYS
    }
    df = df.rename(columns=rename_map)

    print(f"  Loaded {stem}.csv — {len(df):,} rows, {len(df.columns)} cols after prefix")
    return df


def main():
    print("\n=== Step 12: Build PFF NFL Integrated ===\n")

    merged = None

    for stem, prefix in FILE_PREFIX_MAP.items():
        df = load_pff_file(stem, prefix)
        if df is None:
            continue

        if merged is None:
            merged = df
        else:
            merged = pd.merge(merged, df, on=MERGE_KEYS, how="outer")
            print(f"  -> After merge: {len(merged):,} rows, {len(merged.columns)} cols")

    if merged is None:
        print("ERROR: No PFF files loaded. Check data/pff/ directory.")
        return

    # Ensure season is integer where possible
    merged["season"] = pd.to_numeric(merged["season"], errors="coerce")

    # Sort for readability
    merged = merged.sort_values(["player_id", "season"], na_position="last").reset_index(drop=True)

    merged.to_csv(OUT_PATH, index=False)
    print(f"\nSaved: {OUT_PATH}")
    print(f"Shape: {merged.shape[0]:,} rows x {merged.shape[1]} cols")


if __name__ == "__main__":
    main()
