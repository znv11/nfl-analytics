"""
EDA: Player Value Scoring & Championship Thesis Validation
==========================================================
Core metric: value_score = fantasy_points_ppr / (cap_hit / 1_000_000)
             i.e. PPR fantasy points per $1M of cap space

Steps:
  1. Load NFL_Final_Merged_with_salary.csv
  2. Compute value_score by player/season
  3. Validate championship thesis:
     - Do Super Bowl winners have higher avg value_score than league average?
     - Which positions drive the most value on champ rosters?
  4. Flag undervalued players (high value_score relative to position peers)
  5. Save outputs to data/eda/
"""

import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

# ── Paths ─────────────────────────────────────────────────────────────────────

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "master", "NFL_Final_Merged_with_salary.csv")
EDA_DIR   = os.path.join(os.path.dirname(__file__), "..", "data", "eda")
os.makedirs(EDA_DIR, exist_ok=True)

# ── Super Bowl winners 2012–2023 ──────────────────────────────────────────────
# Maps season year → winning team abbreviation in our dataset

SB_WINNERS = {
    2012: "BAL",   # Ravens beat 49ers
    2013: "SEA",   # Seahawks beat Broncos
    2014: "NE",    # Patriots beat Seahawks
    2015: "DEN",   # Broncos beat Panthers
    2016: "NE",    # Patriots beat Falcons
    2017: "PHI",   # Eagles beat Patriots
    2018: "NE",    # Patriots beat Rams
    2019: "KC",    # Chiefs beat 49ers
    2020: "TB",    # Buccaneers beat Chiefs
    2021: "LA",    # Rams beat Bengals
    2022: "KC",    # Chiefs beat Eagles
    2023: "KC",    # Chiefs beat 49ers
}

# Positions to analyze (exclude special teams / long snappers for value model)
SKILL_POSITIONS = ["QB", "RB", "WR", "TE", "T", "G", "C", "DT", "DE", "LB", "CB", "S"]

# ── Load & filter ─────────────────────────────────────────────────────────────

print("Loading data ...")
df = pd.read_csv(DATA_FILE, low_memory=False)
print(f"  {len(df):,} rows, {df.shape[1]} columns")

# Keep only rows with cap hit and fantasy points (skill position players)
val = df[
    df["cap_hit"].notna() &
    df["fantasy_points_ppr"].notna() &
    df["season"].notna() &
    (df["cap_hit"] > 0)
].copy()

val["season"] = val["season"].astype(int)
val["cap_hit_m"] = val["cap_hit"] / 1_000_000   # cap hit in $M

print(f"  {len(val):,} rows with cap hit + fantasy points")

# ── Core value metric ─────────────────────────────────────────────────────────

val["value_score"] = val["fantasy_points_ppr"] / val["cap_hit_m"]

# Winsorize at 99th percentile to handle extreme outliers (rookie minimum contracts)
p99 = val["value_score"].quantile(0.99)
val["value_score"] = val["value_score"].clip(upper=p99)

print(f"\n=== Value Score Distribution ===")
print(val["value_score"].describe().round(2))

# ── Position normalization ────────────────────────────────────────────────────
# Standardize position column (use Pos_x as primary, fall back to position_x)

val["pos"] = val["Pos_x"].fillna(val["position_x"]).str.upper().str.strip()

# Normalize common variants
pos_map = {
    "OLB": "LB", "ILB": "LB", "MLB": "LB",
    "SS": "S",   "FS": "S",
    "OT": "T",   "LT": "T",  "RT": "T",
    "OG": "G",   "LG": "G",  "RG": "G",
    "NT": "DT",
    "EDGE": "DE",
}
val["pos"] = val["pos"].replace(pos_map)

# ── Champion roster flag ──────────────────────────────────────────────────────

val["is_champ_team"] = val.apply(
    lambda r: SB_WINNERS.get(r["season"]) == r["team"], axis=1
)

champ_rows   = val[val["is_champ_team"]]
league_rows  = val[~val["is_champ_team"]]

print(f"\n=== Champion vs League Value Score ===")
print(f"  Champion teams avg value_score:  {champ_rows['value_score'].mean():.2f}")
print(f"  League average  value_score:     {league_rows['value_score'].mean():.2f}")
print(f"  Champion premium:                {((champ_rows['value_score'].mean() / league_rows['value_score'].mean()) - 1) * 100:.1f}%")

# ── Value score by position: champs vs league ─────────────────────────────────

pos_champ  = champ_rows.groupby("pos")["value_score"].mean().rename("champ_avg")
pos_league = league_rows.groupby("pos")["value_score"].mean().rename("league_avg")
pos_compare = pd.concat([pos_champ, pos_league], axis=1).dropna()
pos_compare["premium_pct"] = ((pos_compare["champ_avg"] / pos_compare["league_avg"]) - 1) * 100
pos_compare = pos_compare.sort_values("premium_pct", ascending=False)

