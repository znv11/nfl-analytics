"""
Merge salary cap data into NFL_Final_Merged.csv.

Join logic:
  1. Exact match on normalized player name + year
  2. For unmatched rows, retry stripping name suffixes (Jr., Sr., II, III, IV)
  3. Uses team as a tiebreaker when multiple salary rows match the same name/year

Output: data/master/NFL_Final_Merged_with_salary.csv
"""

import os
import re
import pandas as pd

# ── Paths ────────────────────────────────────────────────────────────────────

MASTER_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "master", "NFL_Final_Merged.csv")
SALARY_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "salary", "salary_cap_master.csv")
OUT_FILE    = os.path.join(os.path.dirname(__file__), "..", "data", "master", "NFL_Final_Merged_with_salary.csv")

# ── Team name → abbreviation mapping ─────────────────────────────────────────
# Salary data uses full nicknames; NFL_Final_Merged uses abbreviations.

TEAM_MAP = {
    "49ers":      "SF",
    "Bears":      "CHI",
    "Bengals":    "CIN",
    "Bills":      "BUF",
    "Broncos":    "DEN",
    "Browns":     "CLE",
    "Buccaneers": "TB",
    "Cardinals":  "ARI",
    "Chargers":   "LAC",
    "Chiefs":     "KC",
    "Colts":      "IND",
    "Cowboys":    "DAL",
    "Dolphins":   "MIA",
    "Eagles":     "PHI",
    "Falcons":    "ATL",
    "Giants":     "NYG",
    "Jaguars":    "JAX",
    "Jets":       "NYJ",
    "Lions":      "DET",
    "Packers":    "GB",
    "Panthers":   "CAR",
    "Patriots":   "NE",
    "Raiders":    "LV",
    "Rams":       "LA",
    "Ravens":     "BAL",
    "Saints":     "NO",
    "Seahawks":   "SEA",
    "Steelers":   "PIT",
    "Texans":     "HOU",
    "Titans":     "TEN",
    "Vikings":    "MIN",
    "Commanders": "WAS",
    "Washington": "WAS",
    "Football Team": "WAS",
}

# ── Name normalization ────────────────────────────────────────────────────────

SUFFIX_RE = re.compile(r"\b(Jr\.?|Sr\.?|II|III|IV|V)\b\.?", re.IGNORECASE)

