"""
Pull PFR Advanced Stats (available 2018+) and ESPN team standings.
Saves to data/nflverse/ and data/external/
"""

import os
import time
import warnings
import requests
import pandas as pd
import nfl_data_py as nfl

warnings.filterwarnings("ignore")

NV = os.path.join(os.path.dirname(__file__), "..", "data", "nflverse")
EXT = os.path.join(os.path.dirname(__file__), "..", "data", "external")
os.makedirs(NV, exist_ok=True)
os.makedirs(EXT, exist_ok=True)

SEASONS_PFR = list(range(2018, 2025))  # PFR advstats only available 2018+
SEASONS_ESPN = list(range(2002, 2025))  # ESPN records back to 2002

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}


def save(df, path):
    df.to_csv(path, index=False)
    print(f"  ✅ {os.path.basename(path)} — {len(df):,} rows x {df.shape[1]} cols")


# ── 1. PFR Seasonal Advanced Stats ───────────────────────────────────────────
print("\n[1/3] PFR Seasonal Advanced Stats (2018–2024) ...")
for stype in ["pass", "rush", "rec", "def"]:
    try:
        df = nfl.import_seasonal_pfr(stype, years=SEASONS_PFR)
        save(df, os.path.join(NV, f"pfr_seasonal_{stype}.csv"))
    except Exception as e:
        print(f"  [ERROR] {stype}: {e}")

# ── 2. PFR Weekly Advanced Stats ─────────────────────────────────────────────
print("\n[2/3] PFR Weekly Advanced Stats (2018–2024) ...")
for stype in ["pass", "rush", "rec", "def"]:
    try:
        df = nfl.import_weekly_pfr(stype, years=SEASONS_PFR)
        save(df, os.path.join(NV, f"pfr_weekly_{stype}.csv"))
    except Exception as e:
        print(f"  [ERROR] {stype}: {e}")

# ── 3. ESPN Team Season Records (via ESPN site API) ───────────────────────────
print("\n[3/3] ESPN Team Records by Season ...")

# Get all team IDs and abbreviations
team_rows = []
try:
    r = requests.get(
        "https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams",
        headers=HEADERS, timeout=20
    )
    r.raise_for_status()
    data = r.json()
    teams = data["sports"][0]["leagues"][0]["teams"]
    team_meta = [(t["team"]["id"], t["team"]["abbreviation"], t["team"]["displayName"])
                 for t in teams]
    print(f"  Found {len(team_meta)} teams")
except Exception as e:
    print(f"  [ERROR] getting teams: {e}")
    team_meta = []

record_rows = []
for team_id, abbr, name in team_meta:
    for season in SEASONS_ESPN:
        url = f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams/{team_id}?enable=record&season={season}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            team_data = r.json().get("team", {})
            record = team_data.get("record", {}).get("items", [])
            row = {"season": season, "team": abbr, "team_name": name}
            for rec in record:
                rec_type = rec.get("type", "")
                for stat in rec.get("stats", []):
                    col = f"{rec_type}_{stat['name']}"
                    row[col] = stat["value"]
            record_rows.append(row)
            time.sleep(0.15)
        except Exception:
            pass

if record_rows:
    records_df = pd.DataFrame(record_rows)
    save(records_df, os.path.join(EXT, "espn_team_records.csv"))
    print(f"  Cols sample: {list(records_df.columns[:15])}")

print(f"\n✅ Done.")
