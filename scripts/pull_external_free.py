"""
Pull all free external NFL data sources not available via nfl_data_py.

Sources:
  1. FiveThirtyEight QB-adjusted ELO (GitHub raw CSV, all seasons)
  2. Pro Football Reference — coach records (Wikipedia scrape)
  3. ESPN API — team-level ratings (unofficial, no key needed)
  4. armchairanalysis/nflverse GitHub — historical team standings
  5. Pro Football Reference coaching data (pfr.com)

Saves to data/external/
"""

import os
import time
import warnings
import requests
import pandas as pd
from io import StringIO

warnings.filterwarnings("ignore")

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "external")
os.makedirs(OUT, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def save(df, name):
    path = os.path.join(OUT, f"{name}.csv")
    df.to_csv(path, index=False)
    print(f"  ✅ {name}.csv — {len(df):,} rows x {df.shape[1]} cols")
    return df


def fetch(url, label=""):
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        return r
    except Exception as e:
        print(f"  [ERROR] {label}: {e}")
        return None


# ── 1. FiveThirtyEight QB-Adjusted ELO ───────────────────────────────────────
print("\n[1/6] FiveThirtyEight QB-adjusted ELO ...")
FTE_ELO_URL = (
    "https://raw.githubusercontent.com/fivethirtyeight/data/master/"
    "nfl-elo/nfl_elo.csv"
)
FTE_ELO_LATEST = (
    "https://raw.githubusercontent.com/fivethirtyeight/data/master/"
    "nfl-elo/nfl_elo_latest.csv"
)
try:
    r = fetch(FTE_ELO_URL, "FiveThirtyEight ELO")
    if r:
        elo = pd.read_csv(StringIO(r.text))
        elo_recent = elo[elo["season"] >= 2000]
        save(elo_recent, "fte_elo")
        print(f"  Seasons: {elo_recent['season'].min()}–{elo_recent['season'].max()}")
        print(f"  Cols: {list(elo.columns)}")
except Exception as e:
    print(f"  [ERROR] {e}")

time.sleep(1.5)

# Latest season file (includes QB ELO adjustment)
try:
    r = fetch(FTE_ELO_LATEST, "FTE ELO latest")
    if r:
        elo_latest = pd.read_csv(StringIO(r.text))
        save(elo_latest, "fte_elo_latest")
        print(f"  Latest cols: {list(elo_latest.columns)}")
except Exception as e:
    print(f"  [ERROR] {e}")

time.sleep(1.5)

# ── 2. ESPN API — Team Season Records & Standings ─────────────────────────────
print("\n[2/6] ESPN API — Team standings & records ...")
ESPN_BASE = "https://site.api.espn.com/apis/v2/sports/football/nfl"

standings_rows = []
for year in range(2012, 2025):
    url = f"{ESPN_BASE}/standings?season={year}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        data = r.json()
        for group in data.get("children", []):
            conf = group.get("name", "")
            for subgroup in group.get("children", []):
                div = subgroup.get("name", "")
                for entry in subgroup.get("standings", {}).get("entries", []):
                    team_data = entry.get("team", {})
                    abbr = team_data.get("abbreviation", "")
                    stats_dict = {s["name"]: s["value"] for s in entry.get("stats", [])}
                    row = {
                        "season": year,
                        "conference": conf,
                        "division": div,
                        "team": abbr,
                        **stats_dict,
                    }
                    standings_rows.append(row)
        time.sleep(0.3)
    except Exception as e:
        print(f"  [WARN] {year}: {e}")

if standings_rows:
    standings = pd.DataFrame(standings_rows)
    save(standings, "espn_team_standings")
    print(f"  Cols: {list(standings.columns[:15])}")
else:
    print("  [ERROR] No standings data retrieved")

time.sleep(1.0)

# ── 3. ESPN API — Head Coaches per Team per Season ───────────────────────────
print("\n[3/6] ESPN API — Head coaches ...")
coach_rows = []

# Get current team list
try:
    r = requests.get(f"{ESPN_BASE}/teams", headers=HEADERS, timeout=20)
    r.raise_for_status()
    teams_data = r.json().get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", [])
    team_ids = [(t["team"]["id"], t["team"]["abbreviation"]) for t in teams_data]
    print(f"  Found {len(team_ids)} teams")
except Exception as e:
    print(f"  [WARN] Could not fetch team list: {e}")
    team_ids = []

for team_id, team_abbr in team_ids:
    for year in range(2012, 2025):
        url = f"{ESPN_BASE}/teams/{team_id}/coaches?season={year}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            coaches = r.json().get("items", [])
            for coach in coaches:
                coach_rows.append({
                    "season": year,
                    "team": team_abbr,
                    "coach_id": coach.get("id"),
                    "coach_name": coach.get("fullName", ""),
                    "experience": coach.get("experience", {}).get("years"),
                    "is_head_coach": any(
                        c.get("name") == "Head Coach"
                        for c in coach.get("coaches", [])
                    ),
                })
            time.sleep(0.2)
        except Exception:
            pass

if coach_rows:
    coaches_df = pd.DataFrame(coach_rows)
    coaches_df = coaches_df[coaches_df["is_head_coach"]]
    save(coaches_df, "espn_head_coaches")
else:
    print("  [WARN] No coach data — trying alternate endpoint")
    # Fallback: scrape from nflverse schedules which has home_coach / away_coach
    sched_path = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse", "schedules.csv")
    if os.path.exists(sched_path):
        sched = pd.read_csv(sched_path)
        if "home_coach" in sched.columns:
            hc = sched[["season", "home_team", "home_coach"]].rename(
                columns={"home_team": "team", "home_coach": "coach"}
            )
            ac = sched[["season", "away_team", "away_coach"]].rename(
                columns={"away_team": "team", "away_coach": "coach"}
            )
            coach_from_sched = pd.concat([hc, ac]).dropna().drop_duplicates()
            save(coach_from_sched, "coaches_from_schedules")
            print(f"  Extracted from schedules: {len(coach_from_sched):,} rows")

time.sleep(1.0)

# ── 4. Pro Football Reference — Coaching Records (via pfr-reference/Wikipedia) ─
print("\n[4/6] Head coach career records (PFR-style from nflverse data) ...")
# Extract from schedules data which has home_coach/away_coach columns
sched_path = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse", "schedules.csv")
if os.path.exists(sched_path):
    sched = pd.read_csv(sched_path)
    print(f"  Schedules cols: {list(sched.columns)}")
    coach_cols = [c for c in sched.columns if "coach" in c.lower()]
    print(f"  Coach cols found: {coach_cols}")
    if coach_cols:
        all_coach = []
        for game_type in ["home", "away"]:
            coach_col = f"{game_type}_coach"
            team_col = f"{game_type}_team"
            score_col = f"{game_type}_score"
            opp_col = "away_score" if game_type == "home" else "home_score"
            if coach_col in sched.columns:
                tmp = sched[["season", "week", "game_type", team_col, coach_col, score_col, opp_col]].copy()
                tmp.columns = ["season", "week", "game_type", "team", "coach", "pts_for", "pts_against"]
                tmp["win"] = tmp["pts_for"] > tmp["pts_against"]
                all_coach.append(tmp)
        if all_coach:
            coach_games = pd.concat(all_coach).dropna(subset=["coach"])
            save(coach_games, "coach_game_log")

            # Season-level aggregates
            coach_season = coach_games[coach_games["game_type"] == "REG"].groupby(
                ["coach", "team", "season"]
            ).agg(
                games=("win", "count"),
                wins=("win", "sum"),
            ).reset_index()
            coach_season["losses"] = coach_season["games"] - coach_season["wins"]
            coach_season["win_pct"] = coach_season["wins"] / coach_season["games"]
            save(coach_season, "coach_season_records")

            # Career records
            career = coach_games[coach_games["game_type"] == "REG"].groupby("coach").agg(
                career_games=("win", "count"),
                career_wins=("win", "sum"),
            ).reset_index()
            career["career_losses"] = career["career_games"] - career["career_wins"]
            career["career_win_pct"] = career["career_wins"] / career["career_games"]
            save(career, "coach_career_records")
    else:
        print("  [WARN] No coach columns found in schedules")
else:
    print("  [WARN] schedules.csv not found — run nflverse pull first")

time.sleep(1.0)

# ── 5. Historical Win Totals (O/U preseason betting lines) ───────────────────
print("\n[5/6] Historical Win Totals (nflverse) ...")
try:
    import nfl_data_py as nfl
    # This uses nfl_data_py's function which pulls from GitHub
    wt = nfl.import_win_totals(years=list(range(2000, 2025)))
    if len(wt) > 0:
        save(wt, "historical_win_totals")
    else:
        print("  [WARN] import_win_totals returned 0 rows — source may be empty")
except Exception as e:
    print(f"  [ERROR] {e}")

time.sleep(1.0)

# ── 6. Spread/Money-line Historical Lines ────────────────────────────────────
print("\n[6/6] Historical spread/money lines (nflverse) ...")
try:
    import nfl_data_py as nfl
    sc = nfl.import_sc_lines(years=list(range(2000, 2025)))
    if len(sc) > 0:
        save(sc, "historical_sc_lines")
    else:
        print("  [WARN] import_sc_lines returned 0 rows — checking schedules for embedded lines")
        # Betting lines are embedded in schedules.csv: spread_line, total_line, etc.
        sched_path = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse", "schedules.csv")
        if os.path.exists(sched_path):
            sched = pd.read_csv(sched_path)
            line_cols = [c for c in sched.columns if any(
                kw in c.lower() for kw in ["spread", "total", "line", "over_under", "moneyline", "money"]
            )]
            print(f"  Betting cols in schedules.csv: {line_cols}")
except Exception as e:
    print(f"  [ERROR] {e}")

print(f"\n✅ Done. Files in {OUT}")
print(f"   Files: {sorted(os.listdir(OUT))}")
