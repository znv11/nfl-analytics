"""
Pull non-traditional / advanced research signals for NFL player valuation.

Sources:
  1. Relative Age Effect (RAE) — birth date distribution vs. position/team
     (Already have birth_date in players_ref.csv — compute here)
  2. NFL Combine measurables — already in combine.csv, compute athletic scores
  3. College conference strength tier — from public Massey ratings / historical data
  4. NFL Draft capital value — already have draft_values.csv (Stuart/Johnson/Hill/OTC curves)
  5. Stadium/field conditions — roof type, surface from schedules.csv
  6. Weather splits — temp, wind, precipitation from schedules.csv
  7. Primetime performance splits — from player_stats_weekly.csv (night games)
  8. Senior Bowl participation — from combine data / roster features
  9. Coaching continuity — computed from coach_game_log.csv + rosters

Outputs to data/research/
"""

import os
import warnings
import pandas as pd

warnings.filterwarnings("ignore")

BASE = os.path.join(os.path.dirname(__file__), "..")
NV = os.path.join(BASE, "data", "nflverse")
EXT = os.path.join(BASE, "data", "external")
OUT = os.path.join(BASE, "data", "research")
os.makedirs(OUT, exist_ok=True)


def save(df, name):
    path = os.path.join(OUT, f"{name}.csv")
    df.to_csv(path, index=False)
    print(f"  ✅ {name}.csv — {len(df):,} rows x {df.shape[1]} cols")
    return df


def section(title):
    print(f"\n{'─'*60}\n  {title}\n{'─'*60}")


# ── 1. RELATIVE AGE EFFECT (RAE) ──────────────────────────────────────────────
section("1/9  Relative Age Effect — birth month distribution")

players = pd.read_csv(os.path.join(NV, "players_ref.csv"), low_memory=False)

if "birth_date" in players.columns:
    players["birth_date"] = pd.to_datetime(players["birth_date"], errors="coerce")
    players["birth_month"] = players["birth_date"].dt.month
    players["birth_quarter"] = players["birth_date"].dt.quarter

    # RAE: in youth football, cutoff is typically July 31 or Aug 1
    # Players born Sept-Dec are youngest in their cohort (age disadvantage in youth)
    # but those who make it to NFL may show resilience signal
    players["rae_quarter"] = pd.cut(
        players["birth_month"],
        bins=[0, 3, 6, 9, 12],
        labels=["Q1_Jan-Mar", "Q2_Apr-Jun", "Q3_Jul-Sep", "Q4_Oct-Dec"]
    )

    rae = players.groupby(["position", "rae_quarter"]).agg(
        player_count=("display_name", "count")
    ).reset_index()
    rae_total = rae.groupby("position")["player_count"].transform("sum")
    rae["pct_of_position"] = rae["player_count"] / rae_total

    save(rae, "rae_birth_quarter_by_position")

    # Add RAE flag to player file
    players_rae = players[["gsis_id", "display_name", "position", "birth_date",
                            "birth_month", "birth_quarter", "rae_quarter"]].copy()
    save(players_rae, "player_birth_rae_flags")
    print(f"  Players with birth_date: {players['birth_date'].notna().sum():,}")
else:
    print("  [WARN] birth_date not in players_ref.csv")

# ── 2. COMBINE ATHLETIC SCORES ────────────────────────────────────────────────
section("2/9  Combine athletic scores (relative athleticism index)")

combine = pd.read_csv(os.path.join(NV, "combine.csv"), low_memory=False)
print(f"  Combine cols: {list(combine.columns)}")

ATHLETIC_COLS = ["forty", "vertical", "broad_jump", "cone", "shuttle", "bench"]
ATHLETIC_COLS_PRESENT = [c for c in ATHLETIC_COLS if c in combine.columns]
print(f"  Available athletic cols: {ATHLETIC_COLS_PRESENT}")

