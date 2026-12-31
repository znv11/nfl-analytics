"""
Build central DuckDB database from all CSV/Parquet files.

Why DuckDB:
  - Query any dataset with SQL from Python, R, JavaScript, Go, Java, or CLI
  - Reads CSV and Parquet natively — no loading step needed for analysis
  - Runs locally, no server required
  - If this product is ever acquired, the buyer's C++/Go/Java stack connects
    to the same .duckdb file via official client libraries without rewriting
    any data pipeline

Usage:
  python3 scripts/build_duckdb.py              # full rebuild
  python3 scripts/build_duckdb.py --table combine  # reload only the combine table

Output: data/master/sports_analytics.duckdb
"""

import os
import sys
import argparse
import duckdb
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).parent.parent
DB_PATH = PROJECT_ROOT / "data" / "master" / "sports_analytics.duckdb"

# ─────────────────────────────────────────────────────────────────
# TABLE REGISTRY
# Each entry: (table_name, glob_pattern_or_path, description)
# Add new entries here as new data sources are collected.
# ─────────────────────────────────────────────────────────────────
TABLES = [
    # nflverse
    ("player_stats_seasonal", "data/nflverse/player_stats_seasonal.csv", "Player season stats and fantasy points 1999-2024"),
    ("ngs_passing",        "data/nflverse/ngs_passing.csv",              "NGS: QB time to throw, CPOE, aggressiveness"),
    ("ngs_rushing",        "data/nflverse/ngs_rushing.csv",              "NGS: RB rush efficiency, yards over expected"),
    ("ngs_receiving",      "data/nflverse/ngs_receiving.csv",            "NGS: WR/TE separation, YAC above expected"),
    ("participation",      "data/nflverse/pbp_participation.csv",        "Play-level routes, coverage, personnel 2016-2025"),
    ("contracts_detail",   "data/contracts/contracts_detailed.csv",      "Per-year cap hits and salary components"),
    ("contracts_summary",  "data/contracts/contracts_summary.csv",       "Per-contract APY, total value, guaranteed"),
    ("injuries_weekly",    "data/nflverse/injuries_weekly.csv",          "Weekly Q/D/O/IR designations 2009-2025"),
    ("rosters_weekly",     "data/nflverse/rosters_weekly.csv",           "Week-by-week roster status 2002-2025"),
    ("snap_counts",        "data/nflverse/snap_counts_weekly.csv",       "Weekly snap counts 2012-2025"),
    ("depth_charts",       "data/nflverse/depth_charts.csv",             "Weekly depth charts 2012-2024"),
    ("player_ids",         "data/nflverse/player_ids_crossref.csv",      "35-system ID crossref table"),
    ("combine",            "data/nflverse/combine.csv",                  "NFL Combine measurables 2000-2024"),
    ("schedules",          "data/nflverse/schedules.csv",                "Game schedules with venue/surface"),
    ("nfl_draft_picks",    "data/nflverse/nfl_draft_picks.csv",          "Draft picks with CFB API IDs"),
    ("qbr",                "data/nflverse/qbr.csv",                      "ESPN QBR 2006-2024"),
    ("players_meta",       "data/nflverse/players_metadata.csv",         "Player bio data"),
    ("draft_values",       "data/nflverse/draft_values.csv",             "Pick value models (Stuart, OTC, PFF)"),

    # College football
    ("cfb_player_stats",   "data/external/college/player_season_stats.csv",  "College player stats 2004-2024"),
    ("cfb_recruiting",     "data/external/college/recruiting_players.csv",   "HS recruiting ratings 2000-2024"),
    ("cfb_team_stats",     "data/external/college/team_season_stats.csv",    "College team stats 2004-2024"),
    ("cfb_usage",          "data/external/college/player_usage.csv",         "College snap share 2013-2024"),
    ("cfb_ppa",            "data/external/college/player_ppa_season.csv",    "College EPA by player 2013-2024"),
    ("cfb_draft_picks",    "data/external/college/draft_picks.csv",          "CFB->NFL player ID bridge"),
    ("cfb_transfers",      "data/external/college/transfer_portal.csv",      "Transfer portal 2019-2024"),
    ("cfb_games",          "data/external/college/games.csv",                "College game results 2004-2024"),
    ("cfb_advanced",       "data/external/college/team_advanced_stats.csv",  "College advanced team metrics"),
    ("cfb_talent",         "data/external/college/team_talent.csv",          "Program talent composite"),
    ("cfb_recruiting_rank","data/external/college/recruiting_team_rankings.csv", "Team recruiting class rankings"),

    # External
    ("elo_ratings",        "data/external/fivethirtyeight/nfl_elo_games.csv", "538 Elo ratings 1920-present"),
    ("sleeper_players",    "data/external/sleeper_players.csv",              "Player metadata + depth chart"),
    ("fantasy_adp",        "data/external/recruiting/fantasy_adp_2015-2024.csv", "Fantasy ADP 2015-2024"),
]


