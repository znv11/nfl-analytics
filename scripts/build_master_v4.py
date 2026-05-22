"""
Step 15+16 (combined): build_master_v4.py
==========================================
Join PFF integrated, NGS integrated, college/draft data, and NCAA PFF data
onto NFL_Master_unified.csv to produce NFL_Master_v4.csv.

Join strategy (all LEFT joins — master rows always kept):
  1. Load NFL_Master_unified.csv
  2. Join pff_nfl_integrated.csv  on  master.pff_id == pff.player_id  +  season
  3. Join ngs_integrated.csv      on  master.player_id == ngs.player_gsis_id  +  season
  4. Join draft_picks.csv (college external) to get college context for
     drafted players. Bridge: nfl_draft_picks.gsis_id -> draft_picks.nflAthleteId
     then enrich with college fields.
  5. Join ncaa_offense_summary.csv on  master.pff_id == ncaa.player_id
     for college seasons (pre-draft), prefixed ncaa_pff_*

Key ID columns in master:
  - player_id   : GSIS ID (00-XXXXXXX)  <- links to NGS player_gsis_id
  - pff_id      : PFF numeric player ID <- links to PFF files' player_id

Key ID columns in PFF files:
  - player_id   : PFF numeric ID

Key ID columns in NGS files:
  - player_gsis_id : GSIS ID (00-XXXXXXX)
"""

import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER_DIR  = os.path.join(PROJECT_ROOT, "data", "master")
PFF_DIR     = os.path.join(PROJECT_ROOT, "data", "pff")
NFLVERSE_DIR = os.path.join(PROJECT_ROOT, "data", "nflverse")
COLLEGE_DIR = os.path.join(PROJECT_ROOT, "data", "external", "college")

IN_MASTER   = os.path.join(MASTER_DIR, "NFL_Master_unified.csv")
IN_PFF      = os.path.join(PFF_DIR,    "pff_nfl_integrated.csv")
IN_NGS      = os.path.join(NFLVERSE_DIR, "ngs_integrated.csv")
IN_DRAFT_COLLEGE = os.path.join(COLLEGE_DIR, "draft_picks.csv")
IN_NFL_DRAFT = os.path.join(NFLVERSE_DIR, "nfl_draft_picks.csv")
# ncaa_offense_summary has no grade columns (metadata only).
# Use ncaa_passing_summary which has grades_offense, grades_pass, grades_run, etc.
# For non-QB positions, additional files (ncaa_rushing_summary, ncaa_receiving_summary,
# ncaa_defense_summary) can be joined in a future build step.
IN_NCAA_PFF  = os.path.join(PFF_DIR, "ncaa_passing_summary.csv")
IN_CONTRACTS = os.path.join(PROJECT_ROOT, "data", "contracts", "contracts_detailed.csv")

OUT_PATH    = os.path.join(MASTER_DIR, "NFL_Master_v4.csv")


def report_merge(before, after, label):
    """Print how many rows matched after a merge."""
    matched = after["_merge"].eq("both").sum() if "_merge" in after.columns else "N/A"
    left_only = after["_merge"].eq("left_only").sum() if "_merge" in after.columns else "N/A"
    right_only = after["_merge"].eq("right_only").sum() if "_merge" in after.columns else "N/A"
    print(f"  [{label}]")
    print(f"    Master rows before: {before:,}")
    print(f"    After join:         {len(after):,}")
    if "_merge" in after.columns:
        print(f"    Matched (both):     {matched:,}")
        print(f"    Left only:          {left_only:,}")
        print(f"    Right only:         {right_only:,}")
        after = after.drop(columns=["_merge"])
    return after


def safe_load(path, label):
    if not os.path.exists(path):
        print(f"  [WARN] {label} not found at {path} — skipping this join")
        return None
    df = pd.read_csv(path, low_memory=False)
    print(f"  Loaded {label}: {len(df):,} rows x {len(df.columns)} cols")
    return df


def dedupe_right(df, keys, label):
    """Deduplicate right-side join table on keys."""
    before = len(df)
    df = df.drop_duplicates(subset=keys, keep="last")
    after = len(df)
    if before != after:
        print(f"  [INFO] {label}: deduplicated {before:,} -> {after:,} rows on {keys}")
    return df


