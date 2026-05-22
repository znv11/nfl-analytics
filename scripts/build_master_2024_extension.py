"""
Build NFL_Master_2024_2025_extension.csv
=========================================
Extends the master dataset to include 2024 and 2025 seasons using
nflverse as the base (since yearly_player_data.csv only covers 2012-2023).

Approach:
  Base: nflverse player_stats_weekly aggregated to season level (2024 = REG)
        + PBP EPA aggregates for 2025 (weekly_data 404s for 2025)
  Then: join all available supplementary data (salary, NGS, PFR, injuries,
        snaps, EPA, coaching, game conditions, RAS, RAE, etc.)

Output: data/master/NFL_2024_2025_extension.csv
        Compatible column schema with NFL_Master_v3.csv
"""

import os
import re
import warnings
import pandas as pd

warnings.filterwarnings("ignore")

BASE_DIR = os.path.join(os.path.dirname(__file__), "..")
NV   = os.path.join(BASE_DIR, "data", "nflverse")
EXT  = os.path.join(BASE_DIR, "data", "external")
RES  = os.path.join(BASE_DIR, "data", "research")
SAL  = os.path.join(BASE_DIR, "data", "salary")
MAST = os.path.join(BASE_DIR, "data", "master")

SUFFIX_RE = re.compile(r"\b(Jr\.?|Sr\.?|II|III|IV|V)\b\.?", re.IGNORECASE)

TARGET_SEASONS = [2024, 2025]


def norm(name):
    if pd.isna(name):
        return ""
    name = SUFFIX_RE.sub("", str(name))
    name = re.sub(r"[^a-z\s]", "", name.lower())
    return re.sub(r"\s+", " ", name).strip()


def section(title):
    print(f"\n{'─'*60}\n  {title}\n{'─'*60}")


# ── 1. Build base from player_stats_weekly (2024) ─────────────────────────────

section("Base layer: nflverse player_stats (2024 weekly → season agg)")

weekly = pd.read_csv(os.path.join(NV, "player_stats_weekly.csv"), low_memory=False)
weekly["season"] = pd.to_numeric(weekly["season"], errors="coerce")
weekly = weekly[weekly["season"].isin(TARGET_SEASONS)].copy()
print(f"  Weekly rows for 2024–2025: {len(weekly):,}")

# Aggregate to season level
STAT_COLS = [
    "completions", "attempts", "passing_yards", "passing_tds", "interceptions",
    "sacks", "passing_epa", "passing_air_yards", "passing_yards_after_catch",
    "passing_first_downs",
    "carries", "rushing_yards", "rushing_tds", "rushing_epa",
    "rushing_first_downs",
    "receptions", "targets", "receiving_yards", "receiving_tds", "receiving_epa",
    "receiving_air_yards", "receiving_yards_after_catch", "receiving_first_downs",
    "target_share", "air_yards_share", "wopr",
    "fantasy_points", "fantasy_points_ppr",
]

agg_dict = {}
for col in STAT_COLS:
    if col in weekly.columns:
        # Sum counting stats, mean rate stats
        if col in ["target_share", "air_yards_share", "wopr"]:
            agg_dict[col] = "mean"
        else:
            agg_dict[col] = "sum"

agg_dict["week"] = "count"  # games played

weekly_filtered = weekly[weekly["season_type"] == "REG"]
season_agg = weekly_filtered.groupby(
    ["player_id", "player_display_name", "recent_team", "position", "season"]
).agg(agg_dict).reset_index().rename(
    columns={"week": "games_played", "recent_team": "team"}
)

# If 2025 data isn't in weekly (404), it won't be in season_agg — supplement from PBP
seasons_present = season_agg["season"].unique()
print(f"  Seasons in weekly agg: {sorted(seasons_present)}")

print(f"  Season agg rows: {len(season_agg):,}")

# ── 2. Add 2025 EPA from PBP (fills gap where weekly_data is 404) ─────────────

section("PBP EPA layer (covers 2025 where weekly_data unavailable)")

epa_qb   = pd.read_csv(os.path.join(NV, "pbp_epa_qb.csv"), low_memory=False)
epa_rb   = pd.read_csv(os.path.join(NV, "pbp_epa_rusher.csv"), low_memory=False)
epa_recv = pd.read_csv(os.path.join(NV, "pbp_epa_receiver.csv"), low_memory=False)

for df, label in [(epa_qb, "QB"), (epa_rb, "Rusher"), (epa_recv, "Receiver")]:
    df["season"] = pd.to_numeric(df["season"], errors="coerce")
    df["_name_norm"] = df["player_name"].apply(norm)
    df_target = df[df["season"].isin(TARGET_SEASONS)]
    print(f"  {label} EPA rows for 2024-2025: {len(df_target):,}")