if ATHLETIC_COLS_PRESENT and "pos" in combine.columns:
    # Compute position-relative z-scores for each athletic metric
    for col in ATHLETIC_COLS_PRESENT:
        combine[col] = pd.to_numeric(combine[col], errors="coerce")
        z_col = f"{col}_zscore"
        # Lower is better for 40yd, cone, shuttle; higher for vertical, broad, bench
        combine[z_col] = combine.groupby("pos")[col].transform(
            lambda x: (x - x.mean()) / x.std()
        )
        # Flip sign for time-based metrics (lower time = better athlete)
        if col in ["forty", "cone", "shuttle"]:
            combine[z_col] = -combine[z_col]

    # Overall Relative Athletic Score (RAS) — equal-weighted across available metrics
    z_cols = [f"{c}_zscore" for c in ATHLETIC_COLS_PRESENT]
    combine["ras_score"] = combine[z_cols].mean(axis=1)

    # Percentile rank within position
    combine["ras_percentile"] = combine.groupby("pos")["ras_score"].rank(pct=True)

    pick_col = "draft_ovr" if "draft_ovr" in combine.columns else "pick"
    base_cols = ["season", "player_name", "pos", "school"]
    if pick_col in combine.columns:
        base_cols.append(pick_col)
    ras_out = combine[
        base_cols + ATHLETIC_COLS_PRESENT + z_cols + ["ras_score", "ras_percentile"]
    ].drop_duplicates()
    save(ras_out, "combine_athletic_scores")
else:
    print(f"  [WARN] Could not compute RAS — missing cols or position")

# ── 3. WEATHER & FIELD CONDITION SPLITS ───────────────────────────────────────
section("3/9  Weather & field condition features from schedules")

sched_path = os.path.join(NV, "schedules.csv")
if os.path.exists(sched_path):
    sched = pd.read_csv(sched_path, low_memory=False)
    print(f"  Schedule rows: {len(sched):,}, cols: {sched.shape[1]}")

    # Weather classification
    sched["temp"] = pd.to_numeric(sched["temp"], errors="coerce")
    sched["wind"] = pd.to_numeric(sched["wind"], errors="coerce")

    # Adverse condition flags
    sched["is_cold_game"]    = sched["temp"] < 32     # below freezing
    sched["is_windy_game"]   = sched["wind"] > 15     # 15+ mph
    sched["is_outdoor"]      = sched["roof"].isin(["outdoors", "open"])
    sched["is_dome"]         = sched["roof"] == "dome"
    sched["is_grass"]        = sched["surface"].str.lower().str.contains("grass", na=False)
    sched["is_turf"]         = sched["surface"].str.lower().str.contains("turf|artificial|a_turf|fieldturf|matrixturf|astroturf|sportturf", na=False)
    sched["is_primetime"]    = sched["weekday"].isin(["Monday", "Thursday", "Sunday Night"])

    # Game number within season for scheduling fatigue
    sched["week"] = pd.to_numeric(sched["week"], errors="coerce")
    sched["is_late_season"]  = sched["week"] >= 14
    sched["is_early_season"] = sched["week"] <= 4

    # Betting market features
    sched["spread_line"]   = pd.to_numeric(sched["spread_line"], errors="coerce")
    sched["total_line"]    = pd.to_numeric(sched["total_line"], errors="coerce")
    sched["is_favorite"]   = sched["spread_line"] < 0  # home team favored

    weather_cols = [
        "game_id", "season", "week", "game_type", "gameday",
        "home_team", "away_team",
        "temp", "wind", "roof", "surface",
        "is_cold_game", "is_windy_game", "is_outdoor", "is_dome",
        "is_grass", "is_turf", "is_primetime", "is_late_season",
        "spread_line", "total_line", "away_moneyline", "home_moneyline",
        "away_coach", "home_coach", "away_qb_name", "home_qb_name",
        "home_score", "away_score", "result", "overtime",
        "away_rest", "home_rest",
        "referee", "stadium",
    ]
    available_weather = [c for c in weather_cols if c in sched.columns]
    save(sched[available_weather], "game_conditions_features")

    # Surface injury risk summary
    if "is_turf" in sched.columns:
        surface_summary = sched.groupby("surface").agg(
            games=("game_id", "count"),
            avg_total_score=("total_line", "mean"),
        ).reset_index()
        save(surface_summary, "field_surface_summary")
