"""
NFL Master Dataset v3 Builder
==============================
Extends NFL_Master_v2.csv with all newly collected data sources:

New columns added:
  PFR Advanced Stats (2018+):
    pass: bad_throw_pct, drop_pct, pressure_pct, on_tgt_pct, pocket_time,
          rpo_plays, pa_pass_att, scrambles, throwaways
    rush: yds_before_contact_per_att, yds_after_contact_per_att, broken_tackles
    rec:  drop_pct, int_tgt_pct, yac_per_reception, contested_tgt_pct
    def:  sacks, qbhits, pressures, blitzes, coverage_snaps, targets_allowed

  ESPN QBR:
    espn_qbr (season-level opponent-adjusted QB rating)

  FTN Charting (2022+):
    motion_pct, play_action_pct, rpo_pct, blitz_pct, drop_pct_ftn

  ESPN Team Records:
    team_wins, team_losses, team_pts_for, team_pts_against,
    team_point_diff, team_playoff_seed, team_sov, team_sos

  Coaching Continuity:
    hc_name, hc_change (did HC change before this season),
    hc_tenure_years (seasons under current HC)

  Game Condition Splits:
    primetime_split, dome_split, cold_split, turf_split
    (performance delta vs. normal conditions)

  Relative Athleticism:
    ras_score, ras_percentile, forty_zscore, vertical_zscore, etc.

  Relative Age Effect:
    birth_month, birth_quarter, rae_quarter

  Win Total / Vegas Lines:
    preseason_wins_ou (team's preseason O/U line for that season)

  Contract Year:
    is_contract_year (1 = last year of current deal)
"""

import os
import re
import warnings
import pandas as pd

warnings.filterwarnings("ignore")

BASE = os.path.join(os.path.dirname(__file__), "..")
V2_IN   = os.path.join(BASE, "data", "master", "NFL_Master_v2.csv")
V3_OUT  = os.path.join(BASE, "data", "master", "NFL_Master_v3.csv")
NV      = os.path.join(BASE, "data", "nflverse")
EXT     = os.path.join(BASE, "data", "external")
RES     = os.path.join(BASE, "data", "research")

SUFFIX_RE = re.compile(r"\b(Jr\.?|Sr\.?|II|III|IV|V)\b\.?", re.IGNORECASE)


def norm(name):
    if pd.isna(name):
        return ""
    name = SUFFIX_RE.sub("", str(name))
    name = re.sub(r"[^a-z\s]", "", name.lower())
    return re.sub(r"\s+", " ", name).strip()


def section(title):
    print(f"\n{'─'*60}\n  {title}\n{'─'*60}")


def file_exists(path):
    if not os.path.exists(path):
        print(f"  [SKIP] Not found: {os.path.basename(path)}")
        return False
    return True


# ── Load base ─────────────────────────────────────────────────────────────────

section("Loading NFL_Master_v2")
base = pd.read_csv(V2_IN, low_memory=False)
base["season"] = pd.to_numeric(base["season"], errors="coerce")
base["_name_norm"] = base["player_name"].apply(norm)
print(f"  Base: {base.shape[0]:,} rows × {base.shape[1]} cols")
print(f"  Seasons: {int(base['season'].min())}–{int(base['season'].max())}")
base_rows = base.shape[0]


# ── 1. PFR SEASONAL PASSING ADVANCED STATS ────────────────────────────────────

section("1/10  PFR Seasonal — Passing (bad_throw%, drop%, pressure%)")
path = os.path.join(NV, "pfr_seasonal_pass.csv")
if file_exists(path):
    pfr_pass = pd.read_csv(path, low_memory=False)
    pfr_pass["_name_norm"] = pfr_pass["player"].apply(norm)
    pfr_pass["season"] = pd.to_numeric(pfr_pass["season"], errors="coerce")
    keep_cols = [
        "bad_throw_pct", "drop_pct", "pocket_time",
        "times_blitzed", "times_hurried", "times_pressured", "pressure_pct",
        "on_tgt_pct", "rpo_plays", "rpo_yards", "pa_pass_att", "pa_pass_yards",
        "scrambles", "throwaways", "spikes",
        "intended_air_yards_per_pass_attempt",
        "completed_air_yards_per_completion",
    ]
    available = [c for c in keep_cols if c in pfr_pass.columns]
    renamed = {c: f"pfr_pass_{c}" for c in available}
    pfr_pass_agg = (
        pfr_pass[["_name_norm", "season"] + available]
        .rename(columns=renamed)
        .drop_duplicates(subset=["_name_norm", "season"])
    )
    pre = base.shape[1]
    base = base.merge(pfr_pass_agg, on=["_name_norm", "season"], how="left")
    matched = base["pfr_pass_bad_throw_pct"].notna().sum() if "pfr_pass_bad_throw_pct" in base.columns else 0
    print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")


