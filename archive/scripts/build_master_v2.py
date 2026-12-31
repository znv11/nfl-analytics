"""
NFL Master Dataset v2 Builder
==============================
Integrates nflverse data into NFL_Final_Merged_with_salary.csv to produce
NFL_Master_v2.csv — the complete foundation for all model building.

New columns added:
  Playoff stats:     playoff_games, playoff_fantasy_pts, playoff_rush_yds,
                     playoff_rec_yds, playoff_pass_yds, playoff_tds
  Contract detail:   guaranteed_m, apy_m, apy_cap_pct, contract_years,
                     guaranteed_pct (guaranteed / total value)
  NGS (context-adj): cpoe, aggressiveness, avg_time_to_throw (QBs)
                     avg_separation, avg_yac_above_exp (WRs/TEs)
                     ryoe_per_att, pct_vs_8_in_box (RBs)
  Injury history:    games_on_injury_report, injury_out_games,
                     primary_injury_type (most common)
  Snap counts:       actual_snap_pct (season avg), total_snaps
  Draft AV:          career_av (Approximate Value from PFR)
"""

import os
import re
import warnings
import pandas as pd

warnings.filterwarnings("ignore")

# ── Paths ─────────────────────────────────────────────────────────────────────

BASE = os.path.join(os.path.dirname(__file__), "..")
MASTER_IN  = os.path.join(BASE, "data", "master", "NFL_Final_Merged_with_salary.csv")
MASTER_OUT = os.path.join(BASE, "data", "master", "NFL_Master_v2.csv")
NV = os.path.join(BASE, "data", "nflverse")

SUFFIX_RE = re.compile(r"\b(Jr\.?|Sr\.?|II|III|IV|V)\b\.?", re.IGNORECASE)


def norm(name):
    """Normalize player name for fuzzy joining."""
    if pd.isna(name):
        return ""
    name = SUFFIX_RE.sub("", str(name))
    name = re.sub(r"[^a-z\s]", "", name.lower())
    return re.sub(r"\s+", " ", name).strip()


def section(title):
    print(f"\n{'─'*60}")
    print(f"  {title}")
    print(f"{'─'*60}")


# ── Load base ─────────────────────────────────────────────────────────────────

section("Loading base dataset")
base = pd.read_csv(MASTER_IN, low_memory=False)
base["season"] = pd.to_numeric(base["season"], errors="coerce")
base["_name_norm"] = base["player_name"].apply(norm)
print(f"  Base: {base.shape[0]:,} rows × {base.shape[1]} cols")
print(f"  Seasons: {int(base['season'].min())}–{int(base['season'].max())}")

# ── 1. PLAYOFF STATS ──────────────────────────────────────────────────────────

section("1/6  Playoff stats")
weekly = pd.read_csv(os.path.join(NV, "player_stats_weekly.csv"), low_memory=False)
post = weekly[weekly["season_type"] == "POST"].copy()
post["season"] = pd.to_numeric(post["season"], errors="coerce")
post["_name_norm"] = post["player_display_name"].apply(norm)

playoff_agg = post.groupby(["_name_norm", "season"]).agg(
    playoff_games        = ("week", "count"),
    playoff_fantasy_pts  = ("fantasy_points_ppr", "sum"),
    playoff_pass_yds     = ("passing_yards", "sum"),
    playoff_rush_yds     = ("rushing_yards", "sum"),
    playoff_rec_yds      = ("receiving_yards", "sum"),
    playoff_pass_tds     = ("passing_tds", "sum"),
    playoff_rush_tds     = ("rushing_tds", "sum"),
    playoff_rec_tds      = ("receiving_tds", "sum"),
).reset_index()

pre = base.shape[0]
base = base.merge(playoff_agg, on=["_name_norm", "season"], how="left")
matched = base["playoff_games"].notna().sum()
print(f"  Playoff rows matched: {matched:,} / {pre:,}")
print(f"  Sample — Brady 2018 playoffs:")
sample = base[
    base["player_name"].str.contains("Brady", na=False) &
    (base["season"] == 2018)
][["player_name", "season", "playoff_games", "playoff_fantasy_pts"]].drop_duplicates()
print(f"  {sample.to_string(index=False)}")

# ── 2. CONTRACT DETAIL ────────────────────────────────────────────────────────

section("2/6  Contract structure (OTC)")
contracts = pd.read_csv(os.path.join(NV, "contracts.csv"), low_memory=False)
contracts["_name_norm"] = contracts["player"].apply(norm)
contracts["year_signed"] = pd.to_numeric(contracts["year_signed"], errors="coerce")
contracts["value"] = pd.to_numeric(contracts["value"], errors="coerce")
contracts["guaranteed"] = pd.to_numeric(contracts["guaranteed"], errors="coerce")
contracts["apy"] = pd.to_numeric(contracts["apy"], errors="coerce")
contracts["apy_cap_pct"] = pd.to_numeric(contracts["apy_cap_pct"], errors="coerce")
contracts["years"] = pd.to_numeric(contracts["years"], errors="coerce")
contracts["guaranteed_pct"] = (
    contracts["guaranteed"] / contracts["value"]
).clip(0, 1)

