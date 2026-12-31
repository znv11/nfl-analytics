"""
Download college data from CollegeFootballData.com.

Needs CFB_API_KEY in .env (free key from collegefootballdata.com). A full run makes about 230 calls;
the free plan has a monthly limit. Saves to data/external/college/.

  python3 scripts/pull_college_football.py                              # everything
  python3 scripts/pull_college_football.py --only games transfer_portal # only these
"""

import argparse
import os
import sys
import time

import pandas as pd
from dotenv import load_dotenv

from download_utils import EXTERNAL, LAST_SEASON, ROOT, fail, finish, get, save_table

BASE = "https://api.collegefootballdata.com"
OUT = os.path.join(EXTERNAL, "college")

# file name: (endpoint, first year, season column, extra query)
TABLES = {
    "player_season_stats": ("/stats/player/season", 2004, "season", {}),
    "team_season_stats": ("/stats/season", 2004, "season", {}),
    "team_advanced_stats": ("/stats/season/advanced", 2004, "season", {}),
    "games": ("/games", 2004, "season", {}),
    "game_ppa": ("/ppa/games", 2013, "season", {}),
    "player_ppa_season": ("/ppa/players/season", 2013, "season", {}),
    "player_usage": ("/player/usage", 2013, "season", {}),
    "returning_production": ("/player/returning", 2014, "season", {}),
    "transfer_portal": ("/player/portal", 2021, "season", {}),
    "recruiting_players": ("/recruiting/players", 2000, "recruit_year", {"classification": "HighSchool"}),
    "recruiting_team_rankings": ("/recruiting/teams", 2000, "year", {}),
    "team_talent": ("/talent", 2015, "year", {}),
    "draft_picks": ("/draft/picks", 2000, "draft_year", {}),
}


def shape(name, rows, year):
    """Match each response to the column names used in the local files."""
    if name == "game_ppa":
        return pd.json_normalize(rows)
    if name == "team_advanced_stats":
        return pd.json_normalize(rows, sep="_", max_level=1)
    if name == "player_ppa_season":
        df = pd.json_normalize(rows, sep="_")
        return df.rename(columns=lambda c: c.replace("averagePPA_", "avg_ppa_").replace("totalPPA_", "total_ppa_"))
    df = pd.DataFrame(rows)
    if name == "recruiting_players":
        df["recruit_year"] = year
    if name == "draft_picks":
        df["draft_year"] = year
    return df


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=list(TABLES), help="run only these downloads")
    names = parser.parse_args().only or list(TABLES)

    load_dotenv(os.path.join(ROOT, ".env"))
    key = os.getenv("CFB_API_KEY")
    if not key:
        sys.exit("CFB_API_KEY is not set. Get a free key at collegefootballdata.com and add it to .env")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}

    for i, name in enumerate(names, 1):
        endpoint, first, season_col, extra = TABLES[name]
        print(f"\n[{i}/{len(names)}] {name}")
        frames = []
        for year in range(first, LAST_SEASON + 1):
            try:
                rows = get(BASE + endpoint, headers=headers, params={"year": year, **extra}).json()
                if rows:
                    frames.append(shape(name, rows, year))
            except Exception as e:
                fail(f"{name} {year}", e)
            time.sleep(0.2)
        table = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        save_table(table, os.path.join(OUT, f"{name}.csv"), season_col)
    finish("college")


if __name__ == "__main__":
    main()