# ── 2. PFR SEASONAL RUSHING ADVANCED STATS ────────────────────────────────────

section("2/10  PFR Seasonal — Rushing (yds before/after contact)")
path = os.path.join(NV, "pfr_seasonal_rush.csv")
if file_exists(path):
    pfr_rush = pd.read_csv(path, low_memory=False)
    pfr_rush["_name_norm"] = pfr_rush["player"].apply(norm)
    pfr_rush["season"] = pd.to_numeric(pfr_rush["season"], errors="coerce")
    keep_cols = [c for c in pfr_rush.columns
                 if c not in ["player", "_name_norm", "season", "pfr_id", "tm", "age", "pos", "g", "gs"]]
    renamed = {c: f"pfr_rush_{c}" for c in keep_cols}
    pfr_rush_agg = (
        pfr_rush[["_name_norm", "season"] + keep_cols]
        .rename(columns=renamed)
        .drop_duplicates(subset=["_name_norm", "season"])
    )
    pre = base.shape[1]
    base = base.merge(pfr_rush_agg, on=["_name_norm", "season"], how="left")
    print(f"  Added {base.shape[1]-pre} cols")


# ── 3. PFR SEASONAL RECEIVING ADVANCED STATS ──────────────────────────────────

section("3/10  PFR Seasonal — Receiving (drop%, yac, contested)")
path = os.path.join(NV, "pfr_seasonal_rec.csv")
if file_exists(path):
    pfr_rec = pd.read_csv(path, low_memory=False)
    pfr_rec["_name_norm"] = pfr_rec["player"].apply(norm)
    pfr_rec["season"] = pd.to_numeric(pfr_rec["season"], errors="coerce")
    keep_cols = [c for c in pfr_rec.columns
                 if c not in ["player", "_name_norm", "season", "pfr_id", "tm", "age", "pos", "g", "gs"]]
    renamed = {c: f"pfr_rec_{c}" for c in keep_cols}
    pfr_rec_agg = (
        pfr_rec[["_name_norm", "season"] + keep_cols]
        .rename(columns=renamed)
        .drop_duplicates(subset=["_name_norm", "season"])
    )
    pre = base.shape[1]
    base = base.merge(pfr_rec_agg, on=["_name_norm", "season"], how="left")
    print(f"  Added {base.shape[1]-pre} cols")


# ── 4. ESPN QBR ───────────────────────────────────────────────────────────────

section("4/10  ESPN QBR (opponent-adjusted QB rating)")
path = os.path.join(NV, "espn_qbr_season.csv")
if file_exists(path):
    qbr = pd.read_csv(path, low_memory=False)
    print(f"  QBR cols: {list(qbr.columns)}")
    qbr["season"] = pd.to_numeric(qbr["season"], errors="coerce")

    # Use name_display (full name) for matching — name_short uses initials only
    name_col = "name_display" if "name_display" in qbr.columns else (
        next((c for c in qbr.columns if "name" in c.lower()), None)
    )
    if name_col:
        qbr["_name_norm"] = qbr[name_col].apply(norm)
        exclude = {name_col, "_name_norm", "season", "team_abb", "team",
                   "player_id", "season_type", "game_id", "game_week",
                   "week_text", "rank", "name_short", "name_first",
                   "name_last", "headshot_href"}
        qbr_keep = [c for c in qbr.columns if c not in exclude]
        renamed = {c: f"espn_qbr_{c}" for c in qbr_keep}
        qbr_agg = (
            qbr[["_name_norm", "season"] + qbr_keep]
            .rename(columns=renamed)
            .drop_duplicates(subset=["_name_norm", "season"])
        )
        pre = base.shape[1]
        base = base.merge(qbr_agg, on=["_name_norm", "season"], how="left")
        first_col = f"espn_qbr_{qbr_keep[0]}" if qbr_keep else None
        matched = base[first_col].notna().sum() if first_col and first_col in base.columns else 0
        print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")
    else:
        print(f"  [WARN] No name column found in QBR data")


# ── 5. ESPN TEAM RECORDS ──────────────────────────────────────────────────────