# For each player keep the contract active during each season:
# a contract signed in year Y covers seasons Y through Y+years-1
# Expand contract rows to one row per season they cover
rows = []
for _, row in contracts.iterrows():
    if pd.isna(row["year_signed"]) or pd.isna(row["years"]):
        continue
    start = int(row["year_signed"])
    end   = int(row["year_signed"] + max(row["years"], 1))
    for s in range(start, end + 1):
        rows.append({
            "_name_norm":      row["_name_norm"],
            "season":          s,
            "guaranteed_m":    row["guaranteed"],
            "apy_m":           row["apy"],
            "apy_cap_pct":     row["apy_cap_pct"],
            "contract_years":  row["years"],
            "guaranteed_pct":  row["guaranteed_pct"],
        })

contract_seasons = pd.DataFrame(rows)
# Deduplicate: if multiple contracts cover same player/season, keep the one
# with the highest APY (most recent re-signing)
contract_seasons = (
    contract_seasons
    .sort_values("apy_m", ascending=False)
    .drop_duplicates(subset=["_name_norm", "season"])
)

base = base.merge(contract_seasons, on=["_name_norm", "season"], how="left")
matched = base["apy_m"].notna().sum()
print(f"  Contract rows matched: {matched:,} / {base.shape[0]:,}")
sample = base[
    base["player_name"].str.contains("Mahomes", na=False) &
    base["season"].isin([2019, 2022])
][["player_name","season","apy_m","apy_cap_pct","guaranteed_m","contract_years","guaranteed_pct"]].drop_duplicates()
print(f"  Sample — Mahomes:\n{sample.to_string(index=False)}")

# ── 3. NGS CONTEXT-ADJUSTED METRICS ──────────────────────────────────────────

section("3/6  Next Gen Stats (context-adjusted metrics)")

# Aggregate weekly NGS to season level (REG only for consistency)
def load_ngs_season(filename, stat_type, agg_cols):
    path = os.path.join(NV, filename)
    df = pd.read_csv(path, low_memory=False)
    df = df[df["season_type"] == "REG"]
    df["season"] = pd.to_numeric(df["season"], errors="coerce")
    df["_name_norm"] = df["player_display_name"].apply(norm)
    for col in agg_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    season_agg = df.groupby(["_name_norm", "season"])[agg_cols].mean().reset_index()
    season_agg.columns = (
        ["_name_norm", "season"] +
        [f"ngs_{stat_type}_{c.replace('avg_','').replace('completion_percentage_above_expectation','cpoe')}"
         for c in agg_cols]
    )
    return season_agg

# QBs
ngs_pass = load_ngs_season("ngs_passing.csv", "pass", [
    "avg_time_to_throw",
    "aggressiveness",
    "completion_percentage_above_expectation",
    "avg_completed_air_yards",
])

# WRs / TEs
ngs_recv = load_ngs_season("ngs_receiving.csv", "recv", [
    "avg_separation",
    "avg_cushion",
    "avg_yac_above_expectation",
    "avg_intended_air_yards",
])

# RBs
ngs_rush = load_ngs_season("ngs_rushing.csv", "rush", [
    "efficiency",
    "percent_attempts_gte_eight_defenders",
    "avg_time_to_los",
    "rush_yards_over_expected_per_att",
])

for ngs_df, label in [(ngs_pass, "passing"), (ngs_recv, "receiving"), (ngs_rush, "rushing")]:
    base = base.merge(ngs_df, on=["_name_norm", "season"], how="left")
    matched = base[ngs_df.columns[2]].notna().sum()
    print(f"  NGS {label} matched: {matched:,} rows")

# ── 4. INJURY HISTORY ─────────────────────────────────────────────────────────

section("4/6  Injury history")
inj = pd.read_csv(os.path.join(NV, "injuries.csv"), low_memory=False)
inj["season"] = pd.to_numeric(inj["season"], errors="coerce")
inj["_name_norm"] = inj["full_name"].apply(norm)

# Count appearances on injury report and games ruled Out
inj["is_out"] = inj["report_status"].str.upper().str.strip() == "OUT"

inj_agg = inj.groupby(["_name_norm", "season"]).agg(
    games_on_injury_report = ("week", "count"),
    injury_out_games       = ("is_out", "sum"),
).reset_index()