print("\n=== Value Score Premium by Position (Champion vs League) ===")
print(pos_compare.round(2).to_string())

pos_compare.to_csv(os.path.join(EDA_DIR, "position_value_premium.csv"))

# ── Cap allocation by position: champs vs league ──────────────────────────────

pos_champ_cap  = champ_rows.groupby("pos")["cap_hit_m"].mean().rename("champ_avg_cap_m")
pos_league_cap = league_rows.groupby("pos")["cap_hit_m"].mean().rename("league_avg_cap_m")
cap_compare = pd.concat([pos_champ_cap, pos_league_cap], axis=1).dropna()
cap_compare["cap_delta_m"] = cap_compare["champ_avg_cap_m"] - cap_compare["league_avg_cap_m"]
cap_compare = cap_compare.sort_values("cap_delta_m", ascending=False)

print("\n=== Avg Cap Hit by Position: Champions vs League ===")
print(cap_compare.round(3).to_string())

cap_compare.to_csv(os.path.join(EDA_DIR, "position_cap_allocation.csv"))

# ── Top undervalued players (high value_score, low cap hit) ───────────────────

# Per-position z-score so we compare within position
val["value_zscore"] = val.groupby(["pos", "season"])["value_score"].transform(
    lambda x: (x - x.mean()) / x.std()
)

undervalued = (
    val[val["value_zscore"] > 1.5]
    [["player_name", "team", "pos", "season", "cap_hit_m", "fantasy_points_ppr", "value_score", "value_zscore"]]
    .sort_values("value_zscore", ascending=False)
    .drop_duplicates(subset=["player_name", "season"])
    .head(50)
)

print("\n=== Top 20 Undervalued Players (value z-score > 1.5) ===")
print(undervalued.head(20).round(2).to_string(index=False))
undervalued.to_csv(os.path.join(EDA_DIR, "top_undervalued_players.csv"), index=False)

# ── Plot 1: Champion vs League value score by position ────────────────────────

fig, ax = plt.subplots(figsize=(12, 6))
x = range(len(pos_compare))
width = 0.35
bars1 = ax.bar([i - width/2 for i in x], pos_compare["champ_avg"],  width, label="Champions",     color="#1f77b4")
bars2 = ax.bar([i + width/2 for i in x], pos_compare["league_avg"], width, label="League Average", color="#aec7e8")
ax.set_xticks(list(x))
ax.set_xticklabels(pos_compare.index, rotation=45, ha="right")
ax.set_ylabel("Avg Value Score (PPR pts per $1M cap)")
ax.set_title("Champion Teams vs League Average: Value Score by Position")
ax.legend()
ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.1f"))
plt.tight_layout()
plt.savefig(os.path.join(EDA_DIR, "value_score_by_position.png"), dpi=150)
plt.close()
print("\n✅ Saved: value_score_by_position.png")

# ── Plot 2: Cap allocation delta (where champs spend more/less) ───────────────

fig, ax = plt.subplots(figsize=(12, 5))
colors = ["#2ca02c" if v > 0 else "#d62728" for v in cap_compare["cap_delta_m"]]
ax.bar(cap_compare.index, cap_compare["cap_delta_m"], color=colors)
ax.axhline(0, color="black", linewidth=0.8)
ax.set_ylabel("Cap Hit Delta vs League Avg ($M)")
ax.set_title("Where Champions Spend More (green) or Less (red) Than League Average")
ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("$%.2fM"))
plt.xticks(rotation=45, ha="right")
plt.tight_layout()
plt.savefig(os.path.join(EDA_DIR, "cap_allocation_delta.png"), dpi=150)
plt.close()
print("✅ Saved: cap_allocation_delta.png")

# ── Plot 3: Value score distribution — champs vs league ───────────────────────

fig, ax = plt.subplots(figsize=(10, 5))
ax.hist(league_rows["value_score"].dropna(), bins=60, alpha=0.5, label="League", color="#aec7e8", density=True)
ax.hist(champ_rows["value_score"].dropna(),  bins=60, alpha=0.7, label="Champions", color="#1f77b4", density=True)
ax.set_xlabel("Value Score (PPR pts per $1M cap)")
ax.set_ylabel("Density")
ax.set_title("Value Score Distribution: Champions vs Rest of League")
ax.legend()
plt.tight_layout()
plt.savefig(os.path.join(EDA_DIR, "value_score_distribution.png"), dpi=150)
plt.close()
print("✅ Saved: value_score_distribution.png")

print(f"\n✅ All EDA outputs saved to {EDA_DIR}")
