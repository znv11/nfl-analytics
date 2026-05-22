"""
Pull all remaining free nflverse data not yet collected.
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


# ── 1. Schedules (weather, betting lines, coaches, QB starters) ───────────────
print("\n[1/12] Schedules ...")
try:
    sched = nfl.import_schedules(SEASONS)
    save(sched, "schedules")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 2. PFR Advanced Stats (bad throw %, drop %, pressure rates) ───────────────
print("\n[2/12] PFR Advanced Stats ...")
for stat_type in ["passing", "rushing", "receiving", "def"]:
    try:
        adv = nfl.import_pfr_advstats(
            list(range(2018, 2025)), stat_type=stat_type
        )
        save(adv, f"pfr_advstats_{stat_type}")
    except Exception as e:
        print(f"  [ERROR] {stat_type}: {e}")

# ── 3. Depth Charts ───────────────────────────────────────────────────────────
print("\n[3/12] Depth Charts ...")
try:
    depth = nfl.import_depth_charts(SEASONS)
    save(depth, "depth_charts")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 4. Officials (referee crew per game) ──────────────────────────────────────
print("\n[4/12] Officials ...")
try:
    officials = nfl.import_officials(list(range(2015, 2025)))
    save(officials, "officials")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 5. ESPN QBR ───────────────────────────────────────────────────────────────
print("\n[5/12] ESPN QBR ...")
try:
    qbr = nfl.import_espn_qbr(SEASONS, frequency="weekly")
    save(qbr, "espn_qbr")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 6. Trade History ──────────────────────────────────────────────────────────
print("\n[6/12] Trade History ...")
try:
    trades = nfl.import_trades()
    save(trades, "trades")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 7. Fantasy Opportunity (expected fantasy points) ─────────────────────────
print("\n[7/12] Fantasy Opportunity ...")
try:
    ff_opp = nfl.import_ff_opportunity(SEASONS, stat_type="weekly")
    save(ff_opp, "ff_opportunity")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 8. Player ID crosswalk (all platform IDs) ────────────────────────────────
print("\n[8/12] Player ID Crosswalk ...")
try:
    ids = nfl.import_ff_playerids()
    save(ids, "player_ids_crosswalk")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 9. Team Stats (season level) ──────────────────────────────────────────────
print("\n[9/12] Team Stats ...")
try:
    team_stats = nfl.import_team_stats(SEASONS)
    save(team_stats, "team_stats")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 10. Team descriptions (colors, logos, conference, division) ───────────────
print("\n[10/12] Team Descriptions ...")
try:
    teams = nfl.import_team_desc()
    save(teams, "team_desc")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 11. Players (master player reference table) ───────────────────────────────
print("\n[11/12] Players Reference ...")
try:
    players = nfl.import_players()
    save(players, "players_ref")
except Exception as e:
    print(f"  [ERROR] {e}")

# ── 12. FTN Charting (motion, play action, RPO, blitz — 2022+) ───────────────
print("\n[12/12] FTN Charting ...")
try:
    ftn = nfl.import_ftn_charting(list(range(2022, 2025)))
    save(ftn, "ftn_charting")
except Exception as e:
    print(f"  [ERROR] {e}")

print(f"\n✅ Done. Files in {OUT}")