section("5/10  ESPN Team Records (W/L, pts, playoff seed)")
path = os.path.join(EXT, "espn_team_records.csv")
if file_exists(path):
    records = pd.read_csv(path, low_memory=False)
    records["season"] = pd.to_numeric(records["season"], errors="coerce")
    # Keep the most useful team-level columns
    keep_cols = [c for c in records.columns if c.startswith("total_") or c == "team"]
    rename_map = {
        "total_wins":               "team_wins",
        "total_losses":             "team_losses",
        "total_OTLosses":           "team_ot_losses",
        "total_gamesPlayed":        "team_games_played",
        "total_avgPointsFor":       "team_avg_pts_for",
        "total_avgPointsAgainst":   "team_avg_pts_against",
        "total_differential":       "team_point_diff",
        "total_playoffSeed":        "team_playoff_seed",
        "total_leagueWinPercent":   "team_league_win_pct",
        "total_divisionWinPercent": "team_div_win_pct",
        "total_streak":             "team_streak",
        "total_pointsFor":          "team_pts_for",
        "total_pointsAgainst":      "team_pts_against",
    }
    records_clean = (
        records[["team", "season"] + [c for c in keep_cols if c != "team"]]
        .rename(columns=rename_map)
        .drop_duplicates(subset=["team", "season"])
    )
    pre = base.shape[1]
    base = base.merge(records_clean, on=["team", "season"], how="left")
    matched = base["team_wins"].notna().sum() if "team_wins" in base.columns else 0
    print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")


# ── 6. COACHING CONTINUITY ────────────────────────────────────────────────────

section("6/10  Coaching continuity (HC name, tenure, change flag)")
path = os.path.join(EXT, "coach_season_records.csv")
if file_exists(path):
    coach_s = pd.read_csv(path, low_memory=False)
    coach_s["season"] = pd.to_numeric(coach_s["season"], errors="coerce")
    coach_s = coach_s[["team", "season", "coach", "win_pct"]].rename(
        columns={"coach": "hc_name", "win_pct": "hc_season_win_pct"}
    )
    # Add tenure from coaching_continuity
    cont_path = os.path.join(RES, "team_coaching_continuity.csv")
    if os.path.exists(cont_path):
        cont = pd.read_csv(cont_path, low_memory=False)
        cont["season"] = pd.to_numeric(cont["season"], errors="coerce")
        cont_keep = cont[["team", "season", "hc_change", "hc_tenure_years"]]
        coach_s = coach_s.merge(cont_keep, on=["team", "season"], how="left")
    # If multiple coaches per team/season, keep highest win_pct (full-season HC)
    coach_s = (
        coach_s.sort_values("hc_season_win_pct", ascending=False)
        .drop_duplicates(subset=["team", "season"])
    )
    pre = base.shape[1]
    base = base.merge(coach_s, on=["team", "season"], how="left")
    matched = base["hc_name"].notna().sum() if "hc_name" in base.columns else 0
    print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")


# ── 7. GAME CONDITION SPLITS (player primetime/dome/cold/turf) ────────────────

section("7/10  Player game condition splits (primetime, dome, cold, turf)")
path = os.path.join(RES, "player_game_condition_splits.csv")
if file_exists(path):
    splits = pd.read_csv(path, low_memory=False)
    splits["season"] = pd.to_numeric(splits["season"], errors="coerce")
    splits["_name_norm"] = splits["player_display_name"].apply(norm)
    drop_cols = ["player_id", "player_display_name"]
    splits = splits.drop(columns=[c for c in drop_cols if c in splits.columns])
    splits = splits.drop_duplicates(subset=["_name_norm", "season"])
    pre = base.shape[1]
    base = base.merge(splits, on=["_name_norm", "season"], how="left")
    matched = base["primetime_split"].notna().sum() if "primetime_split" in base.columns else 0
    print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")


# ── 8. RELATIVE ATHLETICISM SCORE ────────────────────────────────────────────

# Deduplicate any columns that snuck in as duplicates from prior merges
base = base.loc[:, ~base.columns.duplicated()]

section("8/10  Relative Athleticism Score (RAS) from combine")
path = os.path.join(RES, "combine_athletic_scores.csv")
if file_exists(path):
    ras = pd.read_csv(path, low_memory=False)
    ras["_name_norm"] = ras["player_name"].apply(norm)
    ras_keep = [c for c in ras.columns
                if c not in ["player_name", "pos", "school", "season",
                             "draft_ovr", "_name_norm"]]
    ras_clean = ras[["_name_norm"] + ras_keep].drop_duplicates("_name_norm")
    pre = base.shape[1]
    base = base.merge(ras_clean, on="_name_norm", how="left")
    matched = base["ras_score"].notna().sum() if "ras_score" in base.columns else 0
    print(f"  Matched: {matched:,} players, added {base.shape[1]-pre} cols")


# ── 9. RELATIVE AGE EFFECT ───────────────────────────────────────────────────

section("9/10  Relative Age Effect (birth month / quarter)")
path = os.path.join(RES, "player_birth_rae_flags.csv")
if file_exists(path):
    rae = pd.read_csv(path, low_memory=False)
    # Join via gsis_id (player_id) from players_ref
    rae["_name_norm"] = rae["display_name"].apply(norm)
    rae_keep = ["birth_month", "birth_quarter", "rae_quarter"]
    rae_clean = rae[["_name_norm"] + rae_keep].drop_duplicates("_name_norm")
    pre = base.shape[1]
    base = base.merge(rae_clean, on="_name_norm", how="left")
    matched = base["birth_month"].notna().sum() if "birth_month" in base.columns else 0
    print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")


