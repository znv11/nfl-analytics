"""
Download the nflverse files, straight from the nflverse release pages.

Saves to data/nflverse/ and data/contracts/. Covers 1999 (or the first year available) through
LAST_SEASON in download_utils.py. Takes a few minutes.

  python3 scripts/pull_nflverse.py                       # everything
  python3 scripts/pull_nflverse.py --only schedules ngs  # only these
"""

import argparse
import os

import numpy as np
import pandas as pd

from download_utils import (LAST_SEASON, NFLVERSE, NFLVERSE_URL, ROOT, fail, finish, read_url,
                            save_table)

RAW = "https://raw.githubusercontent.com/"


def release(path, **kwargs):
    return read_url(NFLVERSE_URL + path, **kwargs)


def by_year(path, first):
    """One file per season. A season that fails is reported and its old rows are kept."""
    frames = []
    for year in range(first, LAST_SEASON + 1):
        try:
            df = release(path.format(year))
            if "season" not in df.columns:
                df["season"] = year
            frames.append(df)
        except Exception as e:
            fail(path.format(year), e)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def through_last(df, first=0):
    return df[df["season"].between(first, LAST_SEASON)]


def nv(df, name):
    return save_table(df, os.path.join(NFLVERSE, f"{name}.csv"))


def schedules():
    nv(through_last(release("schedules/games.csv")), "schedules")


STATS_RENAME = {
    "team": "recent_team", "passing_interceptions": "interceptions",
    "sacks_suffered": "sacks", "sack_yards_lost": "sack_yards",
}


def convert_new_stats(df, columns):
    """Match nflverse's current weekly stats to its older format, which stopped after 2024."""
    df = df.rename(columns=STATS_RENAME)
    # The old format only lists players with an offensive stat.
    use = ["attempts", "carries", "targets", "sacks", "special_teams_tds"]
    df = df[(df[use].fillna(0) != 0).any(axis=1)].copy()
    df["sack_yards"] = df["sack_yards"].abs()
    return df.reindex(columns=columns)


def weekly_stats():
    old = pd.concat([release(f"player_stats/player_stats_{y}.parquet") for y in range(1999, 2025)],
                    ignore_index=True)
    new = [convert_new_stats(release(f"stats_player/stats_player_week_{y}.parquet"), old.columns)
           for y in range(2025, LAST_SEASON + 1)]
    return pd.concat([old, *new], ignore_index=True)


def seasonal_stats(weekly):
    """Regular-season totals and team shares, using the same formulas as nfl_data_py."""
    d = weekly[weekly["season_type"] == "REG"]
    key = ["recent_team", "season", "week"]
    team_cols = {
        "attempts": "atts", "passing_yards": "p_yds", "passing_tds": "p_tds",
        "passing_air_yards": "p_ayds", "passing_yards_after_catch": "p_yac",
        "passing_first_downs": "p_fds", "fantasy_points_ppr": "ppr_pts",
    }
    team = d.groupby(key)[list(team_cols)].sum().rename(columns=team_cols).reset_index()
    own = ["targets", "receiving_yards", "receiving_tds", "receiving_air_yards",
           "receiving_yards_after_catch", "receiving_first_downs", "fantasy_points_ppr"]
    s = d[["player_id", *key, *own]].merge(team, on=key, how="left").fillna(0)
    s = s.groupby(["player_id", "season"])[own + list(team_cols.values())].sum().reset_index()
    s["tgt_sh"] = s["targets"] / s["atts"]
    s["ay_sh"] = s["receiving_air_yards"] / s["p_ayds"]
    s["yac_sh"] = s["receiving_yards_after_catch"] / s["p_yac"]
    s["wopr"] = s["tgt_sh"] * 1.5 + s["ay_sh"] * 0.8
    s["ry_sh"] = s["receiving_yards"] / s["p_yds"]
    s["rtd_sh"] = s["receiving_tds"] / s["p_tds"]
    s["rfd_sh"] = s["receiving_first_downs"] / s["p_fds"]
    s["rtdfd_sh"] = (s["receiving_tds"] + s["receiving_first_downs"]) / (s["p_tds"] + s["p_fds"])
    s["dom"] = (s["ry_sh"] + s["rtd_sh"]) / 2
    s["w8dom"] = s["ry_sh"] * 0.8 + s["rtd_sh"] * 0.2
    s["yptmpa"] = s["receiving_yards"] / s["atts"]
    s["ppr_sh"] = s["fantasy_points_ppr"] / s["ppr_pts"]
    shares = ["tgt_sh", "ay_sh", "yac_sh", "wopr", "ry_sh", "rtd_sh", "rfd_sh", "rtdfd_sh",
              "dom", "w8dom", "yptmpa", "ppr_sh"]
    ids = ["player_id", "season", "season_type"]
    total = d.drop(columns=["recent_team", "week"]).groupby(ids).sum(numeric_only=True).reset_index()
    games = d.groupby(["player_id", "season"]).size().rename("games").reset_index()
    out = total.merge(games, on=["player_id", "season"])
    # The weekly file has its own wopr column, so the merge adds _x and _y as nfl_data_py does.
    out = out.merge(s[["player_id", "season", *shares]], on=["player_id", "season"], how="left")
    return out.replace([np.inf, -np.inf], np.nan)


