"""
Pull all free nflverse data via nfl_data_py.
Saves CSV files to data/nflverse/
Covers: player stats (reg + playoffs), NGS, injuries,
        contracts, draft picks, combine, rosters, snap counts.
"""

import os
import warnings

import nfl_data_py as nfl

warnings.filterwarnings("ignore")

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse")
os.makedirs(OUT, exist_ok=True)

SEASONS = list(range(2012, 2025))


def save(df, name):
    path = os.path.join(OUT, f"{name}.csv")
    df.to_csv(path, index=False)
    print(f"  ✅ {name}.csv  — {len(df):,} rows x {df.shape[1]} cols")


# ── 1. Player stats — offense (includes playoff weeks) ───────────────────────
print("\n[1/9] Player stats (offense, reg + playoffs) ...")
try:
    stats = nfl.import_weekly_data(SEASONS)
    save(stats, "player_stats_weekly")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 2. Season-level player stats ─────────────────────────────────────────────
print("\n[2/9] Season-level player stats ...")
try:
    season_stats = nfl.import_seasonal_data(SEASONS)
    save(season_stats, "player_stats_seasonal")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 3. Rosters ────────────────────────────────────────────────────────────────
print("\n[3/9] Rosters ...")
try:
    rosters = nfl.import_weekly_rosters(SEASONS)
    save(rosters, "rosters")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 4. Draft picks ────────────────────────────────────────────────────────────
print("\n[4/9] Draft picks ...")
try:
    draft = nfl.import_draft_picks(list(range(2000, 2025)))
    save(draft, "draft_picks")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 5. Combine ────────────────────────────────────────────────────────────────
print("\n[5/9] Combine ...")
try:
    combine = nfl.import_combine_data(list(range(2000, 2025)))
    save(combine, "combine")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 6. Injuries ───────────────────────────────────────────────────────────────
print("\n[6/9] Injuries ...")
try:
    injuries = nfl.import_injuries(SEASONS)
    save(injuries, "injuries")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 7. NGS — passing, rushing, receiving ─────────────────────────────────────
print("\n[7/9] Next Gen Stats ...")
for stat_type in ["passing", "rushing", "receiving"]:
    try:
        ngs = nfl.import_ngs_data(stat_type, SEASONS)
        save(ngs, f"ngs_{stat_type}")
    except Exception as e:
        print(f"  [ERROR] {stat_type}: {e}")

# ── 8. Snap counts ────────────────────────────────────────────────────────────
print("\n[8/9] Snap counts ...")
try:
    snaps = nfl.import_snap_counts(list(range(2012, 2025)))
    save(snaps, "snap_counts")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 9. Contracts (OTC) ────────────────────────────────────────────────────────
print("\n[9/9] Contracts ...")
try:
    contracts = nfl.import_contracts()
    save(contracts, "contracts")
except Exception as e:
    print(f"  [ERROR] {e}")

print(f"\n✅ All done. Files saved to {OUT}")
print(f"   Files: {', '.join(os.listdir(OUT))}")
