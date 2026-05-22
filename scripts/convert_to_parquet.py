"""
Convert large CSV files to Parquet format.

Why Parquet:
  - 5-30x faster reads vs CSV for analytical queries
  - Columnar storage: reading 10 cols from a 600-col table
    only scans those 10 cols — huge speed gain
  - Lossless compression: typically 3-5x smaller than CSV
  - Readable by Python (pandas/pyarrow), R (arrow), DuckDB, Spark,
    Snowflake, BigQuery, and every other analytics tool
  - Native type preservation (no string-to-float guessing on read)

Target files: large CSVs that are re-read frequently during model building.
The originals are kept — Parquet versions are stored alongside them.

Usage:
  python3 scripts/convert_to_parquet.py           # convert all
  python3 scripts/convert_to_parquet.py --file participation  # one file
"""

import argparse
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).parent.parent

# ─────────────────────────────────────────────────────────────────
# FILES TO CONVERT
# Add entries here as new large CSVs are added to the project.
# Format: (label, csv_path, parquet_path, read_kwargs)
# read_kwargs: any pd.read_csv options (dtype, parse_dates, etc.)
# ─────────────────────────────────────────────────────────────────
CONVERSIONS = [
    (
        "participation",
        "data/nflverse/pbp_participation.csv",
        "data/nflverse/pbp_participation.parquet",
        {},
    ),
    (
        "rosters_weekly",
        "data/nflverse/rosters_weekly.csv",
        "data/nflverse/rosters_weekly.parquet",
        {},
    ),
    (
        "cfb_drives",
        "data/external/college/drives.csv",
        "data/external/college/drives.parquet",
        {},
    ),
    (
        "cfb_player_stats",
        "data/external/college/player_season_stats.csv",
        "data/external/college/player_season_stats.parquet",
        {},
    ),
    (
        "snap_counts",
        "data/nflverse/snap_counts_weekly.csv",
        "data/nflverse/snap_counts_weekly.parquet",
        {},
    ),
    (
        "depth_charts",
        "data/nflverse/depth_charts.csv",
        "data/nflverse/depth_charts.parquet",
        {},
    ),
    (
        "contracts_detail",
        "data/contracts/contracts_detailed.csv",
        "data/contracts/contracts_detailed.parquet",
        {},
    ),
    (
        "injuries_weekly",
        "data/nflverse/injuries_weekly.csv",
        "data/nflverse/injuries_weekly.parquet",
        {},
    ),
    (
        "ncaa_offense_summary",
        "data/pff/ncaa_offense_summary.csv",
        "data/pff/ncaa_offense_summary.parquet",
        {},
    ),
    (
        "ncaa_defense_summary",
        "data/pff/ncaa_defense_summary.csv",
        "data/pff/ncaa_defense_summary.parquet",
        {},
    ),
    (
        "ncaa_offense_blocking",
        "data/pff/ncaa_offense_blocking.csv",
        "data/pff/ncaa_offense_blocking.parquet",
        {},
    ),
    (
        "master_unified",
        "data/master/NFL_Master_unified.csv",
        "data/master/NFL_Master_unified.parquet",
        {},
    ),
]


def convert(label, csv_path, parquet_path, read_kwargs, force=False):
    src = PROJECT_ROOT / csv_path
    dst = PROJECT_ROOT / parquet_path

    if not src.exists():
        print(f"  [SKIP] {label} — CSV not found: {csv_path}")
        return

    if dst.exists() and not force:
        src_mb = src.stat().st_size / 1024 / 1024
        dst_mb = dst.stat().st_size / 1024 / 1024
        print(f"  [EXISTS] {label} — {dst_mb:.1f} MB (was {src_mb:.1f} MB). Use --force to redo.")
        return

    print(f"  Converting {label}...")
    src_mb = src.stat().st_size / 1024 / 1024

    df = pd.read_csv(src, low_memory=False, **read_kwargs)
    table = pa.Table.from_pandas(df)
    pq.write_table(table, dst, compression="snappy")

    dst_mb = dst.stat().st_size / 1024 / 1024
    ratio = src_mb / dst_mb if dst_mb > 0 else 0
    print(f"  ✅ {label}: {src_mb:.1f} MB → {dst_mb:.1f} MB ({ratio:.1f}x smaller)")


def main():
    parser = argparse.ArgumentParser(description="Convert large CSVs to Parquet")
    parser.add_argument("--file", nargs="+", help="Convert only these labels")
    parser.add_argument("--force", action="store_true", help="Overwrite existing parquet files")
    args = parser.parse_args()

    print(f"\nParquet conversion — project root: {PROJECT_ROOT}")
    print("=" * 60)

    for label, csv_path, parquet_path, read_kwargs in CONVERSIONS:
        if args.file and label not in args.file:
            continue
        convert(label, csv_path, parquet_path, read_kwargs, force=args.force)

    print("\nDone. Parquet files can be read with:")
    print("  pd.read_parquet('path/to/file.parquet')  # Python")
    print("  arrow::read_parquet('path/to/file.parquet')  # R")
    print("  SELECT * FROM read_parquet('path/to/file.parquet')  # DuckDB SQL")


if __name__ == "__main__":
    main()