else:
    print("  [WARN] schedules.csv not found")

# ── 4. PRIMETIME PERFORMANCE SPLITS (player level) ───────────────────────────
section("4/9  Primetime performance splits")

weekly_path = os.path.join(NV, "player_stats_weekly.csv")
if os.path.exists(weekly_path):
    weekly = pd.read_csv(weekly_path, low_memory=False)
    weekly["season"] = pd.to_numeric(weekly["season"], errors="coerce")
    weekly["week"]   = pd.to_numeric(weekly["week"], errors="coerce")
    weekly["fantasy_points_ppr"] = pd.to_numeric(weekly["fantasy_points_ppr"], errors="coerce")

    # Join with schedule to get game conditions
    # Weekly stats don't have game_id — build team+season+week lookup from schedules
    if os.path.exists(sched_path):
        condition_cols = ["is_primetime", "is_cold_game", "is_windy_game",
                          "is_outdoor", "is_dome", "is_turf", "is_grass",
                          "spread_line", "total_line"]
        # Expand schedule to one row per team (home + away)
        sched["season"] = pd.to_numeric(sched["season"], errors="coerce")
        sched["week"]   = pd.to_numeric(sched["week"], errors="coerce")
        home_sched = sched[["season", "week", "home_team"] + condition_cols].rename(
            columns={"home_team": "team"}
        )
        away_sched = sched[["season", "week", "away_team"] + condition_cols].rename(
            columns={"away_team": "team"}
        )
        sched_long = pd.concat([home_sched, away_sched], ignore_index=True)
        weekly_merged = weekly.merge(
            sched_long,
            left_on=["season", "week", "recent_team"],
            right_on=["season", "week", "team"],
            how="left"
        )

        reg_weekly = weekly_merged[weekly_merged["season_type"] == "REG"].copy()

        # Primetime splits per player/season
        def split_agg(group_col, flag_name):
            agg = reg_weekly.groupby(
                ["player_id", "player_display_name", "season", group_col]
            ).agg(
                games=("week", "count"),
                avg_fpts=("fantasy_points_ppr", "mean"),
                total_fpts=("fantasy_points_ppr", "sum"),
            ).reset_index()
            return agg

        prime_splits = split_agg("is_primetime", "primetime")
        dome_splits  = split_agg("is_dome", "dome")
        cold_splits  = split_agg("is_cold_game", "cold")
        turf_splits  = split_agg("is_turf", "turf")

        # Pivot to wide: avg_fpts in primetime vs not
        def pivot_splits(df, flag_col, label):
            piv = df.pivot_table(
                index=["player_id", "player_display_name", "season"],
                columns=flag_col,
                values="avg_fpts",
                aggfunc="mean",
            ).reset_index()
            piv.columns.name = None
            col_map = {False: f"{label}_avg_normal", True: f"{label}_avg_flag"}
            piv = piv.rename(columns={k: v for k, v in col_map.items() if k in piv.columns})
            piv[f"{label}_split"] = piv.get(f"{label}_avg_flag", float("nan")) - piv.get(f"{label}_avg_normal", float("nan"))
            return piv

        prime_piv = pivot_splits(prime_splits, "is_primetime", "primetime")
        dome_piv  = pivot_splits(dome_splits,  "is_dome",      "dome")
        cold_piv  = pivot_splits(cold_splits,  "is_cold_game", "cold")
        turf_piv  = pivot_splits(turf_splits,  "is_turf",      "turf")

        # Merge all splits
        player_splits = prime_piv
        for piv in [dome_piv, cold_piv, turf_piv]:
            player_splits = player_splits.merge(
                piv, on=["player_id", "player_display_name", "season"], how="outer"
            )
        save(player_splits, "player_game_condition_splits")
else:
    print("  [WARN] player_stats_weekly.csv not found")