# Combine EPA into one table
epa_all = pd.concat([
    epa_qb[["season", "player_id", "player_name", "team",
             "qb_dropbacks", "qb_epa_total", "qb_epa_per_play",
             "qb_success_rate", "qb_cpoe_mean"]],
    epa_rb[["season", "player_id", "player_name", "team",
             "rush_attempts", "rush_epa_total", "rush_epa_per_play",
             "rush_success_rate"]],
    epa_recv[["season", "player_id", "player_name", "team",
              "targets", "receptions", "recv_epa_total",
              "recv_epa_per_play", "recv_success_rate"]],
], axis=0)

epa_all = epa_all[epa_all["season"].isin(TARGET_SEASONS)]
epa_all["_name_norm"] = epa_all["player_name"].apply(norm)

# ── 3. Build the combined 2024/2025 base ──────────────────────────────────────

section("Combining nflverse weekly + EPA base")

season_agg["_name_norm"] = season_agg["player_display_name"].apply(norm)
season_agg = season_agg.rename(columns={"player_display_name": "player_name"})

# For 2025, if not in season_agg, use EPA-only rows
if 2025 not in season_agg["season"].values:
    print("  2025 not in weekly agg — using EPA-only rows for 2025")
    # Get unique players from EPA
    players_2025 = (
        epa_all[epa_all["season"] == 2025][["_name_norm", "player_name", "team", "season"]]
        .drop_duplicates("_name_norm")
    )
    season_agg = pd.concat([season_agg, players_2025], ignore_index=True)

# Merge EPA into base
base = season_agg.merge(
    epa_all.drop(columns=["player_name", "team"]).drop_duplicates(["_name_norm", "season"]),
    on=["_name_norm", "season"], how="left"
)
print(f"  Base after EPA merge: {base.shape[0]:,} rows × {base.shape[1]} cols")

# ── 4. Salary (cap hit) ───────────────────────────────────────────────────────

section("Salary cap data (2024–2025)")
sal = pd.read_csv(os.path.join(SAL, "salary_cap_master.csv"), low_memory=False)
sal["year"] = pd.to_numeric(sal["year"], errors="coerce")
sal_target = sal[sal["year"].isin(TARGET_SEASONS)].copy()
sal_target = sal_target.rename(columns={"year": "season", "player_name": "_sal_name"})
sal_target["_name_norm"] = sal_target["_sal_name"].apply(norm)
sal_keep = ["_name_norm", "season", "cap_hit", "base_salary", "signing_bonus", "total_cash"]
sal_keep = [c for c in sal_keep if c in sal_target.columns]
sal_clean = sal_target[sal_keep].drop_duplicates(subset=["_name_norm", "season"])

pre = base.shape[1]
base = base.merge(sal_clean, on=["_name_norm", "season"], how="left")
matched = base["cap_hit"].notna().sum()
print(f"  Salary matched: {matched:,} / {len(base):,}, added {base.shape[1]-pre} cols")

# ── 5. NGS ────────────────────────────────────────────────────────────────────

section("NGS (passing/rushing/receiving 2024–2025)")

def load_ngs(fname, stat_type, ngs_cols):
    path = os.path.join(NV, fname)
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path, low_memory=False)
    df = df[df.get("season_type", "REG") == "REG"] if "season_type" in df.columns else df
    df["season"] = pd.to_numeric(df["season"], errors="coerce")
    df = df[df["season"].isin(TARGET_SEASONS)]
    df["_name_norm"] = df["player_display_name"].apply(norm)
    available = [c for c in ngs_cols if c in df.columns]
    agg = df.groupby(["_name_norm", "season"])[available].mean().reset_index()
    agg.columns = ["_name_norm", "season"] + [f"ngs_{stat_type}_{c}" for c in available]
    return agg

ngs_pass = load_ngs("ngs_passing.csv", "pass", [
    "avg_time_to_throw", "aggressiveness", "completion_percentage_above_expectation",
    "avg_completed_air_yards",
])
ngs_recv = load_ngs("ngs_receiving.csv", "recv", [
    "avg_separation", "avg_cushion", "avg_yac_above_expectation", "avg_intended_air_yards",
])
ngs_rush = load_ngs("ngs_rushing.csv", "rush", [
    "efficiency", "percent_attempts_gte_eight_defenders",
    "avg_time_to_los", "rush_yards_over_expected_per_att",
])

