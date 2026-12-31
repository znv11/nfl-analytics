"""
Download the smaller free sources and build coach records.

  - ESPN team records (only seasons missing locally, plus the latest one)
  - Betting win totals and spreads. These sources stopped updating in 2021 and 2020
  - Sleeper player list
  - Coach records, worked out from data/nflverse/schedules.csv (run pull_nflverse.py first)

Saves to data/external/. FiveThirtyEight took its Elo files offline, so the local copies in
data/external/fivethirtyeight/ can't be downloaded again.
"""

import os
import time

import pandas as pd

from download_utils import EXTERNAL, LAST_SEASON, NFLVERSE, fail, finish, get, read_url, save_table

ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams"
RAW = "https://raw.githubusercontent.com/"


def ext(df, name, **kwargs):
    return save_table(df, os.path.join(EXTERNAL, f"{name}.csv"), **kwargs)


def espn_records():
    path = os.path.join(EXTERNAL, "espn_team_records.csv")
    have = set(pd.read_csv(path, usecols=["season"])["season"]) if os.path.exists(path) else set()
    seasons = [y for y in range(2002, LAST_SEASON + 1) if y not in have or y == LAST_SEASON]
    teams = get(ESPN).json()["sports"][0]["leagues"][0]["teams"]
    rows = []
    for season in seasons:
        for team in (t["team"] for t in teams):
            data = get(f"{ESPN}/{team['id']}", params={"enable": "record", "season": season}).json()
            row = {"season": season, "team": team["abbreviation"], "team_name": team["displayName"]}
            for record in data.get("team", {}).get("record", {}).get("items", []):
                for stat in record.get("stats", []):
                    row[f"{record.get('type', '')}_{stat['name']}"] = stat["value"]
            rows.append(row)
            time.sleep(0.15)
    # ESPN leaves out some stats, such as total_clincher, for some seasons.
    ext(pd.DataFrame(rows), "espn_team_records", optional=("total_clincher",))


def betting_lines():
    totals = read_url(RAW + "mrcaseb/nfl-data/master/data/nfl_lines_odds.csv.gz")
    totals = totals[totals["game_id"].notna()].copy()
    totals["season"] = totals["game_id"].str[:4].astype(int)
    ext(totals, "historical_win_totals")
    save_table(totals[totals["season"] >= 2012], os.path.join(NFLVERSE, "win_totals.csv"))
    ext(read_url(RAW + "nflverse/nfldata/master/data/sc_lines.csv"), "historical_sc_lines")


def sleeper():
    path = os.path.join(EXTERNAL, "sleeper_players.csv")
    players = pd.DataFrame(get("https://api.sleeper.app/v1/players/nfl").json().values())
    if os.path.exists(path):
        columns = list(pd.read_csv(path, nrows=0).columns)
        players = players[[c for c in columns if c in players.columns]]
    ext(players, "sleeper_players")


def coaches():
    games = pd.read_csv(os.path.join(NFLVERSE, "schedules.csv"), low_memory=False)
    sides = []
    for side, other in (("home", "away"), ("away", "home")):
        df = games[["season", "week", "game_type", f"{side}_team", f"{side}_coach",
                    f"{side}_score", f"{other}_score"]].copy()
        df.columns = ["season", "week", "game_type", "team", "coach", "pts_for", "pts_against"]
        sides.append(df)
    log = pd.concat(sides, ignore_index=True).dropna(subset=["coach", "pts_for", "pts_against"])
    log["win"] = log["pts_for"] > log["pts_against"]
    ext(log, "coach_game_log")
    ext(log[["season", "team", "coach"]].drop_duplicates(), "coaches_from_schedules")

    # Ties count as games but not as wins or losses.
    regular = log[log["game_type"] == "REG"].assign(loss=lambda d: d["pts_for"] < d["pts_against"])
    by_season = regular.groupby(["coach", "team", "season"]).agg(
        games=("win", "count"), wins=("win", "sum"), losses=("loss", "sum")).reset_index()
    by_season["win_pct"] = by_season["wins"] / by_season["games"]
    ext(by_season, "coach_season_records")
    career = regular.groupby("coach").agg(
        career_games=("win", "count"), career_wins=("win", "sum"), career_losses=("loss", "sum")).reset_index()
    career["career_win_pct"] = career["career_wins"] / career["career_games"]
    ext(career, "coach_career_records")


def main():
    steps = (espn_records, betting_lines, sleeper, coaches)
    for i, step in enumerate(steps, 1):
        print(f"\n[{i}/{len(steps)}] {step.__name__}")
        try:
            step()
        except Exception as e:
            fail(step.__name__, e)
    finish("external")


if __name__ == "__main__":
    main()