def drop_dup_suffix_cols(df):
    """Drop _x/_y suffix columns that are exact duplicates of each other."""
    cols = df.columns.tolist()
    x_cols = [c for c in cols if c.endswith("_x")]
    for xc in x_cols:
        base = xc[:-2]
        yc = f"{base}_y"
        if yc in cols:
            # Keep _x (from left/master), drop _y if they share data
            # Rename _x -> base if base doesn't exist independently
            if base not in cols:
                df = df.rename(columns={xc: base})
            else:
                df = df.drop(columns=[xc], errors="ignore")
            df = df.drop(columns=[yc], errors="ignore")
    return df


def main():
    print("\n=== Step 15+16: Build NFL_Master_v4.csv ===\n")

    # ------------------------------------------------------------------ #
    # 1. Load master
    # ------------------------------------------------------------------ #
    print("Loading master dataset ...")
    master = safe_load(IN_MASTER, "NFL_Master_unified.csv")
    if master is None:
        print("FATAL: Master dataset not found. Aborting.")
        return

    master_rows_orig = len(master)
    print(f"  Master shape: {master.shape[0]:,} rows x {master.shape[1]} cols")

    # Fix: master_unified has player_id_x / player_id_y for 2024-2025 rows
    # because the extension file was built with a join that split player_id.
    # Coalesce into player_id before any joins or dedup.
    for backup_col in ["player_id_x", "player_id_y"]:
        if backup_col in master.columns:
            if "player_id" not in master.columns:
                master["player_id"] = master[backup_col]
            else:
                master["player_id"] = master["player_id"].fillna(master[backup_col])
            master = master.drop(columns=[backup_col])
    filled_pid = master["player_id"].notna().sum()
    print(f"  player_id filled: {filled_pid:,} / {len(master):,} rows")

    # Ensure key columns are correct types
    master["season"] = pd.to_numeric(master["season"], errors="coerce")
    if "pff_id" in master.columns:
        master["pff_id"] = pd.to_numeric(master["pff_id"], errors="coerce")
    if "player_id" not in master.columns and "player_id_x" in master.columns:
        master = master.rename(columns={"player_id_x": "player_id"})

    # Enrich pff_id from crossref (fills gaps where master pff_id is null)
    crossref_path = os.path.join(PROJECT_ROOT, "data", "nflverse", "player_ids_crossref.csv")
    if os.path.exists(crossref_path) and "player_id" in master.columns:
        crossref = pd.read_csv(crossref_path, low_memory=False, usecols=["gsis_id", "pff_id"])
        crossref = crossref.dropna(subset=["gsis_id", "pff_id"])
        crossref["pff_id"] = pd.to_numeric(crossref["pff_id"], errors="coerce")
        crossref = crossref.drop_duplicates("gsis_id")
        # Fill pff_id where null in master
        master = master.merge(
            crossref.rename(columns={"gsis_id": "player_id", "pff_id": "_ref_pff_id"}),
            on="player_id", how="left"
        )
        if "pff_id" in master.columns:
            master["pff_id"] = master["pff_id"].fillna(master["_ref_pff_id"])
        else:
            master["pff_id"] = master["_ref_pff_id"]
        master = master.drop(columns=["_ref_pff_id"])
        before_enrich = (master["pff_id"].notna()).sum()
        print(f"  pff_id after crossref enrichment: {before_enrich:,} rows have pff_id")

    # ------------------------------------------------------------------ #
    # 2. Join PFF NFL integrated (on pff_id + season)
    # ------------------------------------------------------------------ #
    print("\n--- Join 2: PFF NFL Integrated ---")
    pff = safe_load(IN_PFF, "pff_nfl_integrated.csv")

    if pff is not None:
        pff["season"] = pd.to_numeric(pff["season"], errors="coerce")
        pff["player_id"] = pd.to_numeric(pff["player_id"], errors="coerce")

        if "pff_id" not in master.columns:
            print("  [WARN] 'pff_id' not found in master — PFF join skipped")
        else:
            pff = dedupe_right(pff, ["player_id", "season"], "PFF integrated")

            # Rename pff player_id to pff_player_id to avoid collision
            pff = pff.rename(columns={"player_id": "pff_player_id"})

            before = len(master)
            master = pd.merge(
                master,
                pff,
                left_on=["pff_id", "season"],
                right_on=["pff_player_id", "season"],
                how="left",
                indicator=True,
            )
            master = master.drop(columns=["pff_player_id"], errors="ignore")
            master = report_merge(before, master, "PFF integrated")
            master = master.copy()  # defragment

    # ------------------------------------------------------------------ #
    # 3. Join NGS integrated (on player_id/GSIS + season)
    # ------------------------------------------------------------------ #
    print("\n--- Join 3: NGS Integrated ---")
    ngs = safe_load(IN_NGS, "ngs_integrated.csv")

    if ngs is not None:
        ngs["season"] = pd.to_numeric(ngs["season"], errors="coerce")
        ngs_player_col = "player_gsis_id"

        if ngs_player_col not in ngs.columns:
            print(f"  [WARN] '{ngs_player_col}' not in NGS file — NGS join skipped")
        elif "player_id" not in master.columns:
            print("  [WARN] 'player_id' not in master — NGS join skipped")
        else:
            ngs = dedupe_right(ngs, [ngs_player_col, "season"], "NGS integrated")

            # Rename ngs player_gsis_id to avoid collision
            ngs = ngs.rename(columns={ngs_player_col: "_ngs_gsis_id"})

            before = len(master)
            master = pd.merge(
                master,
                ngs,
                left_on=["player_id", "season"],
                right_on=["_ngs_gsis_id", "season"],
                how="left",
                indicator=True,
            )
            master = master.drop(columns=["_ngs_gsis_id"], errors="ignore")
            master = report_merge(before, master, "NGS integrated")
            master = master.copy()  # defragment

    # ------------------------------------------------------------------ #
    # 4. Join college draft data
    #    Bridge: nfl_draft_picks (has gsis_id + cfb_player_id + season/round/pick)
    #            draft_picks (college external, has nflAthleteId + college data)
    # ------------------------------------------------------------------ #
    print("\n--- Join 4: College draft data ---")
    draft_nfl  = safe_load(IN_NFL_DRAFT,    "nfl_draft_picks.csv")
    draft_coll = safe_load(IN_DRAFT_COLLEGE, "draft_picks.csv")

    if draft_nfl is not None and draft_coll is not None:
        # nfl_draft_picks schema: season, round, pick, team, gsis_id, pfr_player_id,
        #   cfb_player_id, pfr_player_name, ...
        # draft_picks schema: collegeAthleteId, nflAthleteId, collegeId, collegeTeam,
        #   collegeConference, nflTeamId, nflTeam, year, overall, round, pick,
        #   name, position, height, weight, ...

        # Build bridge: draft_picks keyed on nflAthleteId -> college info
        # draft_picks.nflAthleteId is the ESPN athlete ID, not GSIS.
        # However, nfl_draft_picks.gsis_id IS the GSIS ID we can join to master.
        # We join: nfl_draft_picks.gsis_id -> master.player_id
        # to pull in cfb_player_id and draft-career stats.

        # Prefix nfl_draft_picks columns (keep gsis_id as join key)
        draft_nfl_cols_to_keep = [
            "gsis_id", "season", "round", "pick", "team",
            "pfr_player_id", "cfb_player_id", "pfr_player_name",
            "hof", "position", "category", "side", "college",
            "age", "allpro", "probowls", "seasons_started",
            "w_av", "car_av", "dr_av",
        ]
        draft_nfl_cols_to_keep = [c for c in draft_nfl_cols_to_keep if c in draft_nfl.columns]
        draft_nfl_slim = draft_nfl[draft_nfl_cols_to_keep].copy()

        # Rename non-key columns
        rename_nfl_draft = {
            c: f"draft_{c}"
            for c in draft_nfl_slim.columns
            if c not in {"gsis_id"}
        }
        draft_nfl_slim = draft_nfl_slim.rename(columns=rename_nfl_draft)
        draft_nfl_slim = dedupe_right(draft_nfl_slim, ["gsis_id"], "nfl_draft_picks")

        before = len(master)
        master = pd.merge(
            master,
            draft_nfl_slim,
            left_on="player_id",
            right_on="gsis_id",
            how="left",
            indicator=True,
        )
        master = master.drop(columns=["gsis_id"], errors="ignore")
        master = report_merge(before, master, "nfl_draft_picks (career stats + cfb_id)")
        master = master.copy()  # defragment

        # Now enrich with college external draft_picks using nflAthleteId
        # draft_picks.nflAthleteId is an ESPN-style numeric ID — we don't have
        # a direct link from GSIS to ESPN athlete ID in most cases.
        # We can match on (name, year) as a fuzzy bridge, but to be safe
        # we use nflAthleteId if available in draft_coll, else skip.
        if "nflAthleteId" in draft_coll.columns:
            college_cols = [
                "nflAthleteId", "collegeAthleteId", "collegeId", "collegeTeam",
                "collegeConference", "year", "overall", "round", "pick",
                "name", "position", "height", "weight",
                "preDraftRanking", "preDraftPositionRanking", "preDraftGrade",
                "draft_year",
            ]
            college_cols = [c for c in college_cols if c in draft_coll.columns]
            draft_coll_slim = draft_coll[college_cols].copy()
            rename_coll = {
                c: f"college_{c}"
                for c in draft_coll_slim.columns
                if c not in {"nflAthleteId"}
            }
            draft_coll_slim = draft_coll_slim.rename(columns=rename_coll)
            draft_coll_slim["nflAthleteId"] = pd.to_numeric(
                draft_coll_slim["nflAthleteId"], errors="coerce"
            )
            draft_coll_slim = dedupe_right(draft_coll_slim, ["nflAthleteId"], "draft_picks college")

            # Note: we do NOT currently have a nflAthleteId in master;
            # this is an ESPN athlete ID. We attach the college table to the
            # nfl_draft_picks bridge but cannot join to master without the ESPN ID.
            # Record this limitation in a comment and skip the merge gracefully.
            print("  [INFO] draft_picks (college) uses ESPN nflAthleteId — no direct GSIS link in master.")
            print("         College enrichment via draft_picks.csv skipped (no GSIS->ESPN ID bridge).")
            print(f"         College table available: {len(draft_coll_slim):,} rows if bridge is added later.")
        else:
            print("  [INFO] draft_picks.csv has no 'nflAthleteId' column — skipping college enrichment")

    # ------------------------------------------------------------------ #
    # 5. Join NCAA PFF offense summary (for pre-draft college seasons)
    #    Join on master.pff_id == ncaa.player_id, prefix ncaa_pff_*
    # ------------------------------------------------------------------ #
    print("\n--- Join 5: NCAA PFF Offense Summary ---")
    ncaa = safe_load(IN_NCAA_PFF, "ncaa_offense_summary.csv")

    if ncaa is not None and "pff_id" in master.columns:
        ncaa["player_id"] = pd.to_numeric(ncaa["player_id"], errors="coerce")
        ncaa["season"] = pd.to_numeric(ncaa["season"], errors="coerce")

        # NCAA seasons are college seasons — they won't match NFL seasons in master.
        # Strategy: aggregate each player's NCAA career to a single row (best grade
        # season + career averages), then join on pff_id alone (no season dimension).
        # This gives every player their pre-draft NCAA profile on every NFL row.
        num_cols = ncaa.select_dtypes(include="number").columns.difference(["player_id", "season"])
        ncaa_agg = ncaa.groupby("player_id")[num_cols].agg(
            **{f"ncaa_pff_career_avg_{c}": (c, "mean") for c in num_cols},
            **{f"ncaa_pff_best_{c}": (c, "max") for c in num_cols},
        ).reset_index()
        ncaa_agg["ncaa_pff_seasons"] = ncaa.groupby("player_id")["season"].count().values

        ncaa_agg = ncaa_agg.rename(columns={"player_id": "_ncaa_pff_player_id"})

        before = len(master)
        master = pd.merge(
            master,
            ncaa_agg,
            left_on="pff_id",
            right_on="_ncaa_pff_player_id",
            how="left",
            indicator=True,
        )
        master = master.drop(columns=["_ncaa_pff_player_id"], errors="ignore")
        master = report_merge(before, master, "NCAA PFF offense_summary (career agg)")
    elif ncaa is not None:
        print("  [WARN] 'pff_id' not in master — NCAA PFF join skipped")

    # ------------------------------------------------------------------ #
    # 6. Join contracts_detailed — enrich cap_hit with full OTC contract data
    #    The existing master cap_hit covers ~2k rows; contracts_detailed has
    #    10k+ players. This greatly improves Model 1 (surplus value) coverage.
    # ------------------------------------------------------------------ #
    print("\n--- Join 6: Contracts Detail (cap hit enrichment) ---")
    contracts = safe_load(IN_CONTRACTS, "contracts_detailed.csv")
    if contracts is not None and "player_id" in master.columns:
        # Filter out aggregate 'Total' rows and ensure year is numeric
        contracts = contracts[contracts["year"].astype(str) != "Total"].copy()
        contracts["year"] = pd.to_numeric(contracts["year"], errors="coerce")
        contracts = contracts.dropna(subset=["gsis_id", "year"])
        contracts["year"] = contracts["year"].astype(int)

        # Keep only the columns we need for Model 1
        contract_cols = [
            "gsis_id", "year",
            "cap_number", "cap_percent", "base_salary",
            "prorated_bonus", "roster_bonus", "guaranteed_salary",
            "option_bonus", "cash_paid",
        ]
        contract_cols = [c for c in contract_cols if c in contracts.columns]
        contracts = contracts[contract_cols].copy()

        # Aggregate to one row per player-season.
        # cap_number is duplicated across multiple rows for the same player-year
        # (OTC stores each contract component separately but repeats the total cap hit).
        # Use MAX for cap_number/cap_percent (the total is repeated, not additive).
        # Use SUM for salary components (base_salary, bonuses) as those are additive.
        sum_cols = ["base_salary", "prorated_bonus", "roster_bonus",
                    "guaranteed_salary", "option_bonus", "cash_paid"]
        max_cols = ["cap_number", "cap_percent"]
        agg_dict = {}
        for c in contract_cols:
            if c in {"gsis_id", "year"}:
                continue
            agg_dict[c] = "max" if c in max_cols else "sum"
        contracts = contracts.groupby(["gsis_id", "year"], as_index=False).agg(agg_dict)

        # Prefix columns
        rename_c = {c: f"otc_{c}" for c in contracts.columns if c not in {"gsis_id", "year"}}
        contracts = contracts.rename(columns=rename_c)
        contracts = dedupe_right(contracts, ["gsis_id", "year"], "contracts_detail")

        master["_season_int"] = pd.to_numeric(master["season"], errors="coerce").fillna(0).astype(int)
        contracts["year"] = contracts["year"].fillna(0).astype(int)

        before = len(master)
        master = pd.merge(
            master,
            contracts,
            left_on=["player_id", "_season_int"],
            right_on=["gsis_id", "year"],
            how="left",
            indicator=True,
        )
        master = master.drop(columns=["gsis_id", "year", "_season_int"], errors="ignore")
        master = report_merge(before, master, "contracts_detail (cap hit)")
        master = master.copy()

        # Fill existing cap_hit nulls from otc_cap_number (convert M to dollars)
        if "cap_hit" in master.columns and "otc_cap_number" in master.columns:
            # otc_cap_number is in millions; cap_hit is in dollars
            fill_mask = master["cap_hit"].isna() & master["otc_cap_number"].notna()
            master.loc[fill_mask, "cap_hit"] = master.loc[fill_mask, "otc_cap_number"] * 1_000_000
            print(f"  Filled {fill_mask.sum():,} additional cap_hit values from OTC contracts")

    # ------------------------------------------------------------------ #
    # 7. Cleanup and save
    # ------------------------------------------------------------------ #
    print("\n--- Cleanup ---")
    master = drop_dup_suffix_cols(master)

    # Deduplicate on player_id + season — master_unified itself has duplicates
    # from multi-source joins in the original pipeline. Keep the row with the
    # most non-null values for each player-season combination.
    id_col = "player_id" if "player_id" in master.columns else None
    season_col = "season" if "season" in master.columns else (
        "Season" if "Season" in master.columns else None
    )
    if id_col and season_col:
        before_dedup = len(master)
        # Score each row by number of non-null values, keep highest-scoring row
        master["_null_score"] = master.notna().sum(axis=1)
        master = master.sort_values("_null_score", ascending=False)
        master = master.drop_duplicates(subset=[id_col, season_col], keep="first")
        master = master.drop(columns=["_null_score"])
        master = master.sort_values([season_col, id_col]).reset_index(drop=True)
        print(f"  Deduped {before_dedup:,} -> {len(master):,} rows on {id_col}+{season_col}")

    master.to_csv(OUT_PATH, index=False)
    print(f"\nSaved: {OUT_PATH}")
    print(f"Final shape: {master.shape[0]:,} rows x {master.shape[1]} cols")
    print(f"\nColumn groups added:")
    pff_cols   = [c for c in master.columns if c.startswith("pff_")]
    ngs_cols   = [c for c in master.columns if c.startswith("ngs_")]
    draft_cols = [c for c in master.columns if c.startswith("draft_")]
    ncaa_cols  = [c for c in master.columns if c.startswith("ncaa_pff_")]
    print(f"  PFF columns:        {len(pff_cols)}")
    print(f"  NGS columns:        {len(ngs_cols)}")
    print(f"  Draft columns:      {len(draft_cols)}")
    print(f"  NCAA PFF columns:   {len(ncaa_cols)}")


if __name__ == "__main__":
    main()
