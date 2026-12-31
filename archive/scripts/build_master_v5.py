"""
Build NFL_Master_v5.csv — comprehensive all-position master dataset.
====================================================================
Spine: nflverse rosters_weekly (2012-2025, all positions, REG season)

Covers every position on a 53-man NFL roster:
  Offense:  QB, WR, HB/RB, TE, FB, T, G, C
  Defense:  CB, S, LB, ED (EDGE), DI (DT/NT)
  Special:  K, P, LS

All data joined by player_id (GSIS) + season. PFF grades joined via pff_id.

Output: data/master/NFL_Master_v5.csv
"""

import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def p(rel): return os.path.join(PROJECT_ROOT, rel)
def section(msg): print(f"\n{'='*60}\n  {msg}\n{'='*60}")
def report(label, df, join_col=None):
    if join_col and join_col in df.columns:
        filled = df[join_col].notna().sum()
        print(f"  [{label}] {filled:,} / {len(df):,} rows matched")
    else:
        print(f"  [{label}] {len(df):,} rows")


def load_pff(path, prefix, skip_cols=None):
    """Load a PFF grade file, rename all non-key cols with prefix."""
    if not os.path.exists(p(path)):
        print(f"  [SKIP] {path} not found")
        return None
    df = pd.read_csv(p(path), low_memory=False)
    df["player_id"] = pd.to_numeric(df["player_id"], errors="coerce")
    df["season"] = pd.to_numeric(df["season"], errors="coerce")
    skip = {"player_id", "season"} | (set(skip_cols) if skip_cols else set())
    rename = {c: f"{prefix}{c}" for c in df.columns if c not in skip}
    df = df.rename(columns=rename)
    df = df.drop_duplicates(["player_id", "season"])
    print(f"  Loaded {path}: {len(df):,} rows, {len(df.columns)} cols")
    return df


def join_pff(master, pff_df, prefix, label):
    """Left join PFF file onto master via pff_id + season."""
    if pff_df is None:
        return master
    before = len(master)
    pff_df = pff_df.rename(columns={"player_id": "_pff_player_id"})
    merged = pd.merge(
        master, pff_df,
        left_on=["pff_id_spine", "season"],
        right_on=["_pff_player_id", "season"],
        how="left", indicator=True
    )
    matched = (merged["_merge"] == "both").sum()
    merged = merged.drop(columns=["_merge", "_pff_player_id"], errors="ignore")
    print(f"  [{label}] matched {matched:,} / {before:,} rows")
    return merged


def normalize_position(pos):
    """Map raw roster positions to a stable modeling label without overwriting raw data."""
    if pd.isna(pos):
        return np.nan
    pos = str(pos).strip().upper()
    mapping = {
        "QB": "QB",
        "RB": "RB",
        "FB": "RB",
        "WR": "WR",
        "TE": "TE",
        "T": "OL",
        "G": "OL",
        "C": "OL",
        "OL": "OL",
        "DE": "DL",
        "DT": "DL",
        "NT": "DL",
        "DL": "DL",
        "OLB": "LB",
        "ILB": "LB",
        "MLB": "LB",
        "LB": "LB",
        "CB": "DB",
        "FS": "DB",
        "SS": "DB",
        "S": "DB",
        "DB": "DB",
        "K": "ST",
        "P": "ST",
        "LS": "ST",
        "KR": "ST",
        "PR": "ST",
    }
    return mapping.get(pos, pos)


def position_unit(pos_norm):
    """Higher-level unit grouping for branch-specific modeling."""
    if pd.isna(pos_norm):
        return np.nan
    if pos_norm in {"QB", "RB", "WR", "TE", "OL"}:
        return "offense"
    if pos_norm in {"DL", "LB", "DB"}:
        return "defense"
    if pos_norm == "ST":
        return "special_teams"
    return "other"


# ─────────────────────────────────────────────────────────────────
# 1. SPINE — rosters_weekly collapsed to player-season
# ─────────────────────────────────────────────────────────────────
section("1. Building spine from rosters_weekly (all positions, 2012-2025)")

rosters = pd.read_parquet(p("data/nflverse/rosters_weekly.parquet"))
rosters = rosters[
    (rosters["season"] >= 2012) &
    (rosters["game_type"] == "REG")
].copy()