def normalize_name(name: str) -> str:
    """Lowercase, strip punctuation/suffixes, collapse whitespace."""
    name = str(name)
    name = SUFFIX_RE.sub("", name)
    name = re.sub(r"[^a-z\s]", "", name.lower())
    return re.sub(r"\s+", " ", name).strip()


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # ── Load data ──────────────────────────────────────────────────────────
    print("Loading NFL_Final_Merged.csv ...")
    nfl = pd.read_csv(MASTER_FILE, low_memory=False)
    print(f"  {len(nfl):,} rows, {len(nfl.columns)} columns")

    print("Loading salary_cap_master.csv ...")
    sal = pd.read_csv(SALARY_FILE)
    print(f"  {len(sal):,} rows")

    # ── Prep salary data ───────────────────────────────────────────────────
    sal["team_abbr"] = sal["team"].map(TEAM_MAP)
    unmapped_teams = sal[sal["team_abbr"].isna()]["team"].dropna().unique()
    if len(unmapped_teams):
        print(f"  [WARN] Unmapped team names in salary data: {unmapped_teams.tolist()}")

    sal["name_exact"] = sal["player_name"].str.strip().str.lower()
    sal["name_norm"]  = sal["player_name"].apply(normalize_name)
    sal["year"] = sal["year"].astype(int)

    # Deduplicate: keep highest cap_hit if same player/year appears twice
    sal = sal.sort_values("cap_hit", ascending=False)
    sal_deduped_exact = sal.drop_duplicates(subset=["name_exact", "year"], keep="first")
    sal_deduped_norm  = sal.drop_duplicates(subset=["name_norm",  "year"], keep="first")

    sal_lookup_exact = sal_deduped_exact.set_index(["name_exact", "year"])[["cap_hit", "cash_spent", "team_abbr"]]
    sal_lookup_norm  = sal_deduped_norm.set_index(["name_norm",  "year"])[["cap_hit", "cash_spent", "team_abbr"]]

    # ── Prep NFL data ──────────────────────────────────────────────────────
    nfl["name_exact"] = nfl["player_name"].str.strip().str.lower()
    nfl["name_norm"]  = nfl["player_name"].apply(normalize_name)
    nfl["season_int"] = nfl["season"].astype("Int64")  # nullable int

    # ── Pass 1: exact name + year match ───────────────────────────────────
    print("\nPass 1: exact name match ...")

    def lookup_exact(row):
        key = (row["name_exact"], row["season_int"])
        if pd.isna(row["season_int"]):
            return None, None
        return sal_lookup_exact.get(key, (None, None))[:2] if key in sal_lookup_exact.index else (None, None)

    nfl[["cap_hit", "cash_spent"]] = nfl.apply(
        lambda r: pd.Series(lookup_exact(r)), axis=1
    )

    matched_exact = nfl["cap_hit"].notna().sum()
    print(f"  Matched: {matched_exact:,} / {len(nfl):,} rows")

    # ── Pass 2: normalized name (strips Jr./II/etc.) ───────────────────────
    unmatched_mask = nfl["cap_hit"].isna() & nfl["season_int"].notna()
    print(f"Pass 2: suffix-stripped name match on {unmatched_mask.sum():,} unmatched rows ...")

    def lookup_norm(row):
        key = (row["name_norm"], int(row["season_int"]))
        if key in sal_lookup_norm.index:
            return sal_lookup_norm.loc[key, "cap_hit"], sal_lookup_norm.loc[key, "cash_spent"]
        return None, None

    norm_results = nfl[unmatched_mask].apply(
        lambda r: pd.Series(lookup_norm(r)), axis=1
    )
    norm_results.columns = ["cap_hit_norm", "cash_spent_norm"]

    nfl.loc[unmatched_mask, "cap_hit"]    = norm_results["cap_hit_norm"].values
    nfl.loc[unmatched_mask, "cash_spent"] = norm_results["cash_spent_norm"].values

    matched_norm = nfl["cap_hit"].notna().sum() - matched_exact
    print(f"  Additional matches: {matched_norm:,}")

    # ── Summary ────────────────────────────────────────────────────────────
    total_matched = nfl["cap_hit"].notna().sum()
    eligible      = nfl["season_int"].notna().sum()
    pct           = total_matched / eligible * 100 if eligible else 0

    print(f"\n=== Match Summary ===")
    print(f"  Total rows:           {len(nfl):,}")
    print(f"  Rows with a season:   {eligible:,}")
    print(f"  Matched with cap hit: {total_matched:,}  ({pct:.1f}% of eligible)")
    print(f"  Unmatched:            {eligible - total_matched:,}")

    # Sample unmatched for diagnosis
    unmatched_sample = (
        nfl[nfl["cap_hit"].isna() & nfl["season_int"].notna()]
        [["player_name", "season_int", "team"]]
        .drop_duplicates()
        .head(15)
    )
    print("\n  Sample unmatched rows:")
    print(unmatched_sample.to_string(index=False))

    # ── Clean up temp columns and save ────────────────────────────────────
    nfl.drop(columns=["name_exact", "name_norm", "season_int"], inplace=True)

    nfl.to_csv(OUT_FILE, index=False)
    print(f"\n✅ Saved: {OUT_FILE}")
    print(f"   Shape: {nfl.shape[0]:,} rows × {nfl.shape[1]} columns")

    # ── Quick sanity check ─────────────────────────────────────────────────
    print("\n=== Cap Hit Sanity Check (top earners 2022) ===")
    sample = (
        nfl[nfl["season"] == 2022][["player_name", "team", "cap_hit"]]
        .dropna(subset=["cap_hit"])
        .sort_values("cap_hit", ascending=False)
        .drop_duplicates(subset=["player_name"])
        .head(10)
    )
    sample["cap_hit"] = sample["cap_hit"].apply(lambda x: f"${x:,.0f}")
    print(sample.to_string(index=False))


if __name__ == "__main__":
    main()
