"""
Build advanced PFF feature CSVs:
  - models/pressure_features.csv      (QB grades under pressure / clean / vs blitz)
  - models/receiving_advanced_features.csv  (WR/TE YPRR, route grade, YAC, etc.)
  - models/pass_rush_features.csv     (DL/Edge pass rush win rate, PRP, pressures)

ID linkage: PFF player_id -> players_metadata.pff_id -> gsis_id  (~93-95% match rate)
Run from project root: python scripts/build_advanced_features.py
"""

import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def p(path):
    return os.path.join(ROOT, path)


def load_id_map():
    """Build PFF player_id -> gsis_id lookup via players_metadata.pff_id."""
    meta = pd.read_csv(
        p("data/nflverse/players_metadata.csv"),
        usecols=["gsis_id", "pff_id", "display_name"],
    )
    meta = meta.dropna(subset=["pff_id", "gsis_id"])
    meta["pff_id"] = meta["pff_id"].astype(int)
    id_map = dict(zip(meta["pff_id"], meta["gsis_id"]))
    name_map = dict(zip(meta["pff_id"], meta["display_name"]))
    print(f"  ID map: {len(id_map):,} PFF->gsis_id entries")
    return id_map, name_map


def build_pressure_features(id_map):
    """QB grades split by pressure / no pressure / blitz."""
    print("\n[1/3] Building pressure_features.csv ...")
    df = pd.read_csv(p("data/pff/passing_pressure.csv"))

    keep = [
        "player_id", "player", "season", "position", "team",
        "grades_pass",                  # overall PFF pass grade
        "pressure_grades_pass",         # grade under pressure
        "no_pressure_grades_pass",      # grade clean pocket
        "blitz_grades_pass",            # grade vs blitz
        "pressure_completion_percent",
        "no_pressure_completion_percent",
        "pressure_btt_rate",            # big time throw rate under pressure
        "no_pressure_btt_rate",
        "pressure_twp_rate",            # turnover worthy play rate under pressure
        "no_pressure_twp_rate",
        "pressure_dropbacks",           # sample size under pressure
        "no_pressure_dropbacks",
        "base_dropbacks",               # total dropbacks
    ]
    keep = [c for c in keep if c in df.columns]
    df = df[keep].copy()

    df["gsis_id"] = df["player_id"].map(id_map)
    matched = df["gsis_id"].notna().sum()
    total = len(df)
    print(f"  Rows: {total:,} | gsis_id matched: {matched:,} ({matched/total*100:.1f}%)")

    df2024 = df[df["season"] == 2024]
    print(f"  2024 rows: {len(df2024):,} players | matched: {df2024['gsis_id'].notna().sum():,}")

    df = df.rename(columns={"player": "player_name_pff"})
    out = p("models/pressure_features.csv")
    df.to_csv(out, index=False)
    print(f"  Saved -> {out}")
    return df


def build_receiving_advanced_features(id_map):
    """WR/TE/RB receiving advanced metrics: YPRR, route grade, YAC, etc."""
    print("\n[2/3] Building receiving_advanced_features.csv ...")
    df = pd.read_csv(p("data/pff/receiving_summary.csv"))

    keep = [
        "player_id", "player", "season", "position", "team",
        "targets",
        "receptions",
        "routes",                       # routes run (denominator for YPRR)
        "yprr",                         # yards per route run — THE key WR efficiency metric
        "grades_pass_route",            # PFF route running grade
        "grades_offense",               # overall PFF offense grade
        "yards_after_catch_per_reception",
        "contested_catch_rate",
        "targeted_qb_rating",           # passer rating when targeted
        "avg_depth_of_target",
        "drop_rate",
        "caught_percent",
        "yards",
        "touchdowns",
    ]
    keep = [c for c in keep if c in df.columns]
    df = df[keep].copy()

    df["gsis_id"] = df["player_id"].map(id_map)
    matched = df["gsis_id"].notna().sum()
    total = len(df)
    print(f"  Rows: {total:,} | gsis_id matched: {matched:,} ({matched/total*100:.1f}%)")

    df2024 = df[df["season"] == 2024]
    print(f"  2024 rows: {len(df2024):,} players | matched: {df2024['gsis_id'].notna().sum():,}")

    df = df.rename(columns={"player": "player_name_pff"})
    out = p("models/receiving_advanced_features.csv")
    df.to_csv(out, index=False)
    print(f"  Saved -> {out}")
    return df


