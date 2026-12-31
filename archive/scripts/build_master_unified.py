"""
Build NFL_Master_unified.csv (2012-2025)
=========================================
Combines NFL_Master_v3.csv (2012-2023) and NFL_2024_2025_extension.csv
(2024-2025) into a single analysis-ready dataset.

Steps:
  1. Normalize NGS column names between v3 and extension
  2. Add contracts (APY, guaranteed, contract length) from nflverse
  3. Add Week 1 depth chart starter flag
  4. Stack both datasets with full union of columns
  5. Save NFL_Master_unified.csv

Output: data/master/NFL_Master_unified.csv
"""

import os
import re
import warnings
import pandas as pd

warnings.filterwarnings("ignore")

BASE = os.path.join(os.path.dirname(__file__), "..")
MAST = os.path.join(BASE, "data", "master")
NV   = os.path.join(BASE, "data", "nflverse")

SUFFIX_RE = re.compile(r"\b(Jr\.?|Sr\.?|II|III|IV|V)\b\.?", re.IGNORECASE)


def norm(name):
    if pd.isna(name):
        return ""
    name = SUFFIX_RE.sub("", str(name))
    name = re.sub(r"[^a-z\s]", "", name.lower())
    return re.sub(r"\s+", " ", name).strip()


def section(title):
    print(f"\n{'='*60}\n  {title}\n{'='*60}")


# NGS column renames: extension uses avg_ prefix and full names; v3 uses short names
NGS_RENAME_EXT = {
    "ngs_pass_avg_completed_air_yards":           "ngs_pass_completed_air_yards",
    "ngs_pass_avg_time_to_throw":                 "ngs_pass_time_to_throw",
    "ngs_pass_completion_percentage_above_expectation": "ngs_pass_cpoe",
    "ngs_recv_avg_cushion":                       "ngs_recv_cushion",
    "ngs_recv_avg_intended_air_yards":            "ngs_recv_intended_air_yards",
    "ngs_recv_avg_separation":                    "ngs_recv_separation",
    "ngs_recv_avg_yac_above_expectation":         "ngs_recv_yac_above_expectation",
    "ngs_rush_avg_time_to_los":                   "ngs_rush_time_to_los",
}

# -- 1. Load both datasets ----------------------------------------------------
section("Loading v3 (2012-2023) and extension (2024-2025)")

v3 = pd.read_csv(os.path.join(MAST, "NFL_Master_v3.csv"), low_memory=False)
v3["season"] = pd.to_numeric(v3["season"], errors="coerce")
print(f"  v3:        {v3.shape[0]:,} rows x {v3.shape[1]} cols  "
      f"({int(v3['season'].min())}-{int(v3['season'].max())})")

ext = pd.read_csv(
    os.path.join(MAST, "NFL_2024_2025_extension.csv"), low_memory=False
)
ext["season"] = pd.to_numeric(ext["season"], errors="coerce")
print(f"  extension: {ext.shape[0]:,} rows x {ext.shape[1]} cols  "
      f"({int(ext['season'].min())}-{int(ext['season'].max())})")

# -- 2. Normalize NGS column names in extension --------------------------------
section("Normalizing NGS column names (extension -> v3 convention)")
ext = ext.rename(columns=NGS_RENAME_EXT)
renamed = [k for k in NGS_RENAME_EXT if k in ext.columns or NGS_RENAME_EXT[k] in ext.columns]
print(f"  Renamed {len(NGS_RENAME_EXT)} NGS columns")

# Ensure both have _name_norm for downstream joins
v3["_name_norm"] = v3["player_name"].apply(norm)
ext["_name_norm"] = ext["player_name"].apply(norm)

# -- 3. Contracts (APY, guaranteed, contract length) --------------------------
section("Contracts (APY, guaranteed, contract length)")
cont_path = os.path.join(NV, "contracts.csv")
if os.path.exists(cont_path):
    cont = pd.read_csv(cont_path, low_memory=False)
    cont["year_signed"] = pd.to_numeric(cont["year_signed"], errors="coerce")
    cont["years"] = pd.to_numeric(cont["years"], errors="coerce")
    cont["apy"] = pd.to_numeric(cont["apy"], errors="coerce")
    cont["guaranteed"] = pd.to_numeric(cont["guaranteed"], errors="coerce")
    cont["apy_cap_pct"] = pd.to_numeric(cont["apy_cap_pct"], errors="coerce")
    cont["value"] = pd.to_numeric(cont["value"], errors="coerce")

    # Expand each contract to cover all seasons it's active
    rows = []
    for _, row in cont.iterrows():
        if pd.isna(row["year_signed"]) or pd.isna(row["years"]):
            continue
        start = int(row["year_signed"])
        end = int(row["year_signed"] + row["years"] - 1)
        for season in range(start, end + 1):
            rows.append({
                "season": season,
                "gsis_id": row.get("gsis_id"),
                "_name_norm": norm(row.get("player", "")),
                "contract_apy": row["apy"],
                "contract_guaranteed": row["guaranteed"],
                "contract_apy_cap_pct": row["apy_cap_pct"],
                "contract_total_value": row["value"],
                "contract_years": row["years"],
                "contract_year_signed": row["year_signed"],
            })
    cont_exp = pd.DataFrame(rows)
    cont_exp["season"] = pd.to_numeric(cont_exp["season"], errors="coerce")

    # Where multiple contracts exist for same player-season, keep highest APY
    cont_exp = (
        cont_exp
        .sort_values("contract_apy", ascending=False)
        .drop_duplicates(subset=["_name_norm", "season"])
    )
    print(f"  Expanded contract rows: {len(cont_exp):,}")

    cont_cols = [
        "_name_norm", "season", "contract_apy", "contract_guaranteed",
        "contract_apy_cap_pct", "contract_total_value",
        "contract_years", "contract_year_signed",
    ]

    pre = v3.shape[1]
    v3 = v3.merge(cont_exp[cont_cols], on=["_name_norm", "season"], how="left")
    matched = v3["contract_apy"].notna().sum()
    print(f"  v3  contract matched: {matched:,} / {len(v3):,}, "
          f"added {v3.shape[1]-pre} cols")

    pre = ext.shape[1]
    ext = ext.merge(cont_exp[cont_cols], on=["_name_norm", "season"], how="left")
    matched = ext["contract_apy"].notna().sum()
    print(f"  ext contract matched: {matched:,} / {len(ext):,}, "
          f"added {ext.shape[1]-pre} cols")