# Most common injury type per player/season
inj_type = (
    inj[inj["report_primary_injury"].notna()]
    .groupby(["_name_norm", "season"])["report_primary_injury"]
    .agg(lambda x: x.mode().iloc[0] if len(x) > 0 else None)
    .reset_index()
    .rename(columns={"report_primary_injury": "primary_injury_type"})
)

inj_agg = inj_agg.merge(inj_type, on=["_name_norm", "season"], how="left")

base = base.merge(inj_agg, on=["_name_norm", "season"], how="left")
matched = base["games_on_injury_report"].notna().sum()
print(f"  Injury rows matched: {matched:,} / {base.shape[0]:,}")
print(f"  Injury types found: {inj['report_primary_injury'].nunique()} unique")

# ── 5. SNAP COUNTS ────────────────────────────────────────────────────────────

section("5/6  Snap counts")
snaps = pd.read_csv(os.path.join(NV, "snap_counts.csv"), low_memory=False)
snaps["season"] = pd.to_numeric(snaps["season"], errors="coerce")
snaps["_name_norm"] = snaps["player"].apply(norm)
snaps["offense_snaps"] = pd.to_numeric(snaps["offense_snaps"], errors="coerce")
snaps["offense_pct"]   = pd.to_numeric(snaps["offense_pct"], errors="coerce")

# Regular season only
snaps = snaps[snaps["game_type"] == "REG"]

snap_agg = snaps.groupby(["_name_norm", "season"]).agg(
    total_snaps    = ("offense_snaps", "sum"),
    avg_snap_pct   = ("offense_pct", "mean"),
).reset_index()

base = base.merge(snap_agg, on=["_name_norm", "season"], how="left")
matched = base["total_snaps"].notna().sum()
print(f"  Snap count rows matched: {matched:,} / {base.shape[0]:,}")

# ── 6. DRAFT AV (Approximate Value) ──────────────────────────────────────────

section("6/6  Draft Approximate Value (PFR)")
draft = pd.read_csv(os.path.join(NV, "draft_picks.csv"), low_memory=False)
draft["_name_norm"] = draft["pfr_player_name"].apply(norm)
draft["car_av"] = pd.to_numeric(draft["car_av"], errors="coerce")
draft["age"] = pd.to_numeric(draft["age"], errors="coerce")

draft_clean = (
    draft[["_name_norm", "season", "round", "pick", "car_av", "age", "college"]]
    .rename(columns={
        "season": "draft_season",
        "round":  "pfr_draft_round",
        "pick":   "pfr_draft_pick",
        "car_av": "career_av",
        "age":    "draft_age",
        "college": "pfr_college",
    })
    .drop_duplicates(subset=["_name_norm"])
)

base = base.merge(draft_clean, on="_name_norm", how="left")
matched = base["career_av"].notna().sum()
print(f"  Draft AV matched: {matched:,} / {base.shape[0]:,}")

# ── Compute contract year (how many seasons into their deal) ──────────────────

section("Computing contract year column")
# Estimate contract year = season - draft_year (0-indexed rookie deal proxy)
base["est_contract_year"] = (
    base["season"] - base.get("draft_season", base.get("draft_year", pd.Series(dtype=float)))
).clip(lower=0)

# ── Clean up and save ─────────────────────────────────────────────────────────

section("Saving NFL_Master_v2.csv")
base.drop(columns=["_name_norm"], inplace=True, errors="ignore")
base.to_csv(MASTER_OUT, index=False)

print(f"\n✅ Saved: {MASTER_OUT}")
print(f"   Shape:   {base.shape[0]:,} rows × {base.shape[1]} columns")
print(f"   New cols: {base.shape[1] - 299} added vs v1")

# ── Quick validation ──────────────────────────────────────────────────────────

section("Validation — new columns sample")
new_cols = [
    "player_name", "season", "team",
    "playoff_games", "playoff_fantasy_pts",
    "apy_m", "apy_cap_pct", "guaranteed_pct",
    "ngs_pass_avg_time_to_throw", "ngs_pass_cpoe",
    "ngs_recv_avg_separation", "ngs_recv_avg_yac_above_expectation",
    "ngs_rush_rush_yards_over_expected_per_att",
    "games_on_injury_report", "injury_out_games", "primary_injury_type",
    "total_snaps", "avg_snap_pct",
    "career_av", "est_contract_year",
]
available = [c for c in new_cols if c in base.columns]
sample = (
    base[available]
    .dropna(subset=["apy_m", "ngs_pass_cpoe"])
    .sort_values("apy_m", ascending=False)
    .drop_duplicates(subset=["player_name", "season"])
    .head(10)
)
print(sample.to_string(index=False))

print(f"\n✅ Build complete. NFL_Master_v2 is ready.")
