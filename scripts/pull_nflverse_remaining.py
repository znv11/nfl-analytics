"""
Pull all remaining nflverse data — corrected for actual nfl_data_py API.
Saves to data/nflverse/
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
    print(f"  ✅ {name}.csv — {len(df):,} rows x {df.shape[1]} cols")


# ── 1. ESPN QBR (opponent-adjusted, weekly + season) ────────────────────────
print("\n[1/11] ESPN QBR ...")
try:
    qbr_weekly = nfl.import_qbr(years=SEASONS, frequency="weekly")
    save(qbr_weekly, "espn_qbr_weekly")
except Exception as e:
    print(f"  [ERROR] weekly: {e}")
try:
    qbr_season = nfl.import_qbr(years=SEASONS, frequency="season")
    save(qbr_season, "espn_qbr_season")
except Exception as e:
    print(f"  [ERROR] season: {e}")

# ── 2. PFR Seasonal Advanced Stats (bad throw%, drop%, pressure, RPO, PA) ───
print("\n[2/11] PFR Seasonal Advanced Stats ...")
for stype in ["pass", "rush", "rec", "def"]:
    try:
        df = nfl.import_seasonal_pfr(stype, years=SEASONS)
        save(df, f"pfr_seasonal_{stype}")
    except Exception as e:
        print(f"  [ERROR] {stype}: {e}")

# ── 3. PFR Weekly Advanced Stats ─────────────────────────────────────────────
print("\n[3/11] PFR Weekly Advanced Stats ...")
for stype in ["pass", "rush", "rec", "def"]:
    try:
        df = nfl.import_weekly_pfr(stype, years=SEASONS)
        save(df, f"pfr_weekly_{stype}")
    except Exception as e:
        print(f"  [ERROR] {stype}: {e}")

# ── 4. FTN Charting (motion, play action, RPO, blitz, drop% — 2022+) ────────
print("\n[4/11] FTN Charting ...")
try:
    ftn = nfl.import_ftn_data(years=list(range(2022, 2025)))
    save(ftn, "ftn_charting")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 5. Depth Charts ───────────────────────────────────────────────────────────
print("\n[5/11] Depth Charts ...")
try:
    depth = nfl.import_depth_charts(SEASONS)
    save(depth, "depth_charts")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 6. Officials (referee crew per game) ──────────────────────────────────────
print("\n[6/11] Officials ...")
try:
    officials = nfl.import_officials(list(range(2015, 2025)))
    save(officials, "officials")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 7. Player ID Crosswalk (all platform IDs) ────────────────────────────────
print("\n[7/11] Player ID Crosswalk ...")
try:
    ids = nfl.import_ids()
    save(ids, "player_ids_crosswalk")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 8. Draft Values (Baldwin/Johnson/OTC pick charts) ────────────────────
print("\n[8/11] Draft Values ...")
try:
    dv = nfl.import_draft_values().drop(columns=["pff"], errors="ignore")
    save(dv, "draft_values")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 9. Team Descriptions (conference, division, colors, logos) ───────────────
print("\n[9/11] Team Descriptions ...")
try:
    teams = nfl.import_team_desc()
    save(teams, "team_desc")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 10. Players Reference ─────────────────────────────────────────────────────
print("\n[10/11] Players Reference ...")
try:
    players = nfl.import_players()
    save(players, "players_ref")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 11. Win Totals (O/U lines) ────────────────────────────────────────────────
print("\n[11/11] Win Totals ...")
try:
    wt = nfl.import_win_totals(years=SEASONS)
    save(wt, "win_totals")
except Exception as e:
    print(f"  [ERROR] {e}")

print(f"\n✅ Done. Files in {OUT}")
print(f"   All files: {sorted(os.listdir(OUT))}")
