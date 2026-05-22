"""
Pull NFL play-by-play data and aggregate EPA (Expected Points Added) and
WPA (Win Probability Added) to player/season level.

EPA is the single most important context-adjusted production metric in
modern NFL analytics. This replaces counting stats for evaluating how
much a player actually helps their team win.

Aggregates:
  Offense (passing/rushing/receiving):
    - epa_per_play, epa_total, wpa_total
    - success_rate (play with EPA > 0)
    - air_epa, yac_epa (for receivers)
    - cpoe (completion pct over expectation — for QBs, already in NGS but now with EPA context)

  Defense:
    - def_epa_per_play (lower = better defender)

Saves:
  data/nflverse/pbp_epa_player_season.csv
  data/nflverse/pbp_epa_team_season.csv

NOTE: PBP data is large (~1-2GB total for 2012-2024). Pull uses
      include_participation=False to skip participation data (saves ~40%).
      Each season is saved incrementally so the pull is resumable.
"""

import os
import warnings
import pandas as pd
import nfl_data_py as nfl

warnings.filterwarnings("ignore")

NV = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse")
PBP_DIR = os.path.join(NV, "pbp_raw")
os.makedirs(PBP_DIR, exist_ok=True)

SEASONS = list(range(2012, 2025))

# Minimal columns needed — avoids loading the full ~400-column PBP
COLS = [
    "play_id", "game_id", "season", "week", "season_type", "game_type",
    "posteam", "defteam",
    # Play type
    "play_type", "pass_attempt", "rush_attempt", "special_teams_play",
    # Player IDs (passer, rusher, receiver)
    "passer_player_id", "passer_player_name",
    "rusher_player_id", "rusher_player_name",
    "receiver_player_id", "receiver_player_name",
    # EPA/WPA
    "epa", "wpa", "success",
    # Passing specific
    "complete_pass", "air_epa", "yac_epa", "cpoe", "yards_gained",
    "pass_location", "air_yards", "yards_after_catch",
    # Rushing specific
    "rushing_yards",
    # Defensive credit
    "solo_tackle_1_player_id", "solo_tackle_1_player_name",
    "assist_tackle_1_player_id", "assist_tackle_1_player_name",
    "sack_player_id", "sack_player_name",
    "interception_player_id", "interception_player_name",
    "forced_fumble_player_1_player_id", "forced_fumble_player_1_player_name",
    # Context
    "down", "ydstogo", "yardline_100", "score_differential", "half_seconds_remaining",
    "qb_scramble", "no_huddle", "shotgun",
]


def aggregate_player_epa(pbp):
    """Aggregate play-by-play to player/season EPA metrics."""
    reg = pbp[pbp["season_type"] == "REG"].copy()

    # ── QB / Passer EPA ──────────────────────────────────────────────────────
    pass_plays = reg[
        reg["pass_attempt"] == 1
    ].copy()

    qb_agg = pass_plays.groupby(
        ["season", "passer_player_id", "passer_player_name", "posteam"]
    ).agg(
        qb_dropbacks       = ("play_id", "count"),
        qb_epa_total       = ("epa", "sum"),
        qb_epa_per_play    = ("epa", "mean"),
        qb_wpa_total       = ("wpa", "sum"),
        qb_success_rate    = ("success", "mean"),
        qb_cpoe_mean       = ("cpoe", "mean"),
        qb_air_epa_mean    = ("air_epa", "mean"),
        qb_yac_epa_mean    = ("yac_epa", "mean"),
        qb_complete_passes = ("complete_pass", "sum"),
        qb_attempts        = ("pass_attempt", "sum"),
    ).reset_index().rename(columns={
        "passer_player_id":   "player_id",
        "passer_player_name": "player_name",
        "posteam":            "team",
    })
    qb_agg["position_group"] = "QB"

    # ── Rusher EPA ───────────────────────────────────────────────────────────
    rush_plays = reg[
        (reg["rush_attempt"] == 1) & (reg["qb_scramble"] == 0)
    ].copy()

    rb_agg = rush_plays.groupby(
        ["season", "rusher_player_id", "rusher_player_name", "posteam"]
    ).agg(
        rush_attempts      = ("play_id", "count"),
        rush_epa_total     = ("epa", "sum"),
        rush_epa_per_play  = ("epa", "mean"),
        rush_wpa_total     = ("wpa", "sum"),
        rush_success_rate  = ("success", "mean"),
        rush_yards_total   = ("rushing_yards", "sum"),
    ).reset_index().rename(columns={
        "rusher_player_id":   "player_id",
        "rusher_player_name": "player_name",
        "posteam":            "team",
    })
    rb_agg["position_group"] = "RB"

    # ── Receiver EPA ─────────────────────────────────────────────────────────
    recv_plays = reg[
        reg["receiver_player_id"].notna()
    ].copy()

    wr_agg = recv_plays.groupby(
        ["season", "receiver_player_id", "receiver_player_name", "posteam"]
    ).agg(
        targets            = ("play_id", "count"),
        receptions         = ("complete_pass", "sum"),
        recv_epa_total     = ("epa", "sum"),
        recv_epa_per_play  = ("epa", "mean"),
        recv_wpa_total     = ("wpa", "sum"),
        recv_success_rate  = ("success", "mean"),
        recv_air_epa_mean  = ("air_epa", "mean"),
        recv_yac_epa_mean  = ("yac_epa", "mean"),
        recv_yards         = ("yards_gained", "sum"),
        air_yards_total    = ("air_yards", "sum"),
        yac_total          = ("yards_after_catch", "sum"),
    ).reset_index().rename(columns={
        "receiver_player_id":   "player_id",
        "receiver_player_name": "player_name",
        "posteam":              "team",
    })
    wr_agg["position_group"] = "RECV"

    # ── Defensive EPA ────────────────────────────────────────────────────────
    def_plays = reg[reg["epa"].notna()].copy()
    def_plays["def_epa"] = -def_plays["epa"]  # flip: negative EPA for offense = good defense

    sacks = def_plays[def_plays["sack_player_id"].notna()].groupby(
        ["season", "sack_player_id", "sack_player_name", "defteam"]
    ).agg(
        sacks              = ("play_id", "count"),
        sack_epa           = ("def_epa", "sum"),
    ).reset_index().rename(columns={
        "sack_player_id":   "player_id",
        "sack_player_name": "player_name",
        "defteam":          "team",
    })

    ints = def_plays[def_plays["interception_player_id"].notna()].groupby(
        ["season", "interception_player_id", "interception_player_name", "defteam"]
    ).agg(
        interceptions      = ("play_id", "count"),
        int_epa            = ("def_epa", "sum"),
    ).reset_index().rename(columns={
        "interception_player_id":   "player_id",
        "interception_player_name": "player_name",
        "defteam":                  "team",
    })

    def_agg = sacks.merge(
        ints, on=["season", "player_id", "player_name", "team"], how="outer"
    )
    def_agg["position_group"] = "DEF"

    return qb_agg, rb_agg, wr_agg, def_agg