def load_table(conn, name, path_str, desc, force=False):
    full_path = PROJECT_ROOT / path_str
    if not full_path.exists():
        print(f"  [SKIP] {name} — file not found: {path_str}")
        return False

    # Check if table already exists and skip unless forced
    exists = conn.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]
    ).fetchone()[0]

    if exists and not force:
        rows = conn.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
        print(f"  [EXISTS] {name} ({rows:,} rows) — use --force to reload")
        return True

    # Drop and recreate
    conn.execute(f'DROP TABLE IF EXISTS "{name}"')

    ext = full_path.suffix.lower()
    if ext == ".csv":
        conn.execute(f"""
            CREATE TABLE "{name}" AS
            SELECT * FROM read_csv_auto('{full_path}', ignore_errors=true)
        """)
    elif ext in (".parquet", ".pq"):
        conn.execute(f"""
            CREATE TABLE "{name}" AS
            SELECT * FROM read_parquet('{full_path}')
        """)
    else:
        print(f"  [SKIP] {name} — unsupported format: {ext}")
        return False

    rows = conn.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
    print(f"  ✅ {name} — {rows:,} rows  ({desc})")
    return True


def build_views(conn):
    """Create convenience views that join commonly used tables."""
    # One row per player-season: box score stats + NGS passing. No PFF inputs.
    conn.execute("DROP VIEW IF EXISTS v_player_season")
    conn.execute("DROP VIEW IF EXISTS v_player_season_v5")
    conn.execute("""
        CREATE VIEW v_player_season AS
        SELECT
            m.display_name AS player_name,
            m.position,
            s.*,
            n.avg_time_to_throw AS ngs_time_to_throw,
            n.aggressiveness    AS ngs_aggressiveness,
            n.completion_percentage_above_expectation AS ngs_cpoe
        FROM player_stats_seasonal s
        LEFT JOIN (
            SELECT gsis_id, any_value(display_name) AS display_name, any_value(position) AS position
            FROM players_meta WHERE gsis_id IS NOT NULL GROUP BY gsis_id
        ) m ON s.player_id = m.gsis_id
        LEFT JOIN ngs_passing n
            ON s.player_id = n.player_gsis_id
            AND s.season = n.season
            AND n.week = 0
            AND n.season_type = 'REG'
            AND s.season_type = 'REG'
    """)
    print("  ✅ view: v_player_season (season stats + NGS passing)")


def main():
    parser = argparse.ArgumentParser(description="Build DuckDB from all data files")
    parser.add_argument("--table", nargs="+", help="Reload only these table names")
    parser.add_argument("--force", action="store_true", help="Force reload all tables")
    parser.add_argument("--views-only", action="store_true", help="Only rebuild views")
    args = parser.parse_args()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(DB_PATH))
    print(f"\nDuckDB: {DB_PATH}")
    print(f"Mode: {'views only' if args.views_only else 'full build'}")
    print("=" * 60)

    if not args.views_only:
        loaded, skipped = 0, 0
        for name, path_str, desc in TABLES:
            if args.table and name not in args.table:
                continue
            ok = load_table(conn, name, path_str, desc, force=args.force)
            if ok:
                loaded += 1
            else:
                skipped += 1

        print(f"\n  {loaded} tables loaded, {skipped} skipped")

    print("\nBuilding views...")
    try:
        build_views(conn)
    except Exception as e:
        print(f"  [WARN] Could not build views: {e}")

    conn.close()
    db_size_mb = DB_PATH.stat().st_size / 1024 / 1024
    print(f"\nDone. Database: {DB_PATH} ({db_size_mb:.1f} MB)")
    print("\nQuery from Python:")
    print("  import duckdb")
    print(f"  conn = duckdb.connect('{DB_PATH}')")
    print("  conn.execute('SELECT * FROM v_player_season LIMIT 5').df()")
    print("\nQuery from CLI:")
    print(f"  duckdb {DB_PATH} -c \"SELECT * FROM v_player_season LIMIT 5\"")


if __name__ == "__main__":
    main()