# pff_id and pfr_id are floats in some rows — normalize
rosters["pff_id"] = pd.to_numeric(rosters["pff_id"], errors="coerce")
rosters["season"] = pd.to_numeric(rosters["season"], errors="coerce").astype(int)

# For each player-season, take the most common position and last-week team
def agg_rosters(g):
    return pd.Series({
        "player_name":  g["player_name"].dropna().iloc[0] if g["player_name"].notna().any() else np.nan,
        "position":     g["position"].mode().iloc[0] if g["position"].notna().any() else np.nan,
        "team":         g.sort_values("week")["team"].dropna().iloc[-1] if g["team"].notna().any() else np.nan,
        "pff_id":       g["pff_id"].dropna().iloc[0] if g["pff_id"].notna().any() else np.nan,
        "pfr_id":       g["pfr_id"].dropna().iloc[0] if g["pfr_id"].notna().any() else np.nan,
        "espn_id":      g["espn_id"].dropna().iloc[0] if g["espn_id"].notna().any() else np.nan,
        "birth_date":   g["birth_date"].dropna().iloc[0] if g["birth_date"].notna().any() else np.nan,
        "height":       g["height"].dropna().iloc[0] if g["height"].notna().any() else np.nan,
        "weight":       g["weight"].dropna().iloc[0] if g["weight"].notna().any() else np.nan,
        "college":      g["college"].dropna().iloc[0] if g["college"].notna().any() else np.nan,
        "entry_year":   g["entry_year"].dropna().iloc[0] if g["entry_year"].notna().any() else np.nan,
        "rookie_year":  g["rookie_year"].dropna().iloc[0] if g["rookie_year"].notna().any() else np.nan,
        "years_exp":    g["years_exp"].max() if g["years_exp"].notna().any() else np.nan,
        "age":          round(g["age"].mean(), 1) if g["age"].notna().any() else np.nan,
        "draft_club":   g["draft_club"].dropna().iloc[0] if g["draft_club"].notna().any() else np.nan,
        "draft_number": g["draft_number"].dropna().iloc[0] if g["draft_number"].notna().any() else np.nan,
        "ngs_position": g["ngs_position"].dropna().iloc[0] if g["ngs_position"].notna().any() else np.nan,
    })

print("  Aggregating rosters to player-season (this takes ~30s)...")
spine = (
    rosters.groupby(["player_id", "season"])
    .apply(agg_rosters)
    .reset_index()
)
spine = spine.rename(columns={"pff_id": "pff_id_spine"})
print(f"  Spine: {len(spine):,} rows x {len(spine.columns)} cols")
print(f"  Season range: {spine['season'].min()} - {spine['season'].max()}")
print(f"  pff_id coverage: {spine['pff_id_spine'].notna().mean()*100:.1f}%")
print(f"  Positions: {spine['position'].value_counts().to_dict()}")

# ─────────────────────────────────────────────────────────────────
# 2. OFFENSE COUNTING STATS (player_stats_seasonal)
# ─────────────────────────────────────────────────────────────────
section("2. Offense counting stats (player_stats_seasonal)")

off_stats = pd.read_csv(p("data/nflverse/player_stats_seasonal.csv"), low_memory=False)
off_stats = off_stats[off_stats["season_type"] == "REG"].copy()
off_stats = off_stats.drop(columns=["season_type"], errors="ignore")
off_stats = off_stats.drop_duplicates(["player_id", "season"])
print(f"  player_stats_seasonal: {len(off_stats):,} rows")