for ngs_df, label in [(ngs_pass, "pass"), (ngs_recv, "recv"), (ngs_rush, "rush")]:
    if ngs_df is not None:
        base = base.merge(ngs_df, on=["_name_norm", "season"], how="left")
        print(f"  NGS {label}: added {ngs_df.shape[1]-2} cols")

# ── 6. PFR Seasonal ───────────────────────────────────────────────────────────

section("PFR Advanced Stats (2024–2025)")
for stype, cols in [
    ("pass", ["bad_throw_pct", "drop_pct", "pressure_pct", "on_tgt_pct", "pocket_time",
              "rpo_plays", "pa_pass_att", "scrambles"]),
    ("rush", None), ("rec", None),
]:
    path = os.path.join(NV, f"pfr_seasonal_{stype}.csv")
    if os.path.exists(path):
        df = pd.read_csv(path, low_memory=False)
        df["season"] = pd.to_numeric(df["season"], errors="coerce")
        df = df[df["season"].isin(TARGET_SEASONS)].copy()
        df["_name_norm"] = df["player"].apply(norm)
        skip = {"player", "_name_norm", "season", "pfr_id", "tm", "age", "pos", "g", "gs"}
        keep = [c for c in df.columns if c not in skip]
        renamed = {c: f"pfr_{stype}_{c}" for c in keep}
        df_clean = df[["_name_norm", "season"] + keep].rename(
            columns=renamed
        ).drop_duplicates(["_name_norm", "season"])
        pre = base.shape[1]
        base = base.merge(df_clean, on=["_name_norm", "season"], how="left")
        print(f"  PFR {stype}: {len(df)} rows, added {base.shape[1]-pre} cols")

# ── 7. Injuries ───────────────────────────────────────────────────────────────

section("Injuries (2024–2025)")
inj = pd.read_csv(os.path.join(NV, "injuries.csv"), low_memory=False)
inj["season"] = pd.to_numeric(inj["season"], errors="coerce")
inj = inj[inj["season"].isin(TARGET_SEASONS)]
inj["_name_norm"] = inj["full_name"].apply(norm)
inj["is_out"] = inj["report_status"].str.upper().str.strip() == "OUT"
inj_agg = inj.groupby(["_name_norm", "season"]).agg(
    games_on_injury_report=("week", "count"),
    injury_out_games=("is_out", "sum"),
).reset_index()
base = base.merge(inj_agg, on=["_name_norm", "season"], how="left")
print(f"  Injuries matched: {base['games_on_injury_report'].notna().sum():,}")

# ── 8. Snap counts ────────────────────────────────────────────────────────────

section("Snap counts (2024–2025)")
snaps = pd.read_csv(os.path.join(NV, "snap_counts.csv"), low_memory=False)
snaps["season"] = pd.to_numeric(snaps["season"], errors="coerce")
snaps = snaps[(snaps["season"].isin(TARGET_SEASONS)) & (snaps["game_type"] == "REG")]
snaps["_name_norm"] = snaps["player"].apply(norm)
snaps["offense_pct"] = pd.to_numeric(snaps["offense_pct"], errors="coerce")
snaps["offense_snaps"] = pd.to_numeric(snaps["offense_snaps"], errors="coerce")
snap_agg = snaps.groupby(["_name_norm", "season"]).agg(
    total_snaps=("offense_snaps", "sum"),
    avg_snap_pct=("offense_pct", "mean"),
).reset_index()
base = base.merge(snap_agg, on=["_name_norm", "season"], how="left")
print(f"  Snaps matched: {base['total_snaps'].notna().sum():,}")

# ── 9. Team context (coaching, records) ───────────────────────────────────────

section("Team context (coaching, records)")

# ESPN team records (check if 2024 and 2025 present)
espn_path = os.path.join(EXT, "espn_team_records.csv")
if os.path.exists(espn_path):
    records = pd.read_csv(espn_path, low_memory=False)
    records["season"] = pd.to_numeric(records["season"], errors="coerce")
    records_target = records[records["season"].isin(TARGET_SEASONS)]
    print(f"  ESPN records for 2024-2025: {len(records_target)} rows")
    if len(records_target) > 0:
        base = base.merge(
            records_target.drop_duplicates(["team", "season"]),
            on=["team", "season"], how="left"
        )

# Coaching
coach_path = os.path.join(EXT, "coach_season_records.csv")
if os.path.exists(coach_path):
    coaches = pd.read_csv(coach_path, low_memory=False)
    coaches["season"] = pd.to_numeric(coaches["season"], errors="coerce")
    coaches_target = coaches[coaches["season"].isin(TARGET_SEASONS)]
    if len(coaches_target) > 0:
        coaches_clean = (
            coaches_target[["team", "season", "coach", "win_pct"]]
            .rename(columns={"coach": "hc_name", "win_pct": "hc_season_win_pct"})
            .sort_values("hc_season_win_pct", ascending=False)
            .drop_duplicates(["team", "season"])
        )
        base = base.merge(coaches_clean, on=["team", "season"], how="left")
        print(f"  Coaching matched: {base['hc_name'].notna().sum():,}")