# ── 10. WIN TOTALS / PRESEASON O/U ────────────────────────────────────────────

section("10/10  Preseason win total O/U by team/season")
path = os.path.join(EXT, "historical_win_totals.csv")
if file_exists(path):
    wt = pd.read_csv(path, low_memory=False)
    # import_win_totals actually returns game-level money lines (not preseason O/U)
    # Instead aggregate spread_line from schedules to get team-season implied quality
    print("  [NOTE] import_win_totals = game money lines. Computing season spread avg.")
    sched_path = os.path.join(NV, "schedules.csv")
    if os.path.exists(sched_path):
        sched_wt = pd.read_csv(sched_path, low_memory=False)
        sched_wt["season"] = pd.to_numeric(sched_wt["season"], errors="coerce")
        sched_wt["spread_line"] = pd.to_numeric(sched_wt["spread_line"], errors="coerce")
        # Home spread is negative when home team is favorite
        # Flip for away team so negative = favorite for both
        home_spread = sched_wt[["season", "home_team", "spread_line"]].copy()
        home_spread.columns = ["season", "team", "spread_line"]
        away_spread = sched_wt[["season", "away_team", "spread_line"]].copy()
        away_spread["spread_line"] = -sched_wt["spread_line"]
        away_spread.columns = ["season", "team", "spread_line"]
        all_spreads = pd.concat([home_spread, away_spread])
        team_spread = all_spreads.groupby(["team", "season"]).agg(
            avg_spread_line=("spread_line", "mean"),
        ).reset_index()
        pre = base.shape[1]
        base = base.merge(team_spread, on=["team", "season"], how="left")
        matched = base["avg_spread_line"].notna().sum() if "avg_spread_line" in base.columns else 0
        print(f"  Matched: {matched:,} rows (avg game spread = team quality proxy)")


# ── BONUS: CONTRACT YEAR FLAG ─────────────────────────────────────────────────

section("BONUS  Contract year flag (is player in last year of deal?)")
path = os.path.join(RES, "contract_year_flags.csv")
if file_exists(path):
    cy = pd.read_csv(path, low_memory=False)
    cy["_name_norm"] = cy["player"].apply(norm)
    cy["season"] = pd.to_numeric(cy["season"], errors="coerce")
    cy_clean = cy[["_name_norm", "season", "is_contract_year", "contract_year_num",
                   "contract_total_years"]].drop_duplicates(subset=["_name_norm", "season"])
    pre = base.shape[1]
    base = base.merge(cy_clean, on=["_name_norm", "season"], how="left")
    matched = base["is_contract_year"].notna().sum() if "is_contract_year" in base.columns else 0
    print(f"  Matched: {matched:,} rows, added {base.shape[1]-pre} cols")


# ── Save ──────────────────────────────────────────────────────────────────────

section("Saving NFL_Master_v3.csv")
if "_name_norm" in base.columns:
    base.drop(columns=["_name_norm"], inplace=True, errors="ignore")

# Drop any duplicate column names from merge side effects
base = base.loc[:, ~base.columns.duplicated()]

if base.shape[0] != base_rows:
    duped = base[base.duplicated(keep=False)]
    raise AssertionError(
        f"Row count changed {base_rows} → {base.shape[0]}! "
        f"A merge inflated rows. Sample duplicated keys:\n"
        f"{duped[['player_name', 'season', 'team']].head(10).to_string()}"
    )

base.to_csv(V3_OUT, index=False)
print(f"\n✅ Saved: {V3_OUT}")
print(f"   Shape: {base.shape[0]:,} rows × {base.shape[1]} columns")

# ── Quick column inventory ────────────────────────────────────────────────────

section("Column inventory by data source")
prefixes = {
    "PFR Pass":     [c for c in base.columns if c.startswith("pfr_pass_")],
    "PFR Rush":     [c for c in base.columns if c.startswith("pfr_rush_")],
    "PFR Rec":      [c for c in base.columns if c.startswith("pfr_rec_")],
    "ESPN QBR":     [c for c in base.columns if c.startswith("espn_qbr_")],
    "Team Records": [c for c in base.columns if c.startswith("team_")],
    "Coaching":     [c for c in base.columns if c.startswith("hc_")],
    "Splits":       [c for c in base.columns if "_split" in c],
    "RAS":          [c for c in base.columns if "ras_" in c or "zscore" in c],
    "RAE":          [c for c in base.columns if "rae" in c or "birth" in c],
    "Contract Yr":  [c for c in base.columns if "contract_year" in c],
    "Win Total":    [c for c in base.columns if "wins_ou" in c],
}
for label, cols in prefixes.items():
    print(f"  {label:15s}: {len(cols)} cols")

print(f"\n✅ NFL_Master_v3 build complete.")
