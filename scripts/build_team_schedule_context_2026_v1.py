"""
Build additive 2026 team schedule/rest context.

This does not overwrite team strength. It creates a schedule-context layer that
can be used by team-strength models and UI explanations.

Outputs:
- data/derived/team_schedule_context_2026_v1.csv
- data/derived/team_schedule_context_2026_game_components.csv
- data/reports/team_schedule_context_2026_v1.md
- data/reports/team_schedule_context_2026_v1.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"
SCHEDULE_PATH = DERIVED / "2026_preview" / "20260523_233358" / "schedules_2026.csv"

TEAM_ALIASES = {
    "ARZ": "ARI",
    "BLT": "BAL",
    "CLV": "CLE",
    "GNB": "GB",
    "HST": "HOU",
    "KAN": "KC",
    "LVR": "LV",
    "NWE": "NE",
    "NOR": "NO",
    "SD": "LAC",
    "SDG": "LAC",
    "SL": "LA",
    "STL": "LA",
    "SFO": "SF",
    "TAM": "TB",
}

# Team-market coordinates are used only for rough road-travel load. They are not
# official stadium routing distances and should be treated as schedule context.
TEAM_COORDS = {
    "ARI": (33.5276, -112.2626),
    "ATL": (33.7553, -84.4006),
    "BAL": (39.2780, -76.6227),
    "BUF": (42.7738, -78.7869),
    "CAR": (35.2251, -80.8526),
    "CHI": (41.8623, -87.6167),
    "CIN": (39.0955, -84.5160),
    "CLE": (41.5061, -81.6995),
    "DAL": (32.7473, -97.0945),
    "DEN": (39.7439, -105.0201),
    "DET": (42.3400, -83.0456),
    "GB": (44.5013, -88.0622),
    "HOU": (29.6847, -95.4107),
    "IND": (39.7601, -86.1639),
    "JAX": (30.3239, -81.6373),
    "KC": (39.0489, -94.4839),
    "LA": (34.0141, -118.2879),
    "LAC": (34.0141, -118.2879),
    "LV": (36.0909, -115.1833),
    "MIA": (25.9580, -80.2389),
    "MIN": (44.9738, -93.2575),
    "NE": (42.0909, -71.2643),
    "NO": (29.9511, -90.0812),
    "NYG": (40.8135, -74.0745),
    "NYJ": (40.8135, -74.0745),
    "PHI": (39.9008, -75.1675),
    "PIT": (40.4468, -80.0158),
    "SEA": (47.5952, -122.3316),
    "SF": (37.4030, -121.9700),
    "TB": (27.9759, -82.5033),
    "TEN": (36.1665, -86.7713),
    "WAS": (38.9077, -76.8645),
}

NEUTRAL_STADIUM_COORDS = {
    "melbourne cricket ground": (-37.8199, 144.9834),
    "tottenham hotspur stadium": (51.6043, -0.0662),
    "wembley stadium": (51.5560, -0.2795),
    "estadio azteca": (19.3029, -99.1505),
    "allianz arena": (48.2188, 11.6247),
}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def canonical_team(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).upper().strip()
    return TEAM_ALIASES.get(text, text)


def haversine_miles(a: tuple[float, float] | None, b: tuple[float, float] | None) -> float | None:
    if not a or not b:
        return None
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def moneyline_to_prob(value) -> float | None:
    ml = pd.to_numeric(value, errors="coerce")
    if pd.isna(ml):
        return None
    if ml < 0:
        return float((-ml) / ((-ml) + 100))
    return float(100 / (ml + 100))


def venue_coords(row: pd.Series, opponent: str, is_neutral: bool) -> tuple[float, float] | None:
    if is_neutral:
        stadium = str(row.get("stadium") or "").lower()
        for key, coords in NEUTRAL_STADIUM_COORDS.items():
            if key in stadium:
                return coords
    return TEAM_COORDS.get(opponent)


def build_game_components(schedule: pd.DataFrame) -> pd.DataFrame:
    games = schedule[schedule["game_type"].fillna("") == "REG"].copy()
    rows = []
    for _, game in games.iterrows():
        away = canonical_team(game.get("away_team"))
        home = canonical_team(game.get("home_team"))
        if not away or not home:
            continue

        neutral = str(game.get("location") or "").lower() == "neutral"
        spread_line = pd.to_numeric(game.get("spread_line"), errors="coerce")
        away_spread = spread_line if pd.notna(spread_line) else np.nan
        home_spread = -spread_line if pd.notna(spread_line) else np.nan

        for team, opponent, side, rest_col, opp_rest_col, ml_col, team_spread in [
            (away, home, "away", "away_rest", "home_rest", "away_moneyline", away_spread),
            (home, away, "home", "home_rest", "away_rest", "home_moneyline", home_spread),
        ]:
            rest = pd.to_numeric(game.get(rest_col), errors="coerce")
            opp_rest = pd.to_numeric(game.get(opp_rest_col), errors="coerce")
            destination = venue_coords(game, opponent, neutral)
            origin = TEAM_COORDS.get(team)
            travel = haversine_miles(origin, destination) if side == "away" or neutral else 0.0
            rows.append({
                "team": team,
                "opponent": opponent,
                "game_id": game.get("game_id"),
                "week": pd.to_numeric(game.get("week"), errors="coerce"),
                "gameday": game.get("gameday"),
                "weekday": game.get("weekday"),
                "side": "neutral" if neutral else side,
                "rest_days": rest,
                "opponent_rest_days": opp_rest,
                "rest_diff": rest - opp_rest if pd.notna(rest) and pd.notna(opp_rest) else np.nan,
                "short_rest": bool(pd.notna(rest) and rest < 6),
                "extended_rest": bool(pd.notna(rest) and rest >= 10),
                "rest_disadvantage": bool(pd.notna(rest) and pd.notna(opp_rest) and rest < opp_rest),
                "rest_advantage": bool(pd.notna(rest) and pd.notna(opp_rest) and rest > opp_rest),
                "div_game": bool(game.get("div_game") == 1),
                "roof": game.get("roof"),
                "surface": game.get("surface"),
                "stadium": game.get("stadium"),
                "spread_line_team": team_spread,
                "moneyline": game.get(ml_col),
                "implied_win_prob": moneyline_to_prob(game.get(ml_col)),
                "travel_miles_approx": None if travel is None else round(float(travel), 1),
                "international_or_neutral": bool(neutral),
            })
    return pd.DataFrame(rows)


def build_team_context(components: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for team, group in components.groupby("team"):
        g = group.sort_values("week").copy()
        travel = num(g["travel_miles_approx"]).fillna(0)
        spreads = num(g["spread_line_team"])
        win_prob = num(g["implied_win_prob"])
        win_prob_filled = win_prob.fillna(0.5)
        rows.append({
            "team": team,
            "schedule_context_2026_v1": round(
                float(
                    50
                    + (win_prob_filled.sum() - 8.5) * 2.2
                    + num(g["rest_diff"]).sum() * 0.18
                    - g["short_rest"].sum() * 0.8
                    - g["rest_disadvantage"].sum() * 0.35
                    - travel.sum() / 6000
                    - g["international_or_neutral"].sum() * 0.35
                ),
                1,
            ),
            "projected_market_wins_2026": round(float(win_prob_filled.sum()), 2),
            "moneyline_games_2026": int(win_prob.notna().sum()),
            "missing_moneyline_games_2026": int(win_prob.isna().sum()),
            "avg_implied_win_prob_2026": round(float(win_prob_filled.mean()), 3),
            "avg_spread_team_2026": round(float(spreads.mean()), 2) if spreads.notna().any() else None,
            "games_2026": int(len(g)),
            "home_games_2026": int((g["side"] == "home").sum()),
            "away_games_2026": int((g["side"] == "away").sum()),
            "neutral_games_2026": int((g["side"] == "neutral").sum()),
            "division_games_2026": int(g["div_game"].sum()),
            "avg_rest_days_2026": round(float(num(g["rest_days"]).mean()), 2),
            "min_rest_days_2026": round(float(num(g["rest_days"]).min()), 1),
            "net_rest_days_2026": round(float(num(g["rest_diff"]).sum()), 1),
            "short_rest_games_2026": int(g["short_rest"].sum()),
            "extended_rest_games_2026": int(g["extended_rest"].sum()),
            "rest_advantage_games_2026": int(g["rest_advantage"].sum()),
            "rest_disadvantage_games_2026": int(g["rest_disadvantage"].sum()),
            "road_travel_miles_approx_2026": round(float(travel.sum()), 1),
        })
    out = pd.DataFrame(rows).sort_values("schedule_context_2026_v1", ascending=False).reset_index(drop=True)
    out["schedule_context_rank_2026"] = out.index + 1
    return out


def write_report(context: pd.DataFrame, components: pd.DataFrame) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "teams": int(len(context)),
        "game_component_rows": int(len(components)),
        "source": str(SCHEDULE_PATH.relative_to(ROOT)),
        "top_schedule_context": context.head(10).to_dict(orient="records"),
        "hardest_schedule_context": context.tail(10).to_dict(orient="records"),
        "notes": [
            "Schedule context is additive and not a win-total model by itself.",
            "Market wins come from local moneyline implied probabilities where present.",
            "Travel miles are approximate market-to-market great-circle miles.",
            "Neutral/international games are flagged separately and lightly penalized.",
        ],
    }
    (REPORTS / "team_schedule_context_2026_v1.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Team Schedule Context 2026 v1",
        "",
        f"- Source: `{payload['source']}`",
        f"- Teams: {payload['teams']}",
        f"- Team-game rows: {payload['game_component_rows']}",
        "",
        "## Top Context Scores",
        "",
        "| Rank | Team | Context | Market Wins | Net Rest | Short Rest | Travel Miles |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for _, row in context.head(10).iterrows():
        lines.append(
            f"| {int(row['schedule_context_rank_2026'])} | {row['team']} | "
            f"{row['schedule_context_2026_v1']} | {row['projected_market_wins_2026']} | "
            f"{row['net_rest_days_2026']} | {row['short_rest_games_2026']} | "
            f"{row['road_travel_miles_approx_2026']} |"
        )
    lines.extend([
        "",
        "## Hardest Context Scores",
        "",
        "| Rank | Team | Context | Market Wins | Net Rest | Short Rest | Travel Miles |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ])
    for _, row in context.tail(10).iterrows():
        lines.append(
            f"| {int(row['schedule_context_rank_2026'])} | {row['team']} | "
            f"{row['schedule_context_2026_v1']} | {row['projected_market_wins_2026']} | "
            f"{row['net_rest_days_2026']} | {row['short_rest_games_2026']} | "
            f"{row['road_travel_miles_approx_2026']} |"
        )
    lines.extend([
        "",
        "## Honesty Notes",
        "",
        "- This is schedule/rest/travel context, not a standalone team-quality model.",
        "- Travel miles are approximate and should not be treated as exact flight routing.",
        "- Moneylines are local preview lines and can move before games are played.",
    ])
    (REPORTS / "team_schedule_context_2026_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    DERIVED.mkdir(parents=True, exist_ok=True)
    schedule = read_csv(SCHEDULE_PATH)
    if schedule.empty:
        raise FileNotFoundError(f"Missing schedule file: {SCHEDULE_PATH}")
    components = build_game_components(schedule)
    context = build_team_context(components)
    components.to_csv(DERIVED / "team_schedule_context_2026_game_components.csv", index=False)
    context.to_csv(DERIVED / "team_schedule_context_2026_v1.csv", index=False)
    write_report(context, components)
    print(f"wrote schedule context: teams={len(context)} team_game_rows={len(components)}")
    print(context.head(8).to_string(index=False))


if __name__ == "__main__":
    main()
