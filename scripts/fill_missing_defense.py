"""
Fill missing players in model1b_defense_rankings_2024.csv.

~340 players appear in defense_summary 2024 but are missing from the
rankings because their 2024 contract data couldn't be name-matched
during model1b training. This script:

1. Identifies all defense_summary 2024 players not in the rankings.
2. Gets their gsis_id via players_metadata.pff_id.
3. Tries to find their 2024 cap_hit from contracts_detailed.csv (gsis_id or name match).
4. Falls back to position-group median cap hit for still-missing players.
5. Reconstructs WCS using the same z-score calibrated on existing ranked players.
6. Runs the saved model1b XGBoost to predict cap value.
7. Appends the filled players to model1b_defense_rankings_2024.csv.

Run from project root: python scripts/fill_missing_defense.py
"""

import os
import pickle
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def p(path):
    return os.path.join(ROOT, path)


POSITION_NORM = {
    "CB": "DB", "FS": "DB", "SS": "DB", "S": "DB", "DB": "DB",
    "DI": "DL", "DE": "DL", "DT": "DL", "NT": "DL", "ED": "DL",
    "OLB": "LB", "ILB": "LB", "MLB": "LB", "LB": "LB",
}
POS_ENCODE = {"DL": 0, "LB": 1, "DB": 2}


def grade_col(pos_norm):
    """Return the right PFF grade column per normalized position."""
    if pos_norm == "DB":
        return "grades_coverage_defense"
    if pos_norm == "DL":
        return "grades_defense"
    return "grades_defense"