def build_pass_rush_features(id_map):
    """DL/Edge pass rush win rate, PRP, pressures, sacks."""
    print("\n[3/3] Building pass_rush_features.csv ...")
    df = pd.read_csv(p("data/pff/defense_pass_rush.csv"))

    keep = [
        "player_id", "player", "season", "position", "team",
        "pass_rush_win_rate",           # % of rushes where defender beats blocker
        "prp",                          # pass rush productivity (PFF composite)
        "sacks",
        "total_pressures",              # sacks + hits + hurries
        "hurries",
        "hits",
        "snap_counts_pass_rush",        # pass rush snaps (sample size)
        "grades_pass_rush_defense",     # overall PFF pass rush grade
        "true_pass_set_pass_rush_win_rate",   # win rate on true pass sets only (more reliable)
        "true_pass_set_total_pressures",
        "true_pass_set_prp",
    ]
    keep = [c for c in keep if c in df.columns]
    df = df[keep].copy()

    df["gsis_id"] = df["player_id"].map(id_map)
    matched = df["gsis_id"].notna().sum()
    total = len(df)
    print(f"  Rows: {total:,} | gsis_id matched: {matched:,} ({matched/total*100:.1f}%)")

    df2024 = df[df["season"] == 2024]
    print(f"  2024 rows: {len(df2024):,} players | matched: {df2024['gsis_id'].notna().sum():,}")

    df = df.rename(columns={"player": "player_name_pff"})
    out = p("models/pass_rush_features.csv")
    df.to_csv(out, index=False)
    print(f"  Saved -> {out}")
    return df


def verify_2024_coverage():
    """Spot-check 2024 data for known players."""
    print("\n[Verify] Spot-checking 2024 coverage ...")

    pf = pd.read_csv(p("models/pressure_features.csv"))
    rf = pd.read_csv(p("models/receiving_advanced_features.csv"))
    dpr = pd.read_csv(p("models/pass_rush_features.csv"))

    # QB check: Brock Purdy
    purdy = pf[(pf["season"] == 2024) & (pf["player_name_pff"].str.contains("Purdy", na=False))]
    if not purdy.empty:
        r = purdy.iloc[0]
        print(f"  Purdy 2024: pressure_grades_pass={r.get('pressure_grades_pass'):.1f}, "
              f"no_pressure_grades_pass={r.get('no_pressure_grades_pass'):.1f}, "
              f"blitz_grades_pass={r.get('blitz_grades_pass'):.1f}")
    else:
        print("  WARNING: Purdy not found in pressure_features 2024")

    # WR check: Tyreek Hill
    hill = rf[(rf["season"] == 2024) & (rf["player_name_pff"].str.contains("Hill", na=False))]
    if not hill.empty:
        r = hill.iloc[0]
        print(f"  T. Hill 2024: yprr={r.get('yprr'):.2f}, "
              f"grades_pass_route={r.get('grades_pass_route'):.1f}, "
              f"yac_per_rec={r.get('yards_after_catch_per_reception'):.2f}")
    else:
        print("  WARNING: Hill not found in receiving_advanced_features 2024")

    # DL check: Micah Parsons
    parsons = dpr[(dpr["season"] == 2024) & (dpr["player_name_pff"].str.contains("Parsons", na=False))]
    if not parsons.empty:
        r = parsons.iloc[0]
        print(f"  Parsons 2024: pass_rush_win_rate={r.get('pass_rush_win_rate'):.1f}%, "
              f"prp={r.get('prp'):.1f}, "
              f"sacks={r.get('sacks'):.0f}")
    else:
        print("  WARNING: Parsons not found in pass_rush_features 2024")

    print("\n  Summary:")
    print(f"  pressure_features.csv:          {len(pf):,} rows, {pf['gsis_id'].notna().sum():,} with gsis_id")
    print(f"  receiving_advanced_features.csv: {len(rf):,} rows, {rf['gsis_id'].notna().sum():,} with gsis_id")
    print(f"  pass_rush_features.csv:          {len(dpr):,} rows, {dpr['gsis_id'].notna().sum():,} with gsis_id")


def main():
    print("=" * 60)
    print("Building Advanced PFF Feature CSVs")
    print("=" * 60)

    id_map, name_map = load_id_map()
    build_pressure_features(id_map)
    build_receiving_advanced_features(id_map)
    build_pass_rush_features(id_map)
    verify_2024_coverage()

    print("\nDone.")


if __name__ == "__main__":
    main()