# ── 10. Coaching continuity (HC change flag, tenure) ──────────────────────────

section("Coaching continuity (2024–2025)")
cont_path = os.path.join(RES, "team_coaching_continuity.csv")
if os.path.exists(cont_path):
    cont = pd.read_csv(cont_path, low_memory=False)
    cont["season"] = pd.to_numeric(cont["season"], errors="coerce")
    cont_target = cont[cont["season"].isin(TARGET_SEASONS)]
    cont_clean = (
        cont_target[["team", "season", "hc_change", "hc_tenure_years"]]
        .drop_duplicates(["team", "season"])
    )
    base = base.merge(cont_clean, on=["team", "season"], how="left")
    print(f"  Coaching continuity matched: {base['hc_change'].notna().sum():,}")

# ── 11. Relative Athleticism Score (RAS) from combine ─────────────────────────

section("RAS — Relative Athleticism Score")
ras_path = os.path.join(RES, "combine_athletic_scores.csv")
if os.path.exists(ras_path):
    ras = pd.read_csv(ras_path, low_memory=False)
    ras["_name_norm"] = ras["player_name"].apply(norm)
    ras_keep = [c for c in ras.columns
                if c not in ["player_name", "pos", "school", "season", "draft_ovr", "_name_norm"]]
    ras_clean = ras[["_name_norm"] + ras_keep].drop_duplicates("_name_norm")
    pre = base.shape[1]
    base = base.merge(ras_clean, on="_name_norm", how="left")
    print(f"  RAS matched: {base['ras_score'].notna().sum() if 'ras_score' in base.columns else 0:,}, added {base.shape[1]-pre} cols")

# ── 12. Relative Age Effect (birth month / quarter) ───────────────────────────

section("RAE — Relative Age Effect")
rae_path = os.path.join(RES, "player_birth_rae_flags.csv")
if os.path.exists(rae_path):
    rae = pd.read_csv(rae_path, low_memory=False)
    rae["_name_norm"] = rae["display_name"].apply(norm)
    rae_clean = rae[["_name_norm", "birth_month", "birth_quarter", "rae_quarter"]].drop_duplicates("_name_norm")
    pre = base.shape[1]
    base = base.merge(rae_clean, on="_name_norm", how="left")
    print(f"  RAE matched: {base['birth_month'].notna().sum() if 'birth_month' in base.columns else 0:,}, added {base.shape[1]-pre} cols")

# ── 13. Draft capital value ────────────────────────────────────────────────────

section("Draft capital (pick value curves)")
dc_path = os.path.join(RES, "draft_picks_with_capital_value.csv")
if os.path.exists(dc_path):
    dc = pd.read_csv(dc_path, low_memory=False)
    name_col_dc = next((c for c in ["player_name", "pfr_player_name"] if c in dc.columns), None)
    dc["_name_norm"] = dc[name_col_dc].apply(norm) if name_col_dc else ""
    dc_keep = [c for c in ["pfr_av", "car_av", "draft_round", "draft_ovr",
                            "stuart", "johnson", "hill", "otc", "pff"]
               if c in dc.columns]
    dc_clean = (
        dc[["_name_norm"] + dc_keep]
        .drop_duplicates("_name_norm")
    )
    pre = base.shape[1]
    base = base.merge(dc_clean, on="_name_norm", how="left")
    check_col = next((c for c in ["otc", "pff", "stuart"] if c in base.columns), None)
    print(f"  Draft capital matched: {base[check_col].notna().sum() if check_col else 0:,}, added {base.shape[1]-pre} cols")

# ── 14. Contract year flag ────────────────────────────────────────────────────

section("Contract year flag (2024–2025)")
cy_path = os.path.join(RES, "contract_year_flags.csv")
if os.path.exists(cy_path):
    cy = pd.read_csv(cy_path, low_memory=False)
    cy["_name_norm"] = cy["player"].apply(norm)
    cy["season"] = pd.to_numeric(cy["season"], errors="coerce")
    cy_target = cy[cy["season"].isin(TARGET_SEASONS)]
    cy_clean = (
        cy_target[["_name_norm", "season", "is_contract_year",
                   "contract_year_num", "contract_total_years"]]
        .drop_duplicates(["_name_norm", "season"])
    )
    pre = base.shape[1]
    base = base.merge(cy_clean, on=["_name_norm", "season"], how="left")
    print(f"  Contract year matched: {base['is_contract_year'].notna().sum() if 'is_contract_year' in base.columns else 0:,}, added {base.shape[1]-pre} cols")