spine = pd.merge(spine, off_stats, on=["player_id", "season"], how="left")
matched = spine["fantasy_points_ppr"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows (expected: skill positions only)")

# ─────────────────────────────────────────────────────────────────
# 3. DEFENSE COUNTING STATS (pfr_seasonal_def)
# ─────────────────────────────────────────────────────────────────
section("3. Defense counting stats (pfr_seasonal_def)")

def_stats = pd.read_csv(p("data/nflverse/pfr_seasonal_def.csv"), low_memory=False)
def_stats = def_stats.drop_duplicates(["pfr_id", "season"])
# Rename non-key cols
def_rename = {c: f"def_{c}" for c in def_stats.columns if c not in {"pfr_id", "season"}}
def_stats = def_stats.rename(columns=def_rename)
print(f"  pfr_seasonal_def: {len(def_stats):,} rows")

spine = pd.merge(spine, def_stats, on=["pfr_id", "season"], how="left")
matched = spine["def_sk"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows (expected: defensive players)")

# ─────────────────────────────────────────────────────────────────
# 4. DEFENSIVE EPA (pbp_epa_defense)
# ─────────────────────────────────────────────────────────────────
section("4. Defensive EPA (pbp_epa_defense)")

epa_def = pd.read_csv(p("data/nflverse/pbp_epa_defense.csv"), low_memory=False)
epa_def = epa_def.drop_duplicates(["player_id", "season"])
epa_rename = {c: f"def_epa_{c}" for c in epa_def.columns
              if c not in {"player_id", "season"}}
epa_def = epa_def.rename(columns=epa_rename)
print(f"  pbp_epa_defense: {len(epa_def):,} rows")

spine = pd.merge(spine, epa_def, on=["player_id", "season"], how="left")
matched = spine["def_epa_sacks"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows")

# ─────────────────────────────────────────────────────────────────
# 5-11. PFF GRADES (all position groups)
# ─────────────────────────────────────────────────────────────────
section("5-11. PFF grades (all position groups)")

pff_files = [
    ("data/pff/offense_summary.csv",       "pff_off_",  "PFF offense summary"),
    ("data/pff/defense_summary.csv",       "pff_def_",  "PFF defense summary"),
    ("data/pff/offense_blocking.csv",      "pff_blk_",  "PFF OL blocking"),
    ("data/pff/defense_pass_rush.csv",     "pff_prsh_", "PFF pass rush"),
    ("data/pff/defense_coverage.csv",      "pff_cov_",  "PFF coverage"),
    ("data/pff/passing_summary.csv",       "pff_pass_", "PFF QB passing"),
    ("data/pff/rushing_summary.csv",       "pff_rush_", "PFF RB rushing"),
    ("data/pff/receiving_summary.csv",     "pff_recv_", "PFF receiving"),
    ("data/pff/offense_pass_blocking.csv", "pff_pblk_", "PFF OL pass blocking"),
]

for path, prefix, label in pff_files:
    pff_df = load_pff(path, prefix)
    spine = join_pff(spine, pff_df, prefix, label)
    spine = spine.copy()

# Defensive cleanup in case any merge introduced suffixed ID columns.
if "player_id" not in spine.columns and "player_id_x" in spine.columns:
    spine = spine.rename(columns={"player_id_x": "player_id"})
spine = spine.drop(columns=["player_id_y"], errors="ignore")
if "player_id" not in spine.columns:
    raise KeyError("player_id missing after PFF joins; cannot continue building v5.")

# ─────────────────────────────────────────────────────────────────
# 12. CONTRACTS (contracts_detailed → one row per player-season)
# ─────────────────────────────────────────────────────────────────
section("12. Contracts (cap hits, salary components)")

contracts = pd.read_csv(p("data/contracts/contracts_detailed.csv"), low_memory=False)
contracts = contracts[contracts["year"].astype(str) != "Total"].copy()
contracts["year"] = pd.to_numeric(contracts["year"], errors="coerce")
contracts = contracts.dropna(subset=["gsis_id", "year"])
contracts["year"] = contracts["year"].astype(int)

keep_cols = ["gsis_id", "year", "cap_number", "cap_percent", "base_salary",
             "prorated_bonus", "roster_bonus", "guaranteed_salary",
             "option_bonus", "cash_paid"]
keep_cols = [c for c in keep_cols if c in contracts.columns]
contracts = contracts[keep_cols].copy()

# MAX for cap totals (repeated across rows), SUM for components
agg = {}
for c in keep_cols:
    if c in {"gsis_id", "year"}: continue
    agg[c] = "max" if c in {"cap_number", "cap_percent"} else "sum"

contracts = contracts.groupby(["gsis_id", "year"], as_index=False).agg(agg)
otc_rename = {c: f"otc_{c}" for c in contracts.columns if c not in {"gsis_id", "year"}}
contracts = contracts.rename(columns=otc_rename)
contracts = contracts.drop_duplicates(["gsis_id", "year"])
print(f"  contracts_detailed: {len(contracts):,} player-seasons")

spine["_season_int"] = spine["season"].astype(int)
contracts["year"] = contracts["year"].astype(int)
spine = pd.merge(
    spine, contracts,
    left_on=["player_id", "_season_int"],
    right_on=["gsis_id", "year"],
    how="left"
)
spine = spine.drop(columns=["gsis_id", "year", "_season_int"], errors="ignore")
matched = spine["otc_cap_number"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows")

# ─────────────────────────────────────────────────────────────────
# 13. SNAP COUNTS (weekly → season totals/averages)
# ─────────────────────────────────────────────────────────────────
section("13. Snap counts (weekly → season)")

snaps = pd.read_parquet(p("data/nflverse/snap_counts_weekly.parquet"))
snaps = snaps[snaps["game_type"] == "REG"].copy()
snaps["season"] = pd.to_numeric(snaps["season"], errors="coerce")

snaps_agg = snaps.groupby(["pfr_player_id", "season"]).agg(
    snaps_games=("offense_snaps", "count"),
    snaps_offense_total=("offense_snaps", "sum"),
    snaps_defense_total=("defense_snaps", "sum"),
    snaps_st_total=("st_snaps", "sum"),
    snaps_offense_pct=("offense_pct", "mean"),
    snaps_defense_pct=("defense_pct", "mean"),
    snaps_st_pct=("st_pct", "mean"),
).reset_index()
print(f"  snap_counts aggregated: {len(snaps_agg):,} player-seasons")

spine = pd.merge(spine, snaps_agg,
                 left_on=["pfr_id", "season"],
                 right_on=["pfr_player_id", "season"],
                 how="left")
spine = spine.drop(columns=["pfr_player_id"], errors="ignore")
matched = spine["snaps_offense_total"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows")

# ─────────────────────────────────────────────────────────────────
# 14. INJURIES (weekly → season-level counts)
# ─────────────────────────────────────────────────────────────────
section("14. Injuries (weekly → season)")

inj = pd.read_parquet(p("data/nflverse/injuries_weekly.parquet"))
inj = inj[inj["game_type"] == "REG"].copy()
inj["season"] = pd.to_numeric(inj["season"], errors="coerce")
inj["is_dnp"] = (inj["report_status"] == "Out").astype(int)
inj["is_limited"] = (inj["report_status"] == "Questionable").astype(int)

inj_agg = inj.groupby(["gsis_id", "season"]).agg(
    inj_report_weeks=("report_status", "count"),
    inj_dnp_weeks=("is_dnp", "sum"),
    inj_limited_weeks=("is_limited", "sum"),
    inj_primary=("report_primary_injury", lambda x: x.mode().iloc[0] if x.notna().any() else np.nan),
).reset_index()
print(f"  injuries_weekly aggregated: {len(inj_agg):,} player-seasons")

spine = pd.merge(spine, inj_agg, left_on=["player_id", "season"],
                 right_on=["gsis_id", "season"], how="left")
spine = spine.drop(columns=["gsis_id"], errors="ignore")
matched = spine["inj_report_weeks"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows")

# ─────────────────────────────────────────────────────────────────
# 15. COMBINE
# ─────────────────────────────────────────────────────────────────
section("15. Combine measurables")

combine = pd.read_csv(p("data/nflverse/combine.csv"), low_memory=False)
combine_key = "player_id" if "player_id" in combine.columns else "pfr_id"
combine = combine.drop_duplicates(combine_key)
comb_keep = [c for c in combine.columns if c != combine_key]
comb_rename = {c: f"combine_{c}" for c in comb_keep
               if c not in {"season", "player_name", "pos", "team", "draft_team", "school"}}
combine = combine.rename(columns=comb_rename)
combine = combine.drop(columns=[c for c in ["season", "player_name", "pos", "team", "draft_team", "school"]
                                 if c in combine.columns], errors="ignore")
print(f"  combine: {len(combine):,} players via {combine_key}")

left_key = "player_id" if combine_key == "player_id" else "pfr_id"
spine = pd.merge(spine, combine, left_on=left_key, right_on=combine_key, how="left")
if combine_key != left_key:
    spine = spine.drop(columns=[combine_key], errors="ignore")
# combine_forty, combine_vertical, etc.
matched = spine[[c for c in spine.columns if c.startswith("combine_")]].notna().any(axis=1).sum()
print(f"  Matched {matched:,} / {len(spine):,} rows (career-level, expected ~drafted players only)")

# ─────────────────────────────────────────────────────────────────
# 16. NFL DRAFT PICKS (round, pick, draft AV)
# ─────────────────────────────────────────────────────────────────
section("16. NFL draft picks")

draft = pd.read_csv(p("data/nflverse/nfl_draft_picks.csv"), low_memory=False)
draft_keep = ["gsis_id", "season", "round", "pick", "pfr_player_name",
              "hof", "category", "side", "college", "age",
              "allpro", "probowls", "seasons_started", "w_av", "car_av", "dr_av"]
draft_keep = [c for c in draft_keep if c in draft.columns]
draft = draft[draft_keep].drop_duplicates("gsis_id")
draft_rename = {c: f"draft_{c}" for c in draft.columns if c not in {"gsis_id"}}
draft = draft.rename(columns=draft_rename)
print(f"  nfl_draft_picks: {len(draft):,} players")

spine = pd.merge(spine, draft, left_on="player_id", right_on="gsis_id", how="left")
spine = spine.drop(columns=["gsis_id"], errors="ignore")
matched = spine["draft_round"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows")

# ─────────────────────────────────────────────────────────────────
# 17. NGS (Next Gen Stats — passing, rushing, receiving)
# ─────────────────────────────────────────────────────────────────
section("17. NGS (Next Gen Stats)")

for ngs_file, ngs_prefix, id_col in [
    ("data/nflverse/ngs_passing.csv",   "ngs_pass_",  "player_gsis_id"),
    ("data/nflverse/ngs_rushing.csv",   "ngs_rush_",  "player_gsis_id"),
    ("data/nflverse/ngs_receiving.csv", "ngs_recv_",  "player_gsis_id"),
]:
    if not os.path.exists(p(ngs_file)):
        print(f"  [SKIP] {ngs_file}")
        continue
    ngs = pd.read_csv(p(ngs_file), low_memory=False)
    ngs = ngs[ngs.get("season_type", "REG") == "REG"] if "season_type" in ngs.columns else ngs
    ngs = ngs.drop_duplicates([id_col, "season"])
    ngs_rename = {c: f"{ngs_prefix}{c}" for c in ngs.columns
                  if c not in {id_col, "season"}}
    ngs = ngs.rename(columns=ngs_rename)
    spine = pd.merge(spine, ngs, left_on=["player_id", "season"],
                     right_on=[id_col, "season"], how="left")
    spine = spine.drop(columns=[id_col], errors="ignore")
    key = f"{ngs_prefix}player_display_name" if f"{ngs_prefix}player_display_name" in spine.columns else None
    print(f"  {ngs_file}: {ngs.shape[0]:,} rows joined")
    spine = spine.copy()

# ─────────────────────────────────────────────────────────────────
# 18. NCAA PFF (career-level college grades, joined on pff_id)
# ─────────────────────────────────────────────────────────────────
section("18. NCAA PFF grades (career-level college profiles)")

ncaa = pd.read_csv(p("data/pff/ncaa_passing_summary.csv"), low_memory=False)
ncaa["player_id"] = pd.to_numeric(ncaa["player_id"], errors="coerce")
ncaa["season"] = pd.to_numeric(ncaa["season"], errors="coerce")
num_cols = ncaa.select_dtypes(include="number").columns.difference(["player_id", "season"])
ncaa_agg = ncaa.groupby("player_id")[num_cols].agg(
    **{f"ncaa_pff_avg_{c}": (c, "mean") for c in num_cols},
    **{f"ncaa_pff_best_{c}": (c, "max") for c in num_cols},
).reset_index()
ncaa_agg["ncaa_pff_seasons"] = ncaa.groupby("player_id")["season"].count().values
print(f"  ncaa_passing_summary: {len(ncaa_agg):,} career profiles")

spine = pd.merge(spine, ncaa_agg,
                 left_on="pff_id_spine", right_on="player_id", how="left")
spine = spine.drop(columns=["player_id_y"], errors="ignore")
spine = spine.rename(columns={"player_id_x": "player_id"}, errors="ignore")
matched = spine["ncaa_pff_seasons"].notna().sum()
print(f"  Matched {matched:,} / {len(spine):,} rows")

# ─────────────────────────────────────────────────────────────────
# 19. POST-PROCESSING
# ─────────────────────────────────────────────────────────────────
section("19. Post-processing")

# Rename pff_id_spine back to pff_id
if "pff_id_spine" in spine.columns:
    spine = spine.rename(columns={"pff_id_spine": "pff_id"})

# Unified cap_hit_m column (millions)
# otc_cap_number is in dollars from contracts_detailed (verified: Rodgers 2020 = 21,642,000)
# Divide by 1M to get millions
if "otc_cap_number" in spine.columns:
    spine["cap_hit_m"] = spine["otc_cap_number"] / 1_000_000
    print(f"  cap_hit_m: {spine['cap_hit_m'].notna().sum():,} rows filled")

# Drop duplicate suffix columns from PFF joins
x_cols = [c for c in spine.columns if c.endswith("_x")]
for xc in x_cols:
    base = xc[:-2]
    yc = f"{base}_y"
    if yc in spine.columns:
        if base not in spine.columns:
            spine = spine.rename(columns={xc: base})
        else:
            spine = spine.drop(columns=[xc], errors="ignore")
        spine = spine.drop(columns=[yc], errors="ignore")

# Cast season
spine["season"] = pd.to_numeric(spine["season"], errors="coerce").astype("Int64")

# Preserve raw roster position and add safe normalized modeling fields.
# We do not overwrite `position` so any existing downstream logic keeps working.
spine["position_raw"] = spine["position"]
spine["position_norm"] = spine["position_raw"].apply(normalize_position)
spine["position_unit"] = spine["position_norm"].apply(position_unit)

# Final dedup (should already be unique from spine, but safety check)
before = len(spine)
spine = spine.drop_duplicates(subset=["player_id", "season"])
if len(spine) < before:
    print(f"  Dedup: {before:,} -> {len(spine):,}")

spine = spine.sort_values(["season", "player_id"]).reset_index(drop=True)

print(f"\n  Final shape: {spine.shape[0]:,} rows x {spine.shape[1]} cols")
print(f"  Duplicates: {spine.duplicated(subset=['player_id','season']).sum()}")
print(f"  Positions: {spine['position'].value_counts().to_dict()}")
print(f"  Normalized positions: {spine['position_norm'].value_counts().to_dict()}")

# ─────────────────────────────────────────────────────────────────
# 20. SAVE
# ─────────────────────────────────────────────────────────────────
section("20. Saving")

out = p("data/master/NFL_Master_v5.csv")
spine.to_csv(out, index=False)
print(f"  Saved: {out}")

col_groups = {
    "Offense stats":  [c for c in spine.columns if c in ["passing_yards","rushing_yards","receiving_yards","fantasy_points_ppr"]],
    "Defense stats":  [c for c in spine.columns if c.startswith("def_")],
    "PFF offense":    [c for c in spine.columns if c.startswith("pff_off_")],
    "PFF defense":    [c for c in spine.columns if c.startswith("pff_def_")],
    "PFF OL block":   [c for c in spine.columns if c.startswith("pff_blk_")],
    "PFF pass rush":  [c for c in spine.columns if c.startswith("pff_prsh_")],
    "PFF coverage":   [c for c in spine.columns if c.startswith("pff_cov_")],
    "PFF QB":         [c for c in spine.columns if c.startswith("pff_pass_")],
    "PFF RB":         [c for c in spine.columns if c.startswith("pff_rush_")],
    "PFF WR/TE":      [c for c in spine.columns if c.startswith("pff_recv_")],
    "Contracts":      [c for c in spine.columns if c.startswith("otc_")],
    "Snap counts":    [c for c in spine.columns if c.startswith("snaps_")],
    "Injuries":       [c for c in spine.columns if c.startswith("inj_")],
    "Combine":        [c for c in spine.columns if c.startswith("combine_")],
    "Draft":          [c for c in spine.columns if c.startswith("draft_")],
    "NGS":            [c for c in spine.columns if c.startswith("ngs_")],
    "NCAA PFF":       [c for c in spine.columns if c.startswith("ncaa_pff_")],
}
print("\n  Column counts by group:")
for label, cols in col_groups.items():
    if cols:
        filled = spine[cols].notna().any(axis=1).sum() if cols else 0
        print(f"    {label:<18}: {len(cols):>3} cols | {filled:>6,} rows with data")


if __name__ == "__main__":
    pass