def player_stats():
    weekly = weekly_stats()
    nv(weekly, "player_stats_weekly")
    nv(seasonal_stats(weekly), "player_stats_seasonal")


def rosters():
    r = by_year("weekly_rosters/roster_weekly_{}.parquet", 2002)
    r = r.rename(columns={"full_name": "player_name", "gsis_id": "player_id"})
    games = release("schedules/games.csv")
    games["gameday"] = pd.to_datetime(games["gameday"])
    week = games.groupby(["season", "week"])["gameday"].min().rename("week_date").reset_index()
    r = r.merge(week, on=["season", "week"], how="left")
    born = pd.to_datetime(r["birth_date"], errors="coerce")
    r["age"] = ((r["week_date"] - born).dt.days / 365.25).round(3)
    r = r.drop(columns="week_date")
    nv(r, "rosters_weekly")
    nv(r[r["season"] >= 2012], "rosters")


def injuries():
    df = by_year("injuries/injuries_{}.parquet", 2009)
    nv(df, "injuries_weekly")
    nv(df[df["season"] >= 2012], "injuries")


def ngs():
    for kind in ("passing", "rushing", "receiving"):
        nv(through_last(release(f"nextgen_stats/ngs_{kind}.parquet")), f"ngs_{kind}")


def pfr():
    for kind in ("pass", "rush", "rec", "def"):
        nv(through_last(release(f"pfr_advstats/advstats_season_{kind}.parquet")), f"pfr_seasonal_{kind}")
        nv(by_year("pfr_advstats/advstats_week_" + kind + "_{}.parquet", 2018), f"pfr_weekly_{kind}")


def snaps():
    nv(by_year("snap_counts/snap_counts_{}.parquet", 2012), "snap_counts")


def depth_charts():
    """The format changed in 2025, so newer seasons are kept in their own files."""
    old = [release(f"depth_charts/depth_charts_{y}.parquet") for y in range(2001, 2025)]
    nv(pd.concat(old, ignore_index=True), "depth_charts")
    for year in range(2025, LAST_SEASON + 1):
        df = release(f"depth_charts/depth_charts_{year}.parquet").assign(season=year)
        nv(df, f"depth_charts_{year}")


def participation():
    nv(by_year("pbp_participation/pbp_participation_{}.parquet", 2016), "pbp_participation")


def ftn():
    nv(by_year("ftn_charting/ftn_charting_{}.parquet", 2022), "ftn_charting")


def draft():
    nv(through_last(release("draft_picks/draft_picks.parquet"), 2000), "draft_picks")
    nv(through_last(release("combine/combine.parquet"), 2000), "combine")
    values = read_url(RAW + "nflverse/nfldata/master/data/draft_values.csv")
    nv(values.drop(columns=["pff"], errors="ignore"), "draft_values")


def qbr():
    nv(through_last(release("espn_data/qbr_season_level.parquet")), "espn_qbr_season")
    nv(through_last(release("espn_data/qbr_week_level.parquet")), "espn_qbr_weekly")


def officials():
    df = release("officials/officials.parquet")
    df = df.rename(columns={"official_name": "name", "position": "off_pos"})
    nv(through_last(df, 2015), "officials")


def players():
    nv(release("players/players.parquet"), "players_ref")
    nv(read_url(RAW + "dynastyprocess/data/master/files/db_playerids.csv"), "player_ids_crosswalk")
    nv(read_url("https://github.com/nflverse/nflfastR-data/raw/master/teams_colors_logos.csv"), "team_desc")


def contracts():
    df = release("contracts/historical_contracts.parquet").rename(columns={"season_history": "cols"})
    df = df.drop(columns="contract_history", errors="ignore")
    nv(df, "contracts")
    out = os.path.join(ROOT, "data", "contracts")
    save_table(df.drop(columns="cols"), os.path.join(out, "contracts_summary.csv"))
    # One row per contract year.
    rows = df[df["cols"].notna()].explode("cols").dropna(subset=["cols"])
    years = pd.DataFrame(rows["cols"].tolist()).rename(columns={"team": "team.1"})
    detail = pd.concat([rows.drop(columns="cols").reset_index(drop=True), years], axis=1)
    save_table(detail, os.path.join(out, "contracts_detailed.csv"))


STEPS = {f.__name__: f for f in (
    schedules, player_stats, rosters, injuries, ngs, pfr, snaps, depth_charts, participation, ftn,
    draft, qbr, officials, players, contracts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=list(STEPS), help="run only these downloads")
    names = parser.parse_args().only or list(STEPS)
    for i, name in enumerate(names, 1):
        print(f"\n[{i}/{len(names)}] {name}")
        try:
            STEPS[name]()
        except Exception as e:
            fail(name, e)
    finish("nflverse")


if __name__ == "__main__":
    main()
