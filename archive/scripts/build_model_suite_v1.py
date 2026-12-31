"""
Build the next local-only model suite:
- position-specific internal player grades v1
- availability risk v0
- rookie projection backtest
- team strength v0

Outputs are generated under data/derived and data/reports. Raw source files are
not modified.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"
MODELS = ROOT / "models"


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def clean_int(value):
    if pd.isna(value):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def bucket(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "ungraded"
    if value >= 85:
        return "elite"
    if value >= 75:
        return "strong"
    if value >= 65:
        return "starter"
    if value >= 55:
        return "depth"
    return "risk"


def position_group(pos) -> str:
    p = "" if pd.isna(pos) else str(pos).upper()
    if p == "QB":
        return "QB"
    if p in {"RB", "FB"}:
        return "RB"
    if p in {"WR", "TE"}:
        return "WR_TE"
    if p in {"C", "G", "T", "OT", "OG", "OL"}:
        return "OL"
    if p in {"DL", "DE", "DT", "NT", "EDGE"}:
        return "DL"
    if p in {"LB", "ILB", "OLB"}:
        return "LB"
    if p in {"DB", "CB", "S", "FS", "SS"}:
        return "DB"
    return "OTHER"


GRADE_WEIGHTS = {
    "QB": {"pff_grade": 0.50, "epa_score": 0.35, "availability_score": 0.15},
    "RB": {"pff_grade": 0.45, "epa_score": 0.35, "availability_score": 0.20},
    "WR_TE": {"pff_grade": 0.45, "epa_score": 0.40, "availability_score": 0.15},
    "OL": {"pff_grade": 0.75, "availability_score": 0.25},
    "DL": {"pff_grade": 0.70, "availability_score": 0.30},
    "LB": {"pff_grade": 0.70, "availability_score": 0.30},
    "DB": {"pff_grade": 0.70, "availability_score": 0.30},
    "OTHER": {"pff_grade": 0.60, "epa_score": 0.25, "availability_score": 0.15},
}


def weighted_score(row: pd.Series, weights: dict[str, float]) -> tuple[float | None, str]:
    parts = []
    missing = []
    for col, weight in weights.items():
        value = row.get(col)
        if pd.notna(value):
            parts.append((float(value), weight))
        else:
            missing.append(col)
    if not parts:
        return None, "no usable grade inputs"
    total_weight = sum(weight for _, weight in parts)
    score = sum(value * weight for value, weight in parts) / total_weight
    return round(float(score), 1), "|".join(missing)


def confidence(row: pd.Series, recent_count: int, pff_count: int) -> str:
    if recent_count >= 3 and pff_count >= 2 and bool(row.get("is_current_local", False)):
        return "high"
    if recent_count >= 2 and pff_count >= 1:
        return "medium"
    if pff_count >= 1 or pd.notna(row.get("epa_score")):
        return "medium"
    return "low"


def build_position_grades(seasons: pd.DataFrame, players: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    sg = seasons.copy()
    sg["season"] = num(sg["season"]).astype("Int64")
    sg["position_group_v1"] = sg["position"].map(position_group)
    for col in ["pff_grade", "epa_score", "availability_score", "games"]:
        if col in sg.columns:
            sg[col] = num(sg[col])

    scores = sg.apply(
        lambda row: weighted_score(row, GRADE_WEIGHTS.get(row["position_group_v1"], GRADE_WEIGHTS["OTHER"])),
        axis=1,
    )
    sg["season_grade_v1"] = [item[0] for item in scores]
    sg["missing_grade_inputs_v1"] = [item[1] for item in scores]
    sg["grade_bucket_v1"] = sg["season_grade_v1"].map(bucket)

    rows = []
    for key, group in sg[sg["season_grade_v1"].notna()].sort_values(["player_key", "season"]).groupby("player_key"):
        recent = group.tail(3).copy()
        weights = np.array([0.2, 0.3, 0.5])[-len(recent):]
        grade = float(np.average(recent["season_grade_v1"], weights=weights))
        latest = recent.iloc[-1]
        pff_count = int(recent["pff_grade"].notna().sum()) if "pff_grade" in recent else 0
        rows.append({
            "player_key": key,
            "internal_grade_v1": round(grade, 1),
            "grade_bucket_v1": bucket(grade),
            "grade_confidence_v1": confidence(latest, len(recent), pff_count),
            "latest_graded_season_v1": clean_int(latest["season"]),
            "graded_seasons_v1": int(len(recent)),
            "latest_season_grade_v1": latest["season_grade_v1"],
            "position_group_v1": latest["position_group_v1"],
            "missing_grade_inputs_v1": latest["missing_grade_inputs_v1"],
        })

    grades = pd.DataFrame(rows)
    identity_cols = [
        "player_key", "player_name", "position", "latest_team", "first_season",
        "last_season", "is_current_local", "sources",
    ]
    grades = grades.merge(players[[c for c in identity_cols if c in players.columns]], on="player_key", how="left")
    grades = grades.sort_values(
        ["is_current_local", "internal_grade_v1", "latest_graded_season_v1"],
        ascending=[False, False, False],
        na_position="last",
    )
    return sg, grades


def build_availability(seasons: pd.DataFrame, players: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    s = seasons.copy()
    s["season"] = num(s["season"])
    s["games"] = num(s.get("games", pd.Series(np.nan, index=s.index))).clip(lower=0, upper=17)
    rows = []
    paired = []
    for key, group in s.sort_values(["player_key", "season"]).groupby("player_key"):
        g = group.dropna(subset=["season"])
        recent = g.tail(3)
        games = recent["games"].dropna()
        if games.empty:
            avg_games = np.nan
            risk = np.nan
        else:
            avg_games = float(games.mean())
            risk = round(float((17 - avg_games) / 17 * 100), 1)
        latest = g.iloc[-1] if not g.empty else pd.Series()
        rows.append({
            "player_key": key,
            "availability_risk_v0": risk,
            "availability_score_v0": None if pd.isna(risk) else round(100 - risk, 1),
            "avg_games_last3": None if pd.isna(avg_games) else round(avg_games, 1),
            "availability_confidence_v0": "high" if len(games) >= 3 else "medium" if len(games) >= 1 else "low",
            "latest_availability_season": clean_int(latest.get("season")),
        })

        g = g.copy()
        g["prior_games_avg3"] = g.groupby("player_key")["games"].transform(lambda x: x.shift(1).rolling(3, min_periods=1).mean())
        paired.append(g[["player_key", "season", "games", "prior_games_avg3"]])

    out = pd.DataFrame(rows)
    identity = players[["player_key", "player_name", "position", "latest_team", "is_current_local"]].copy()
    out = out.merge(identity, on="player_key", how="left")
    out = out.sort_values(["is_current_local", "availability_risk_v0"], ascending=[False, False], na_position="last")

    paired_df = pd.concat(paired, ignore_index=True) if paired else pd.DataFrame()
    backtest = paired_df.dropna(subset=["games", "prior_games_avg3"])
    corr = backtest["prior_games_avg3"].corr(backtest["games"]) if len(backtest) else np.nan
    report = {
        "players_with_availability_score": int(out["availability_risk_v0"].notna().sum()),
        "backtest_samples": int(len(backtest)),
        "prior_avg_games_to_next_games_corr": None if pd.isna(corr) else round(float(corr), 3),
    }
    return out, report


def build_rookie_backtest(players: pd.DataFrame, grades: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rookies = read_csv(MODELS / "model4_rookie_projections.csv")
    if rookies.empty:
        return pd.DataFrame(), {"error": "missing model4_rookie_projections.csv"}

    rk = rookies.copy()
    rk["player_key"] = "gsis:" + rk["gsis_id"].astype(str)
    merged = rk.merge(
        grades[["player_key", "internal_grade_v1", "grade_bucket_v1", "grade_confidence_v1", "latest_graded_season_v1"]],
        on="player_key",
        how="left",
    )
    merged["projected_yr1_3_grade"] = num(merged["projected_yr1_3_grade"])
    evaluated = merged.dropna(subset=["projected_yr1_3_grade", "internal_grade_v1"])
    corr = evaluated["projected_yr1_3_grade"].corr(evaluated["internal_grade_v1"]) if len(evaluated) else np.nan
    q80_proj = evaluated["projected_yr1_3_grade"].quantile(0.8) if len(evaluated) else np.nan
    q80_actual = evaluated["internal_grade_v1"].quantile(0.8) if len(evaluated) else np.nan
    top = evaluated[evaluated["projected_yr1_3_grade"] >= q80_proj] if len(evaluated) else pd.DataFrame()
    hit_rate = (top["internal_grade_v1"] >= q80_actual).mean() if len(top) else np.nan
    report = {
        "rookie_rows": int(len(merged)),
        "evaluated_rows": int(len(evaluated)),
        "projection_to_internal_grade_corr": None if pd.isna(corr) else round(float(corr), 3),
        "top_quintile_hit_rate": None if pd.isna(hit_rate) else round(float(hit_rate), 3),
    }
    return merged.sort_values("projected_yr1_3_grade", ascending=False, na_position="last"), report


def build_team_strength(grades: pd.DataFrame, availability: pd.DataFrame) -> pd.DataFrame:
    current = grades[grades["is_current_local"].fillna(False)].copy()
    current = current[current["latest_team"].notna()]
    current = current.merge(
        availability[["player_key", "availability_risk_v0"]],
        on="player_key",
        how="left",
    )
    rows = []
    for team, g in current.groupby("latest_team"):
        qb = g[g["position"].astype(str).str.upper() == "QB"]["internal_grade_v1"].max()
        offense = g[g["position_group_v1"].isin(["QB", "RB", "WR_TE"])]["internal_grade_v1"].mean()
        defense = g[g["position_group_v1"].isin(["DL", "LB", "DB"])]["internal_grade_v1"].mean()
        ol = g[g["position_group_v1"] == "OL"]["internal_grade_v1"].mean()
        depth = g["internal_grade_v1"].head(30).mean()
        avail = g["availability_risk_v0"].dropna().mean()
        score = (
            (qb if pd.notna(qb) else depth) * 0.25
            + (offense if pd.notna(offense) else depth) * 0.25
            + (defense if pd.notna(defense) else depth) * 0.25
            + (ol if pd.notna(ol) else depth) * 0.10
            + depth * 0.10
            + (100 - avail if pd.notna(avail) else 65) * 0.05
        )
        rows.append({
            "team": team,
            "team_strength_v0": round(float(score), 1),
            "qb_grade": None if pd.isna(qb) else round(float(qb), 1),
            "offense_grade": None if pd.isna(offense) else round(float(offense), 1),
            "defense_grade": None if pd.isna(defense) else round(float(defense), 1),
            "ol_grade": None if pd.isna(ol) else round(float(ol), 1),
            "top30_depth_grade": round(float(depth), 1),
            "avg_availability_risk": None if pd.isna(avail) else round(float(avail), 1),
            "graded_players": int(len(g)),
        })
    teams = pd.DataFrame(rows).sort_values("team_strength_v0", ascending=False).reset_index(drop=True)
    teams["rank"] = teams.index + 1
    return teams


def write_report(path: Path, title: str, sections: list[tuple[str, list[str]]]) -> None:
    lines = [f"# {title}", ""]
    for heading, bullets in sections:
        lines.extend([f"## {heading}", ""])
        lines.extend(f"- {item}" for item in bullets)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    DERIVED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    seasons = read_csv(DERIVED / "internal_player_season_grades.csv")
    players = read_csv(DERIVED / "players_master.csv")
    if seasons.empty or players.empty:
        raise SystemExit("Missing derived inputs. Run build_player_index.py and build_internal_grades.py first.")

    season_v1, grades_v1 = build_position_grades(seasons, players)
    availability, availability_report = build_availability(seasons, players)
    rookie_backtest, rookie_report = build_rookie_backtest(players, grades_v1)
    team_strength = build_team_strength(grades_v1, availability)

    season_v1.to_csv(DERIVED / "internal_player_season_grades_v1.csv", index=False)
    grades_v1.to_csv(DERIVED / "internal_player_grades_v1.csv", index=False)
    availability.to_csv(DERIVED / "availability_risk_v0.csv", index=False)
    rookie_backtest.to_csv(DERIVED / "rookie_model_backtest_v0.csv", index=False)
    team_strength.to_csv(DERIVED / "team_strength_v0.csv", index=False)

    model_report = {
        "position_grades_v1": {
            "players": int(len(grades_v1)),
            "current_players": int(grades_v1["is_current_local"].fillna(False).sum()),
            "top_current": grades_v1[grades_v1["is_current_local"].fillna(False)].head(12)[
                ["player_name", "position", "latest_team", "internal_grade_v1", "grade_bucket_v1", "grade_confidence_v1"]
            ].to_dict(orient="records"),
        },
        "availability_risk_v0": availability_report,
        "rookie_backtest_v0": rookie_report,
        "team_strength_v0": {
            "teams": int(len(team_strength)),
            "top_teams": team_strength.head(10).to_dict(orient="records"),
        },
        "limits": [
            "Position grades v1 are still transparent scoring, not a trained all-purpose forecast.",
            "Availability risk v0 is based on historical games played, not private medical information.",
            "Rookie backtest depends on existing model4 rows and local player matching.",
            "Team strength v0 does not yet include live injuries, true 2026 rosters, or coaching changes.",
        ],
    }
    (REPORTS / "model_suite_v1.json").write_text(json.dumps(model_report, indent=2), encoding="utf-8")

    write_report(
        REPORTS / "model_suite_v1.md",
        "Model Suite v1",
        [
            ("Position Grades v1", [
                f"Players graded: {len(grades_v1):,}",
                f"Current/local players graded: {int(grades_v1['is_current_local'].fillna(False).sum()):,}",
                "Uses position-specific weighting for PFF grade, EPA percentile, and availability.",
            ]),
            ("Availability Risk v0", [
                f"Players with score: {availability_report['players_with_availability_score']:,}",
                f"Backtest samples: {availability_report['backtest_samples']:,}",
                f"Prior avg games to next games correlation: {availability_report['prior_avg_games_to_next_games_corr']}",
            ]),
            ("Rookie Backtest v0", [
                f"Rookie rows: {rookie_report.get('rookie_rows', 0):,}",
                f"Evaluated rows: {rookie_report.get('evaluated_rows', 0):,}",
                f"Projection to grade correlation: {rookie_report.get('projection_to_internal_grade_corr')}",
                f"Top-quintile hit rate: {rookie_report.get('top_quintile_hit_rate')}",
            ]),
            ("Team Strength v0", [
                f"Teams ranked: {len(team_strength):,}",
                "Aggregates current/local player grades into QB, offense, defense, OL, depth, and availability components.",
            ]),
            ("Limits", model_report["limits"]),
        ],
    )

    print(f"Wrote {DERIVED / 'internal_player_grades_v1.csv'} ({len(grades_v1):,} rows)")
    print(f"Wrote {DERIVED / 'availability_risk_v0.csv'} ({len(availability):,} rows)")
    print(f"Wrote {DERIVED / 'rookie_model_backtest_v0.csv'} ({len(rookie_backtest):,} rows)")
    print(f"Wrote {DERIVED / 'team_strength_v0.csv'} ({len(team_strength):,} rows)")
    print(f"Wrote {REPORTS / 'model_suite_v1.md'}")


if __name__ == "__main__":
    main()
