"""
NFL Analytics Pipeline
======================
Runs the data pulls and builds in dependency order. Every step uses open data.

Usage:
  python3 scripts/pipeline.py --list            # show the steps
  python3 scripts/pipeline.py                   # run all steps
  python3 scripts/pipeline.py --from 6          # start from step 6
  python3 scripts/pipeline.py --only 9 10      # run only these steps
  python3 scripts/pipeline.py --skip 4          # skip a step

Notes:
  - Steps 1-4 download data. They keep the old rows if a download is missing or too short, and
    stop the pipeline if one fails.
  - Step 4 needs CFB_API_KEY in .env (free key from collegefootballdata.com).
  - The 2026 preview is separate: run pull_2026_preview.py, pull_2026_web_preview.py and then
    build_team_schedule_context_2026_v1.py before step 10. The web one reads public pages, so
    check each site's terms first.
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
    (1,  "pull_nflverse.py",                  "nflverse files, 1999 onwards"),
    (2,  "pull_pbp_epa.py",                   "play-by-play EPA totals"),
    (3,  "pull_external_free.py",             "team records, betting lines, coaches"),
    (4,  "pull_college_football.py",          "college stats and recruiting (needs CFB_API_KEY)"),
    (5,  "pull_non_traditional.py",           "birth dates, weather, contract years, draft value"),
    (6,  "build_ngs_integrated.py",           "combine Next Gen Stats files"),
    (7,  "build_participation_aggregated.py", "participation by player-season"),
    (8,  "build_college_features.py",         "recruiting and college features per player"),
    (9,  "build_player_index.py",             "player index, seasons, availability risk"),
    (10, "build_2026_preview_index.py",       "2026 preview index"),
    (11, "build_duckdb.py --force",           "DuckDB database"),
]


def run_step(num, script, description):
    name, *extra = script.split()
    path = os.path.join(SCRIPTS, name)
    if not os.path.exists(path):
        print(f"\n[{num}] Script not found: {script}")
        return False

    print(f"\n{'='*65}")
    print(f"  Step {num}/{len(STEPS)}: {description}")
    print(f"  Script: {script}")
    print(f"{'='*65}")

    t0 = time.time()
    result = subprocess.run(
        [sys.executable, path, *extra],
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
    parser.add_argument("--list", action="store_true", help="Show the steps and exit")
    args = parser.parse_args()

    if args.list:
        for num, script, desc in STEPS:
            print(f"{num:>3}  {script:<36} {desc}")
        return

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
        sys.exit(1)
    print(f"{'='*65}\n")


if __name__ == "__main__":
    main()