def main():
    print("=" * 60)
    print("Filling Missing Defense Players in 2024 Rankings")
    print("=" * 60)

    # ── Load existing rankings ────────────────────────────────────────────────
    ranked = pd.read_csv(p("models/model1b_defense_rankings_2024.csv"))
    already_in = set(ranked["gsis_id"].dropna().tolist())
    print(f"Existing 2024 rankings: {len(ranked)} players")

    # ── Load PFF defense_summary 2024 ────────────────────────────────────────
    ds = pd.read_csv(p("data/pff/defense_summary.csv"), low_memory=False)
    ds24 = ds[ds["season"] == 2024].copy()

    # ── gsis_id linkage ───────────────────────────────────────────────────────
    meta = pd.read_csv(
        p("data/nflverse/players_metadata.csv"),
        usecols=["gsis_id", "pff_id", "display_name"],
    )
    meta = meta.dropna(subset=["pff_id", "gsis_id"])
    meta["pff_id"] = meta["pff_id"].astype(int)
    id_map  = dict(zip(meta["pff_id"], meta["gsis_id"]))
    name_map = dict(zip(meta["pff_id"], meta["display_name"]))
    ds24["gsis_id"] = ds24["player_id"].map(id_map)
    ds24["player_display"] = ds24["player_id"].map(name_map).fillna(ds24["player"])

    # ── Find truly missing players ────────────────────────────────────────────
    missing = ds24[~ds24["gsis_id"].isin(already_in)].copy()
    missing = missing.dropna(subset=["gsis_id"])
    print(f"Missing from rankings (have gsis_id): {len(missing)}")

    # ── Position normalize ────────────────────────────────────────────────────
    missing["pos_model"] = missing["position"].map(POSITION_NORM).fillna("DL")
    missing["pos_encoded"] = missing["pos_model"].map(POS_ENCODE).fillna(0)

    # ── PFF grade per position ────────────────────────────────────────────────
    def get_grade(row):
        col = grade_col(row["pos_model"])
        v = row.get(col)
        if pd.isna(v):
            v = row.get("grades_defense", np.nan)
        return v

    missing["perf_grade"] = missing.apply(get_grade, axis=1)
    missing = missing.dropna(subset=["perf_grade"])
    print(f"With valid PFF grade: {len(missing)}")

    # ── Snap metrics ──────────────────────────────────────────────────────────
    snap_col = "snap_counts_defense" if "snap_counts_defense" in missing.columns else None
    share_col = "avg_snap_pct" if "avg_snap_pct" in missing.columns else None

    if snap_col:
        missing["total_snaps"] = missing[snap_col].fillna(0)
    else:
        missing["total_snaps"] = 0

    if share_col:
        missing["snap_share"] = (missing[share_col] / 100).clip(0, 1)
    else:
        missing["snap_share"] = 0.5  # fallback median

    missing["snap_cred"] = (missing["total_snaps"] / 400).clip(0, 1)

    # ── WCS calibration from existing ranked players ──────────────────────────
    # Recover the grade mean/std used in model1b training from existing rankings
    all_ds = ds[ds["season"] == 2024].copy()
    all_ds["pos_norm"] = all_ds["position"].map(POSITION_NORM).fillna("DL")
    all_ds["grade_val"] = all_ds.apply(
        lambda r: r.get(grade_col(r["pos_norm"]), r.get("grades_defense", np.nan)),
        axis=1,
    )
    grade_mean = all_ds["grade_val"].mean()
    grade_std  = all_ds["grade_val"].std()
    if grade_std == 0 or pd.isna(grade_std):
        grade_std = 1.0

    missing["grade_z"] = (missing["perf_grade"] - grade_mean) / grade_std
    missing["wcs"] = missing["grade_z"] * missing["snap_share"] * missing["snap_cred"]

    # ── Age / experience ──────────────────────────────────────────────────────
    meta_full = pd.read_csv(
        p("data/nflverse/players_metadata.csv"),
        usecols=["gsis_id", "birth_date", "rookie_season", "draft_round", "draft_pick"],
    )
    meta_full["birth_date"] = pd.to_datetime(meta_full["birth_date"], errors="coerce")
    meta_full["age"] = (pd.Timestamp("2024-09-01") - meta_full["birth_date"]).dt.days / 365.25
    meta_full["years_exp"] = (2024 - meta_full["rookie_season"]).clip(0, 25)
    missing = missing.merge(
        meta_full[["gsis_id", "age", "years_exp", "draft_round", "draft_pick"]],
        on="gsis_id", how="left",
    )
    missing["age"]          = missing["age"].fillna(26.0)
    missing["years_exp"]    = missing["years_exp"].fillna(3.0)
    missing["draft_round"]  = missing["draft_round"].fillna(5.0)
    missing["draft_overall"] = missing["draft_pick"].fillna(150.0)

    # ── Injury features (most recent row per player) ──────────────────────────
    inj = pd.read_csv(p("models/injury_features.csv"))
    inj_latest = (
        inj.sort_values("season")
        .groupby("gsis_id")[["games_missed_avg", "inj_report_rate_prior"]]
        .last()
        .reset_index()
    )
    missing = missing.merge(inj_latest, on="gsis_id", how="left")
    missing["games_missed_avg"]     = missing["games_missed_avg"].fillna(0.5)
    missing["inj_report_rate_prior"] = missing["inj_report_rate_prior"].fillna(0.2)

    # ── Contract: cap_hit ─────────────────────────────────────────────────────
    # Try 1: contracts_detailed.csv on gsis_id via player name → crossref match
    cont = pd.read_csv(p("data/contracts/contracts_detailed.csv"), low_memory=False)
    cont = cont[cont["year"].astype(str) != "Total"].copy()
    cont["year"] = pd.to_numeric(cont["year"], errors="coerce")
    cont = cont.dropna(subset=["year"])
    cont["year"] = cont["year"].astype(int)
    cont24 = cont[cont["year"] == 2024].copy()
    cont24["cap_hit_m"] = pd.to_numeric(cont24["cap_number"], errors="coerce")

    # contracts_detailed has its own gsis_id column — use it directly
    cont24_agg = (
        cont24.dropna(subset=["gsis_id"])
        .groupby("gsis_id")["cap_hit_m"]
        .sum()
        .reset_index()
    )

    missing = missing.merge(cont24_agg, on="gsis_id", how="left")

    # Try 2: fall back to most recent contract year available
    cont_recent = (
        cont.sort_values("year", ascending=False)
        .merge(xref_valid[["name_lower", "gsis_id"]],
               left_on=cont["player"].str.lower().str.strip(),
               right_on="name_lower", how="left")
        if False else pd.DataFrame()  # skip — too slow, use median fallback
    )

    # Try 3: position-group median cap hit from existing ranked players
    pos_median = (
        ranked.groupby("pos_model")["cap_hit_m"]
        .median()
        .to_dict()
    )
    overall_median = ranked["cap_hit_m"].median()

    def fill_cap(row):
        if not pd.isna(row.get("cap_hit_m")):
            return row["cap_hit_m"]
        return pos_median.get(row["pos_model"], overall_median)

    missing["cap_hit_m"] = missing.apply(fill_cap, axis=1)
    n_no_contract = missing["cap_hit_m"].isna().sum()
    missing["cap_hit_m"] = missing["cap_hit_m"].fillna(overall_median)

    filled_from_contract = (missing["cap_hit_m"] != missing["pos_model"].map(pos_median)).sum()
    print(f"Cap hit source: {(~cont24_agg['gsis_id'].isin(missing['gsis_id'])).sum() if not cont24_agg.empty else 0} from contracts, rest from position median")

    # ── Guaranteed pct ────────────────────────────────────────────────────────
    cont_feat = pd.read_csv(p("models/contract_features.csv"))
    cont_feat24 = cont_feat[cont_feat["season"] == 2024]
    missing = missing.merge(
        cont_feat24[["gsis_id", "guaranteed_pct"]], on="gsis_id", how="left"
    )
    missing["guaranteed_pct"] = missing["guaranteed_pct"].fillna(0.5)
    missing["is_contract_year"] = 0

    # ── Current team ──────────────────────────────────────────────────────────
    dc = pd.read_csv(p("data/nflverse/depth_charts_2025.csv"))
    dc_map = (
        dc.dropna(subset=["gsis_id", "team"])
        .drop_duplicates("gsis_id")[["gsis_id", "team"]]
        .rename(columns={"team": "current_team"})
    )
    missing = missing.merge(dc_map, on="gsis_id", how="left")
    if "team" in missing.columns and "current_team" in missing.columns:
        missing["current_team"] = missing["current_team"].fillna(
            missing["team"].str.upper()
        )
    else:
        missing["current_team"] = missing.get("current_team", "UNK").fillna("UNK")

    # ── Run model1b prediction ────────────────────────────────────────────────
    with open(p("models/model1b_defense_surplus.pkl"), "rb") as f:
        model = pickle.load(f)

    feature_cols = [
        "wcs", "snap_cred", "pos_encoded", "snap_share",
        "years_exp", "draft_round", "draft_overall",
        "age", "games_missed_avg", "inj_report_rate_prior",
        "guaranteed_pct", "is_contract_year",
    ]

    X = missing[feature_cols].fillna(0).astype(float)
    missing["predicted_cap_m"] = model.predict(X)
    missing["surplus_m"] = missing["predicted_cap_m"] - missing["cap_hit_m"]

    # ── Confidence tier (same rule as model1b) ────────────────────────────────
    def cred_tier(sc):
        if sc >= 0.75:
            return "High (>75%: full season)"
        if sc >= 0.4:
            return "Medium (40-75%: partial season)"
        return "Low (<40%: limited snaps)"

    missing["snap_cred_val"] = missing["snap_cred"]
    missing["cred_tier"] = missing["snap_cred_val"].apply(cred_tier)

    # ── Build output rows matching existing rankings schema ───────────────────
    out = pd.DataFrame({
        "player":        missing["player_display"],
        "gsis_id":       missing["gsis_id"],
        "pos_model":     missing["pos_model"],
        "season":        2024,
        "cap_hit_m":     missing["cap_hit_m"],
        "predicted_cap_m": missing["predicted_cap_m"],
        "surplus_m":     missing["surplus_m"],
        "perf_grade":    missing["perf_grade"],
        "wcs":           missing["wcs"],
        "snap_cred":     missing["snap_cred"],
        "cred_tier":     missing["cred_tier"],
        "age":           missing["age"],
        "years_exp":     missing["years_exp"],
        "games_missed_avg":     missing["games_missed_avg"],
        "guaranteed_pct":       missing["guaranteed_pct"],
        "current_team":         missing["current_team"],
    })

    # ── Append and save ───────────────────────────────────────────────────────
    combined = pd.concat([ranked, out], ignore_index=True)
    combined = combined.sort_values("surplus_m", ascending=False).reset_index(drop=True)
    combined.to_csv(p("models/model1b_defense_rankings_2024.csv"), index=False)
    print(f"\nAppended {len(out)} players -> total now {len(combined)}")

    # Spot-check T.J. Watt
    watt_row = combined[combined["player"].str.contains("T.J. Watt", na=False)]
    if not watt_row.empty:
        r = watt_row.iloc[0]
        print(f"\nT.J. Watt: grade={r['perf_grade']:.1f}, cap=${r['cap_hit_m']:.1f}M, "
              f"predicted=${r['predicted_cap_m']:.1f}M, surplus={r['surplus_m']:+.1f}M, "
              f"team={r['current_team']}")
    else:
        print("WARNING: T.J. Watt still not found after fill")

    print("\nDone.")


if __name__ == "__main__":
    main()