def aggregate_team_epa(pbp):
    """Aggregate to team/season level."""
    reg = pbp[pbp["season_type"] == "REG"].copy()

    off = reg[reg["play_type"].isin(["pass", "run"])].groupby(
        ["season", "posteam"]
    ).agg(
        off_plays         = ("play_id", "count"),
        off_epa_total     = ("epa", "sum"),
        off_epa_per_play  = ("epa", "mean"),
        off_success_rate  = ("success", "mean"),
        off_wpa_total     = ("wpa", "sum"),
    ).reset_index().rename(columns={"posteam": "team"})

    reg["def_epa"] = -reg["epa"]
    def_ = reg[reg["play_type"].isin(["pass", "run"])].groupby(
        ["season", "defteam"]
    ).agg(
        def_plays         = ("play_id", "count"),
        def_epa_total     = ("def_epa", "sum"),
        def_epa_per_play  = ("def_epa", "mean"),
        def_success_rate  = ("success", "mean"),
    ).reset_index().rename(columns={"defteam": "team"})

    team = off.merge(def_, on=["season", "team"], how="outer")
    return team


# ── Pull PBP by season (resumable) ───────────────────────────────────────────

all_qb, all_rb, all_wr, all_def, all_team = [], [], [], [], []

for season in SEASONS:
    cache_path = os.path.join(PBP_DIR, f"pbp_{season}.parquet")
    print(f"\n  Season {season}...")

    # Try cache first
    if os.path.exists(cache_path):
        print(f"    Loading cached {season}...")
        pbp = pd.read_parquet(cache_path)
    else:
        print(f"    Pulling from nflverse (this may take 1-2 min)...")
        try:
            available_cols = [c for c in COLS if c in nfl.see_pbp_cols()]
            pbp = nfl.import_pbp_data(
                [season],
                columns=available_cols,
                include_participation=False,
                downcast=True,
            )
            pbp.to_parquet(cache_path, index=False)
            print(f"    Cached {season}: {len(pbp):,} plays")
        except Exception as e:
            print(f"    [ERROR] {e}")
            continue

    try:
        qb, rb, wr, def_ = aggregate_player_epa(pbp)
        team = aggregate_team_epa(pbp)
        all_qb.append(qb)
        all_rb.append(rb)
        all_wr.append(wr)
        all_def.append(def_)
        all_team.append(team)
        print(f"    Aggregated: {len(qb)} QBs, {len(rb)} rushers, {len(wr)} receivers")
    except Exception as e:
        print(f"    [AGGREGATE ERROR] {e}")
        import traceback; traceback.print_exc()

# ── Combine and save ──────────────────────────────────────────────────────────

print("\n\nCombining all seasons...")

qb_df  = pd.concat(all_qb,  ignore_index=True) if all_qb  else pd.DataFrame()
rb_df  = pd.concat(all_rb,  ignore_index=True) if all_rb  else pd.DataFrame()
wr_df  = pd.concat(all_wr,  ignore_index=True) if all_wr  else pd.DataFrame()
def_df = pd.concat(all_def, ignore_index=True) if all_def else pd.DataFrame()
team_df = pd.concat(all_team, ignore_index=True) if all_team else pd.DataFrame()

for df, name in [(qb_df, "pbp_epa_qb"), (rb_df, "pbp_epa_rusher"),
                  (wr_df, "pbp_epa_receiver"), (def_df, "pbp_epa_defense"),
                  (team_df, "pbp_epa_team")]:
    if len(df) > 0:
        path = os.path.join(NV, f"{name}.csv")
        df.to_csv(path, index=False)
        print(f"  ✅ {name}.csv — {len(df):,} rows x {df.shape[1]} cols")

print(f"\n✅ EPA aggregation complete.")
print(f"   Output: {NV}")
