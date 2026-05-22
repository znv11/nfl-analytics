"""
NFL Analytics Pipeline — Master Run Script
==========================================
Runs all data collection and build scripts in the correct dependency order.

Run order:
  1.  pull_historical_extension.py   — nflverse core (1999-2024)
  2.  pull_2025_season.py            — 2025 season append
  3.  pull_nflverse_remaining_v2.py  — supplementary nflverse files
  4.  pull_pfr_advstats.py           — PFR advanced + ESPN team records
  5.  pull_external_free.py          — coaching records, spread lines
  6.  scrape_salary_cap.py           — OTC salary cap (web scrape, slow)
  7.  pull_pbp_epa.py                — Play-by-play EPA aggregation (slow)
  8.  pull_non_traditional.py        — RAS, RAE, conditions, contract year, etc.
  9.  build_master_v3.py             — NFL_Master_v3.csv (2012-2023, 461 cols)
 10.  build_master_2024_extension.py — NFL_2024_2025_extension.csv
 11.  build_master_unified.py        — NFL_Master_unified.csv (2012-2025)
 12.  build_pff_integrated.py        — wide-join NFL PFF files -> pff_nfl_integrated.csv
 13.  build_ngs_integrated.py        — combine NGS files -> ngs_integrated.csv
 14.  build_participation_aggregated.py — aggregate PBP participation to player-season
 15.  build_master_v4.py             — join PFF + NGS + college -> NFL_Master_v4.csv
 16.  build_master_v5.py             — build all-position roster-spine master -> NFL_Master_v5.csv

Usage:
  python3 scripts/pipeline.py                    # run all steps
  python3 scripts/pipeline.py --from 8          # start from step 8
  python3 scripts/pipeline.py --only 9 10       # run only steps 9 and 10
  python3 scripts/pipeline.py --skip 6 7        # skip slow scraping steps

Notes:
  - Step 6 (OTC scrape) takes ~15 min for a full run; cached files reused on re-run
  - Step 7 (PBP EPA) takes ~30 min first run; parquet cache reused after
  - Steps 1-5 are fast (~1-3 min each)
  - Re-running any step is safe — all scripts are idempotent
"""

import os
import sys
import subprocess
import argparse
import time

# Anchor to project root regardless of where this script is called from
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(PROJECT_ROOT)
SCRIPTS = os.path.join(PROJECT_ROOT, "scripts")

STEPS = [
    (1,  "pull_historical_extension.py",   "nflverse core datasets (1999–2024)"),
    (2,  "pull_2025_season.py",             "2025 season data append"),
    (3,  "pull_nflverse_remaining_v2.py",   "supplementary nflverse files"),
    (4,  "pull_pfr_advstats.py",            "PFR advanced stats + ESPN team records"),
    (5,  "pull_external_free.py",           "coaching records, spread/moneylines"),
    (6,  "scrape_salary_cap.py",            "OTC salary cap scrape (slow, ~15 min)"),
    (7,  "pull_pbp_epa.py",                 "PBP EPA aggregation (slow, ~30 min)"),
    (8,  "pull_non_traditional.py",         "RAS, RAE, conditions, contract year, draft capital"),
    (9,  "build_master_v3.py",              "build NFL_Master_v3.csv (2012–2023)"),
    (10, "build_master_2024_extension.py",  "build NFL_2024_2025_extension.csv"),
    (11, "build_master_unified.py",         "unify v3 + extension -> NFL_Master_unified.csv (2012-2025)"),
    (12, "build_pff_integrated.py",         "wide-join all NFL PFF files -> pff_nfl_integrated.csv"),
    (13, "build_ngs_integrated.py",         "combine NGS passing/rushing/receiving -> ngs_integrated.csv"),
    (14, "build_participation_aggregated.py", "aggregate PBP participation to player-season level"),
    (15, "build_master_v4.py",              "join PFF + NGS + college data -> NFL_Master_v4.csv"),
    (16, "build_master_v5.py",              "build all-position roster-spine master -> NFL_Master_v5.csv"),
]


def run_step(num, script, description):
    path = os.path.join(SCRIPTS, script)
    if not os.path.exists(path):
        print(f"\n[{num}] SKIP  {description} — script not found: {script}")
        return True

    print(f"\n{'='*65}")
    print(f"  Step {num}/{len(STEPS)}: {description}")
    print(f"  Script: {script}")
    print(f"{'='*65}")

    t0 = time.time()
    result = subprocess.run(
        [sys.executable, path],
        cwd=PROJECT_ROOT,
    )
    elapsed = time.time() - t0

    if result.returncode == 0:
        print(f"\n  ✅ Step {num} done ({elapsed:.0f}s)")
        return True
    else:
        print(f"\n  ❌ Step {num} FAILED (exit {result.returncode}, {elapsed:.0f}s)")
        return False


def main():
    parser = argparse.ArgumentParser(description="NFL Analytics Pipeline")
    parser.add_argument("--from", dest="from_step", type=int, default=1,
                        help="Start from this step number (default: 1)")
    parser.add_argument("--only", nargs="+", type=int, default=None,
                        help="Run only these step numbers")
    parser.add_argument("--skip", nargs="+", type=int, default=[],
                        help="Skip these step numbers")
    args = parser.parse_args()

    steps_to_run = []
    for num, script, desc in STEPS:
        if args.only is not None:
            if num not in args.only:
                continue
        else:
            if num < args.from_step:
                continue
            if num in args.skip:
                print(f"  [SKIP] Step {num}: {desc}")
                continue
        steps_to_run.append((num, script, desc))

    print(f"\nNFL Analytics Pipeline — {len(steps_to_run)} step(s) to run")
    print(f"Working directory: {PROJECT_ROOT}\n")

    failed = []
    for num, script, desc in steps_to_run:
        ok = run_step(num, script, desc)
        if not ok:
            failed.append((num, script))
            print(f"\n  Pipeline stopping at step {num}. Fix the error and re-run with --from {num}")
            break

    print(f"\n{'='*65}")
    if not failed:
        print("  ✅ Pipeline complete.")
    else:
        print(f"  ❌ Pipeline failed at step {failed[0][0]}: {failed[0][1]}")
    print(f"{'='*65}\n")


if __name__ == "__main__":
    main()