# ── 15. Game condition splits (primetime, dome, cold, turf) ───────────────────

section("Game condition splits (2024–2025)")
splits_path = os.path.join(RES, "player_game_condition_splits.csv")
if os.path.exists(splits_path):
    splits = pd.read_csv(splits_path, low_memory=False)
    splits["season"] = pd.to_numeric(splits["season"], errors="coerce")
    splits_target = splits[splits["season"].isin(TARGET_SEASONS)]
    if len(splits_target) > 0:
        splits_target = splits_target.copy()
        splits_target["_name_norm"] = splits_target["player_display_name"].apply(norm)
        drop_cols = ["player_id", "player_display_name"]
        splits_target = splits_target.drop(columns=[c for c in drop_cols if c in splits_target.columns])
        splits_target = splits_target.drop_duplicates(["_name_norm", "season"])
        pre = base.shape[1]
        base = base.merge(splits_target, on=["_name_norm", "season"], how="left")
        print(f"  Condition splits matched: {base['primetime_split'].notna().sum() if 'primetime_split' in base.columns else 0:,}, added {base.shape[1]-pre} cols")
    else:
        print("  [SKIP] No 2024-2025 rows in condition splits (weekly stats stop at 2024)")

# ── 16. Team avg spread line (team strength proxy) ────────────────────────────

section("Team spread line proxy (2024–2025)")
sched_path = os.path.join(NV, "schedules.csv")
if os.path.exists(sched_path):
    sched_sp = pd.read_csv(sched_path, low_memory=False)
    sched_sp["season"] = pd.to_numeric(sched_sp["season"], errors="coerce")
    sched_sp["spread_line"] = pd.to_numeric(sched_sp["spread_line"], errors="coerce")
    sched_sp = sched_sp[sched_sp["season"].isin(TARGET_SEASONS)]
    home_sp = sched_sp[["season", "home_team", "spread_line"]].rename(columns={"home_team": "team"})
    away_sp = sched_sp[["season", "away_team", "spread_line"]].copy()
    away_sp["spread_line"] = -sched_sp["spread_line"]
    away_sp = away_sp.rename(columns={"away_team": "team"})
    spreads = pd.concat([home_sp, away_sp])
    team_spread = spreads.groupby(["team", "season"]).agg(
        avg_spread_line=("spread_line", "mean")
    ).reset_index()
    base = base.merge(team_spread, on=["team", "season"], how="left")
    print(f"  Spread line matched: {base['avg_spread_line'].notna().sum() if 'avg_spread_line' in base.columns else 0:,}")

# ── 17. Clean up and save ─────────────────────────────────────────────────────

section("Saving NFL_2024_2025_extension.csv")

base = base.loc[:, ~base.columns.duplicated()]
if "_name_norm" in base.columns:
    base.drop(columns=["_name_norm"], inplace=True)

out_path = os.path.join(MAST, "NFL_2024_2025_extension.csv")
base.to_csv(out_path, index=False)
print(f"\n✅ Saved: {out_path}")
print(f"   Shape: {base.shape[0]:,} rows × {base.shape[1]} columns")
print(f"   Seasons: {sorted(base['season'].dropna().unique().astype(int))}")

# Column inventory
print("\n  Key column coverage:")
for label, cols in [
    ("EPA",       ["qb_epa_per_play", "rush_epa_per_play", "recv_epa_per_play"]),
    ("NGS",       ["ngs_pass_completion_percentage_above_expectation", "ngs_recv_avg_separation"]),
    ("PFR",       ["pfr_pass_bad_throw_pct", "pfr_pass_pressure_pct"]),
    ("Salary",    ["cap_hit"]),
    ("Injuries",  ["games_on_injury_report"]),
    ("Snaps",     ["total_snaps", "avg_snap_pct"]),
    ("RAS",       ["ras_score", "ras_percentile"]),
    ("RAE",       ["birth_quarter", "rae_quarter"]),
    ("Draft",     ["draft_ovr", "otc"]),
    ("Contract",  ["is_contract_year"]),
    ("Splits",    ["primetime_split", "dome_split"]),
    ("Coaching",  ["hc_change", "hc_tenure_years"]),
    ("Spread",    ["avg_spread_line"]),
]:
    matched = sum(c in base.columns and base[c].notna().sum() > 0 for c in cols)
    print(f"  {label:<10}: {matched}/{len(cols)} cols have data")