# ── 5. COACHING CONTINUITY SCORE ──────────────────────────────────────────────
section("5/9  Coaching continuity & turnover effects")

# Use schedules.csv directly for full historical range (1999-2025)
# coach_game_log.csv only covers 2012-2025; schedules has away_coach/home_coach back to 1999
sched_coach_path = os.path.join(NV, "schedules.csv")
if os.path.exists(sched_coach_path):
    sched_c = pd.read_csv(sched_coach_path, low_memory=False)
    sched_c["season"] = pd.to_numeric(sched_c["season"], errors="coerce")
    reg_c = sched_c[sched_c["game_type"] == "REG"].copy()

    # Expand to one row per team per game
    home_c = reg_c[["season", "home_team", "home_coach"]].rename(
        columns={"home_team": "team", "home_coach": "coach"})
    away_c = reg_c[["season", "away_team", "away_coach"]].rename(
        columns={"away_team": "team", "away_coach": "coach"})
    coach_long = pd.concat([home_c, away_c]).dropna(subset=["coach"])

    # One coach per team/season (mode = most games coached)
    coach_by_season = (
        coach_long.groupby(["team", "season"])["coach"]
        .agg(lambda x: x.mode().iloc[0] if len(x) > 0 else None)
        .reset_index()
        .sort_values(["team", "season"])
    )

    # Flag coach change from prior season
    coach_by_season["prev_coach"] = coach_by_season.groupby("team")["coach"].shift(1)
    coach_by_season["hc_change"] = (
        (coach_by_season["coach"] != coach_by_season["prev_coach"])
        & coach_by_season["prev_coach"].notna()
    ).astype(int)

    # Years under same HC
    def count_tenure(group):
        tenure = 0
        tenures = []
        for change in group["hc_change"]:
            if change:
                tenure = 0
            tenure += 1
            tenures.append(tenure)
        group["hc_tenure_years"] = tenures
        return group

    coach_by_season = coach_by_season.groupby("team", group_keys=False).apply(count_tenure)
    save(coach_by_season, "team_coaching_continuity")

    # Turnovers by season (how many teams changed HCs)
    turnover_by_season = coach_by_season.groupby("season").agg(
        total_teams=("team", "count"),
        hc_changes=("hc_change", "sum"),
    ).reset_index()
    turnover_by_season["hc_change_rate"] = turnover_by_season["hc_changes"] / turnover_by_season["total_teams"]
    save(turnover_by_season, "league_coaching_turnover")
else:
    print("  [WARN] schedules.csv not found — run pull_historical_extension.py first")

# ── 6. DRAFT CAPITAL EFFICIENCY TABLE ────────────────────────────────────────
section("6/9  Draft capital curves (Stuart/Johnson/Hill/OTC)")

dv_path = os.path.join(NV, "draft_values.csv")
if os.path.exists(dv_path):
    dv = pd.read_csv(dv_path)
    print(f"  Draft value cols: {list(dv.columns)}")
    print(f"  Draft value picks: {len(dv)}")
    # Merge with draft picks
    draft = pd.read_csv(os.path.join(NV, "draft_picks.csv"), low_memory=False)
    draft["pick"] = pd.to_numeric(draft["pick"], errors="coerce")
    dv["pick"]   = pd.to_numeric(dv["pick"], errors="coerce")
    draft_with_value = draft.merge(dv, on="pick", how="left")
    save(draft_with_value, "draft_picks_with_capital_value")
else:
    print("  [WARN] draft_values.csv not found")

# ── 7. SNAP SHARE TRAJECTORIES (aging curves by position) ────────────────────
section("7/9  Snap share aging trajectories by position")

snap_path = os.path.join(NV, "snap_counts.csv")
roster_path = os.path.join(NV, "rosters.csv")