else:
    print("  [SKIP] contracts.csv not found")

# -- 4. Depth chart Week 1 starter flag ---------------------------------------
section("Depth chart Week 1 starter flag")
dc_path = os.path.join(NV, "depth_charts.csv")
if os.path.exists(dc_path):
    dc = pd.read_csv(dc_path, low_memory=False)
    dc["season"] = pd.to_numeric(dc["season"], errors="coerce")
    dc["week"] = pd.to_numeric(dc["week"], errors="coerce")
    dc["depth_team"] = pd.to_numeric(dc["depth_team"], errors="coerce")

    # Keep Week 1 REG only
    dc_w1 = dc[
        (dc["week"] == 1) & (dc["game_type"] == "REG")
    ].copy()
    dc_w1["_name_norm"] = dc_w1["full_name"].apply(norm)
    dc_w1["is_week1_starter"] = (dc_w1["depth_team"] == 1).astype(int)

    # One row per player/season — take max depth_team==1 (starter in any position)
    dc_agg = (
        dc_w1.groupby(["_name_norm", "season"])
        .agg(
            is_week1_starter=("is_week1_starter", "max"),
            week1_depth_pos=("depth_position", "first"),
        )
        .reset_index()
    )

    pre = v3.shape[1]
    v3 = v3.merge(dc_agg, on=["_name_norm", "season"], how="left")
    print(f"  v3  depth chart matched: {v3['is_week1_starter'].notna().sum():,}, "
          f"added {v3.shape[1]-pre} cols")

    pre = ext.shape[1]
    ext = ext.merge(dc_agg, on=["_name_norm", "season"], how="left")
    print(f"  ext depth chart matched: {ext['is_week1_starter'].notna().sum():,}, "
          f"added {ext.shape[1]-pre} cols")
else:
    print("  [SKIP] depth_charts.csv not found")

# -- 5. Drop _name_norm before stacking ---------------------------------------
for df in [v3, ext]:
    if "_name_norm" in df.columns:
        df.drop(columns=["_name_norm"], inplace=True)

# -- 6. Stack v3 + extension with union of columns ----------------------------
section("Stacking v3 + extension (union of all columns)")

# Deduplicate columns within each frame first
v3 = v3.loc[:, ~v3.columns.duplicated()]
ext = ext.loc[:, ~ext.columns.duplicated()]

v3_only = set(v3.columns) - set(ext.columns)
ext_only = set(ext.columns) - set(v3.columns)
shared = set(v3.columns) & set(ext.columns)
print(f"  Shared cols:     {len(shared)}")
print(f"  v3-only cols:    {len(v3_only)}")
print(f"  ext-only cols:   {len(ext_only)}")

unified = pd.concat([v3, ext], ignore_index=True, sort=False)
unified["season"] = pd.to_numeric(unified["season"], errors="coerce")
unified = unified.sort_values(["season", "player_name"]).reset_index(drop=True)

print(f"  Unified shape: {unified.shape[0]:,} rows x {unified.shape[1]} cols")
print(f"  Seasons: {int(unified['season'].min())}-{int(unified['season'].max())}")

# -- 7. Save ------------------------------------------------------------------
section("Saving NFL_Master_unified.csv")
out_path = os.path.join(MAST, "NFL_Master_unified.csv")
unified.to_csv(out_path, index=False)
print(f"\n  Saved: {out_path}")
print(f"  Shape: {unified.shape[0]:,} rows x {unified.shape[1]} cols")

# Column coverage summary
print("\n  Column coverage by source:")
groups = {
    "Core stats":    ["fantasy_points_ppr", "passing_yards", "rushing_yards",
                      "receiving_yards"],
    "EPA":           ["passing_epa", "rushing_epa", "receiving_epa",
                      "qb_epa_per_play"],
    "NGS":           ["ngs_pass_cpoe", "ngs_recv_separation",
                      "ngs_rush_efficiency"],
    "PFR advanced":  ["pfr_pass_bad_throw_pct", "pfr_pass_pressure_pct"],
    "Salary":        ["cap_hit", "contract_apy", "contract_guaranteed"],
    "RAS/RAE":       ["ras_score", "birth_quarter"],
    "Coaching":      ["hc_name", "hc_change", "hc_tenure_years"],
    "Contract year": ["is_contract_year"],
    "Depth chart":   ["is_week1_starter"],
    "Injuries":      ["games_on_injury_report"],
    "Snaps":         ["total_snaps", "avg_snap_pct"],
    "Splits":        ["primetime_split", "dome_split"],
}
for label, cols in groups.items():
    present = [c for c in cols if c in unified.columns]
    filled = sum(unified[c].notna().sum() > 0 for c in present)
    print(f"  {label:<16}: {filled}/{len(cols)} cols have data")
