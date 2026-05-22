"""
Pull college football data from collegefootballdata.com API.

Endpoints pulled:
  1. Player season stats (2004-2024)         — /stats/player/season
  2. Recruiting player ratings (2000-2024)   — /recruiting/players
  3. Team season stats (2004-2024)           — /stats/season
  4. Player usage (2013-2024)               — /player/usage
  5. Returning production (2014-2024)        — /player/returning
  6. Transfer portal (2019-2024)             — /transferportal/players

Saves to: data/external/college/
"""

import os
import time
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("CFB_API_KEY")
if not API_KEY:
    raise EnvironmentError("CFB_API_KEY not set. Add it to your .env file.")
BASE_URL = "https://api.collegefootballdata.com"
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "external", "college")
os.makedirs(OUT, exist_ok=True)

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
}


def get(endpoint, params=None):
    url = f"{BASE_URL}{endpoint}"
    try:
        r = requests.get(url, headers=HEADERS, params=params, timeout=60)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"  [ERROR] {endpoint} {params}: {e}")
        return []


def save(df, name):
    path = os.path.join(OUT, f"{name}.csv")
    df.to_csv(path, index=False)
    print(f"  ✅ {name}.csv — {len(df):,} rows x {df.shape[1]} cols")


# ─────────────────────────────────────────────────────────────────
# 1. PLAYER SEASON STATS (2004-2024)
# ─────────────────────────────────────────────────────────────────
print("\n[1/6] Player season stats 2004-2024...")
all_player_stats = []
for year in range(2004, 2025):
    data = get("/stats/player/season", {"year": year})
    if data:
        for row in data:
            row["season"] = year
        all_player_stats.extend(data)
    print(f"       {year}: {len(data):,} rows")
    time.sleep(0.3)

if all_player_stats:
    df = pd.DataFrame(all_player_stats)
    save(df, "player_season_stats")


# ─────────────────────────────────────────────────────────────────
# 2. RECRUITING PLAYER RATINGS (2000-2024)
# ─────────────────────────────────────────────────────────────────
print("\n[2/6] Recruiting player ratings 2000-2024...")
all_recruiting = []
for year in range(2000, 2025):
    data = get("/recruiting/players", {"year": year, "classification": "HighSchool"})
    if data:
        for row in data:
            row["recruit_year"] = year
        all_recruiting.extend(data)
    print(f"       {year}: {len(data):,} recruits")
    time.sleep(0.3)

if all_recruiting:
    df = pd.DataFrame(all_recruiting)
    save(df, "recruiting_players")


# ─────────────────────────────────────────────────────────────────
# 3. TEAM SEASON STATS (2004-2024)
# ─────────────────────────────────────────────────────────────────
print("\n[3/6] Team season stats 2004-2024...")
all_team_stats = []
for year in range(2004, 2025):
    data = get("/stats/season", {"year": year})
    if data:
        for row in data:
            row["season"] = year
        all_team_stats.extend(data)
    print(f"       {year}: {len(data):,} team-stat rows")
    time.sleep(0.3)

if all_team_stats:
    df = pd.DataFrame(all_team_stats)
    save(df, "team_season_stats")


# ─────────────────────────────────────────────────────────────────
# 4. PLAYER USAGE (snap share, 2013-2024)
# ─────────────────────────────────────────────────────────────────
print("\n[4/6] Player usage 2013-2024...")
all_usage = []
for year in range(2013, 2025):
    data = get("/player/usage", {"year": year})
    if data:
        all_usage.extend(data)
    print(f"       {year}: {len(data):,} rows")
    time.sleep(0.3)

if all_usage:
    df = pd.DataFrame(all_usage)
    save(df, "player_usage")


# ─────────────────────────────────────────────────────────────────
# 5. RETURNING PRODUCTION (2014-2024)
# ─────────────────────────────────────────────────────────────────
print("\n[5/6] Returning production 2014-2024...")
all_returning = []
for year in range(2014, 2025):
    data = get("/player/returning", {"year": year})
    if data:
        all_returning.extend(data)
    print(f"       {year}: {len(data):,} rows")
    time.sleep(0.3)

if all_returning:
    df = pd.DataFrame(all_returning)
    save(df, "returning_production")


# ─────────────────────────────────────────────────────────────────
# 6. TRANSFER PORTAL (2019-2024)
# ─────────────────────────────────────────────────────────────────
print("\n[6/6] Transfer portal 2019-2024...")
all_transfers = []
for year in range(2019, 2025):
    data = get("/transferportal/players", {"year": year})
    if data:
        for row in data:
            row["portal_year"] = year
        all_transfers.extend(data)
    print(f"       {year}: {len(data):,} transfers")
    time.sleep(0.3)

if all_transfers:
    df = pd.DataFrame(all_transfers)
    save(df, "transfer_portal")


print("\nDone. All college data saved to data/external/college/")