if os.path.exists(snap_path) and os.path.exists(roster_path):
    snaps = pd.read_csv(snap_path, low_memory=False)
    rosters = pd.read_csv(roster_path, low_memory=False)

    # Get age from rosters — use player_id (gsis) and pfr_id for joining
    roster_age = rosters[["season", "player_id", "pfr_id", "position",
                           "player_name", "age"]].copy()
    roster_age = roster_age.dropna(subset=["player_id"]).drop_duplicates(
        subset=["season", "player_id"]
    )
    roster_age["age"] = pd.to_numeric(roster_age["age"], errors="coerce")

    snaps["season"] = pd.to_numeric(snaps["season"], errors="coerce")
    snaps["offense_pct"] = pd.to_numeric(snaps["offense_pct"], errors="coerce")
    snaps["defense_pct"] = pd.to_numeric(snaps["defense_pct"], errors="coerce")

    # Season-level snap averages (snap_counts uses pfr_player_id)
    snap_id_col = "pfr_player_id" if "pfr_player_id" in snaps.columns else "player_id"
    snap_season = snaps[snaps["game_type"] == "REG"].groupby(
        ["season", snap_id_col]
    ).agg(
        avg_off_snap_pct=("offense_pct", "mean"),
        avg_def_snap_pct=("defense_pct", "mean"),
        total_games=("week", "count"),
    ).reset_index()

    # Join via pfr_id from rosters
    snap_by_age = snap_season.merge(
        roster_age[["season", "pfr_id", "position", "player_name", "age"]],
        left_on=["season", snap_id_col],
        right_on=["season", "pfr_id"],
        how="left"
    )

    # Aging curves: avg snap pct by position × age
    aging_curves = snap_by_age.groupby(["position", "age"]).agg(
        n_players=("pfr_player_id", "count"),
        avg_snap_pct=("avg_off_snap_pct", "mean"),
    ).reset_index()
    aging_curves = aging_curves[aging_curves["n_players"] >= 5]  # min sample
    save(aging_curves, "snap_pct_aging_curves")
else:
    print("  [WARN] snap_counts.csv or rosters.csv not found")

# ── 8. CONFERENCE STRENGTH TIERS (college background) ────────────────────────
section("8/9  College conference strength classification")

# Tier the college conferences based on historical NFL draft production
# Sources: PFR draft data analysis, ESPN talent composite
CONF_TIERS = {
    # Tier 1 — Power conferences with consistently elite NFL talent
    "SEC":  1, "Big Ten": 1, "ACC": 1, "Pac-12": 1, "Pac-10": 1,
    "Big 12": 1, "Big-12": 1, "Pac-8": 1, "Big Eight": 1,
    # Tier 2 — Good production, slightly less talent density
    "Mountain West": 2, "American Athletic": 2, "Conference USA": 2,
    "Sun Belt": 2, "MAC": 2, "WAC": 2, "Big West": 2,
    # Tier 3 — FCS and lower divisions
    "Missouri Valley": 3, "Big Sky": 3, "Southern": 3, "Southland": 3,
    "MEAC": 3, "SWAC": 3, "Ivy League": 3, "Patriot": 3, "OVC": 3,
    "CAA": 3, "Big South": 3, "NEC": 3, "Pioneer": 3,
}

draft = pd.read_csv(os.path.join(NV, "draft_picks.csv"), low_memory=False)
if "college_conference" in draft.columns:
    draft["conference_tier"] = draft["college_conference"].map(CONF_TIERS).fillna(2)
    conf_production = draft.groupby(["college_conference", "conference_tier"]).agg(
        players_drafted=("pfr_player_name", "count"),
        avg_pick=("pick", "mean"),
        avg_car_av=("car_av", "mean"),
        avg_w_av=("w_av", "mean"),
    ).reset_index().sort_values("avg_w_av", ascending=False)
    save(conf_production, "college_conference_nfl_production")
elif "college" in draft.columns:
    # Map from school to conference is harder; just save school production
    school_production = draft.groupby("college").agg(
        players_drafted=("pfr_player_name", "count"),
        avg_pick=("pick", "mean"),
        avg_car_av=("car_av", "mean") if "car_av" in draft.columns else ("pick", "mean"),
    ).reset_index().sort_values("players_drafted", ascending=False)
    save(school_production, "college_school_nfl_production")
else:
    print(f"  [WARN] No college/conference col found. Draft cols: {list(draft.columns[:15])}")

# ── 9. CONTRACT YEAR PERFORMANCE EFFECT ───────────────────────────────────────
section("9/9  Contract year performance effect analysis")

# Players in the last year of their contract tend to over-perform (incentive effect)
# Requires: contracts.csv (already in nflverse) + player_stats_seasonal.csv

contracts_path = os.path.join(NV, "contracts.csv")
seasonal_path  = os.path.join(NV, "player_stats_seasonal.csv")

if os.path.exists(contracts_path) and os.path.exists(seasonal_path):
    contracts = pd.read_csv(contracts_path, low_memory=False)
    seasonal  = pd.read_csv(seasonal_path, low_memory=False)

    contracts["year_signed"] = pd.to_numeric(contracts["year_signed"], errors="coerce")
    contracts["years"]       = pd.to_numeric(contracts["years"], errors="coerce")

    # For each contract, compute contract_end_season
    contracts["contract_end"] = contracts["year_signed"] + contracts["years"] - 1

    # Mark if player was in contract year (last year of deal)
    # Expand to one row per season
    rows = []
    for _, row in contracts.iterrows():
        if pd.isna(row["year_signed"]) or pd.isna(row["years"]):
            continue
        start = int(row["year_signed"])
        end   = int(row["contract_end"])
        for s in range(start, end + 1):
            rows.append({
                "player": row["player"],
                "season": s,
                "contract_year_num": s - start + 1,  # 1 = first year, etc.
                "contract_total_years": int(row["years"]),
                "is_contract_year": s == end,
                "apy": row["apy"] if "apy" in row else None,
            })

    contract_seasons = pd.DataFrame(rows)
    contract_seasons["is_contract_year"] = contract_seasons["is_contract_year"].astype(int)

    save(contract_seasons, "contract_year_flags")

    # Seasonal stats only have player_id — build name→id lookup from weekly stats
    seasonal["season"] = pd.to_numeric(seasonal["season"], errors="coerce")
    seasonal["fantasy_points_ppr"] = pd.to_numeric(
        seasonal["fantasy_points_ppr"], errors="coerce"
    )

    weekly_path2 = os.path.join(NV, "player_stats_weekly.csv")
    if os.path.exists(weekly_path2):
        id_map = (
            pd.read_csv(weekly_path2, usecols=["player_id", "player_display_name"],
                        low_memory=False)
            .drop_duplicates("player_id")
        )
        seasonal = seasonal.merge(id_map, on="player_id", how="left")

    if "player_display_name" in seasonal.columns:
        merge_key_left = "player_display_name"
    else:
        merge_key_left = "player_id"

    merged = seasonal.merge(
        contract_seasons,
        left_on=[merge_key_left, "season"],
        right_on=["player", "season"],
        how="inner"
    )

    if len(merged) > 0:
        effect = merged.groupby("is_contract_year").agg(
            n_seasons=("fantasy_points_ppr", "count"),
            avg_fpts_ppr=("fantasy_points_ppr", "mean"),
        ).reset_index()
        effect["is_contract_year"] = effect["is_contract_year"].map(
            {0: "Non-contract year", 1: "Contract year (last)"}
        )
        print(f"\n  Contract Year Performance Effect:")
        print(f"  {effect.to_string(index=False)}")
        stat_cols = ["player", "season", "is_contract_year", "contract_year_num",
                     "contract_total_years", "fantasy_points_ppr"]
        for c in ["passing_yards", "rushing_yards", "receiving_yards"]:
            if c in merged.columns:
                stat_cols.append(c)
        save(merged[stat_cols], "contract_year_performance")
else:
    print("  [WARN] Missing contracts.csv or player_stats_seasonal.csv")

print(f"\n✅ All research signals computed. Files in {OUT}")
print(f"   Files: {sorted(os.listdir(OUT))}")
