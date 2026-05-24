"""
Build preview-aware 2026 team strength v1.

This is additive and does not overwrite team_strength_v0. It combines:
- 2026 preview roster/team context
- internal player grades v1 where matched
- availability risk v0 where matched
- rookie/draft-capital context for 2025 rookies
- source confidence/validation penalties

Outputs:
- data/derived/team_strength_2026_v1.csv
- data/derived/team_strength_2026_player_components_v1.csv
- data/reports/team_strength_2026_v1.md
- data/reports/team_strength_2026_v1.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"


POSITION_GROUPS = {
    "QB": {"QB"},
    "SKILL": {"RB", "FB", "WR", "TE"},
    "OL": {"C", "G", "T", "OT", "OG", "OL"},
    "DL": {"DL", "DE", "DT", "NT", "EDGE", "IDL"},
    "LB": {"LB", "ILB", "OLB", "WLB", "MLB"},
    "DB": {"DB", "CB", "S", "FS", "SS", "NB"},
    "ST": {"K", "P", "LS"},
}

TEAM_ALIASES = {
    "ARZ": "ARI",
    "BLT": "BAL",
    "CLV": "CLE",
    "GNB": "GB",
    "HST": "HOU",
    "KAN": "KC",
    "LVR": "LV",
    "OAK": "LV",
    "NWE": "NE",
    "NOR": "NO",
    "SD": "LAC",
    "SDG": "LAC",
    "SL": "LA",
    "STL": "LA",
    "SFO": "SF",
    "TAM": "TB",
}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def truthy(series: pd.Series) -> pd.Series:
    if series.empty:
        return series.astype(bool)
    if series.dtype == bool:
        return series.fillna(False)
    return series.fillna(False).astype(str).str.lower().isin({"true", "1", "yes", "y"})


def pos_group(pos) -> str:
    p = "" if pd.isna(pos) else str(pos).upper()
    for group, values in POSITION_GROUPS.items():
        if p in values:
            return group
    return "OTHER"


def canonical_team(team) -> str | None:
    if pd.isna(team):
        return None
    t = str(team).upper().strip()
    return TEAM_ALIASES.get(t, t)


def confidence_weight(value) -> float:
    text = "" if pd.isna(value) else str(value).lower()
    if text == "high":
        return 1.0
    if text == "medium":
        return 0.72
    if text == "low":
        return 0.45
    return 0.50


def draft_capital_score(row: pd.Series) -> float:
    """Small, bounded prior for 2025 rookies without internal NFL grades yet."""
    round_ = pd.to_numeric(row.get("draft_round"), errors="coerce")
    pick = pd.to_numeric(row.get("draft_pick"), errors="coerce")
    if pd.isna(round_) and pd.isna(pick):
        return 58.0
    if pd.notna(pick):
        # Top pick ~= 78, late pick ~= 55, UDFA ~= 50-ish.
        return float(np.clip(80 - (pick / 12), 50, 78))
    return float(np.clip(76 - (round_ - 1) * 4, 50, 76))


def weighted_average(values: pd.Series, weights: pd.Series) -> float | None:
    mask = values.notna() & weights.notna() & (weights > 0)
    if not mask.any():
        return None
    return round(float(np.average(values[mask], weights=weights[mask])), 1)


def build_components(preview: pd.DataFrame, grades: pd.DataFrame, availability: pd.DataFrame) -> pd.DataFrame:
    df = preview.copy()
    evidence = (
        truthy(df.get("has_depth_chart_2026", pd.Series(False, index=df.index)))
        | truthy(df.get("is_current_rookie", pd.Series(False, index=df.index)))
        | truthy(df.get("has_roster_movement_2026", pd.Series(False, index=df.index)))
    )
    df = df[evidence & df["preview_team"].notna()].copy()
    df["preview_team"] = df["preview_team"].map(canonical_team)
    df["player_key_join"] = df["matched_player_key"].fillna(df["player_key"])

    grade_cols = [
        "player_key", "internal_grade_v1", "grade_confidence_v1",
        "position_group_v1", "latest_graded_season_v1",
    ]
    df = df.merge(
        grades[[c for c in grade_cols if c in grades.columns]],
        left_on="player_key_join",
        right_on="player_key",
        how="left",
        suffixes=("", "_grade"),
    )
    if "player_key_grade" in df.columns:
        df = df.drop(columns=["player_key_grade"])

    df = df.merge(
        availability[["player_key", "availability_risk_v0", "availability_confidence_v0"]],
        left_on="player_key_join",
        right_on="player_key",
        how="left",
        suffixes=("", "_availability"),
    )
    if "player_key_availability" in df.columns:
        df = df.drop(columns=["player_key_availability"])

    df["position_group_2026_v1"] = df["position"].map(pos_group)
    df["preview_weight_v1"] = df["preview_confidence"].map(confidence_weight)
    df["needs_validation_bool"] = truthy(df.get("needs_validation", pd.Series(False, index=df.index)))
    df["team_conflict_bool"] = truthy(df.get("team_conflict_2026", pd.Series(False, index=df.index)))
    df["rookie_bool"] = truthy(df.get("is_current_rookie", pd.Series(False, index=df.index)))
    df["depth_bool"] = truthy(df.get("has_depth_chart_2026", pd.Series(False, index=df.index)))
    df["movement_bool"] = truthy(df.get("has_roster_movement_2026", pd.Series(False, index=df.index)))

    df["base_player_grade_2026_v1"] = num(df.get("internal_grade_v1", pd.Series(np.nan, index=df.index)))
    rookie_prior = df.apply(draft_capital_score, axis=1)
    df.loc[df["base_player_grade_2026_v1"].isna() & df["rookie_bool"], "base_player_grade_2026_v1"] = rookie_prior[df["base_player_grade_2026_v1"].isna() & df["rookie_bool"]]
    df["base_player_grade_2026_v1"] = df["base_player_grade_2026_v1"].fillna(52.0)

    avail = num(df.get("availability_risk_v0", pd.Series(np.nan, index=df.index)))
    df["availability_adjustment_2026_v1"] = ((50 - avail.fillna(35)) * 0.06).clip(-3.0, 3.0)
    df["validation_penalty_2026_v1"] = 0.0
    df.loc[df["needs_validation_bool"], "validation_penalty_2026_v1"] -= 3.0
    df.loc[df["team_conflict_bool"], "validation_penalty_2026_v1"] -= 2.0
    df.loc[~df["depth_bool"] & df["movement_bool"], "validation_penalty_2026_v1"] -= 1.0

    df["player_strength_2026_v1"] = (
        df["base_player_grade_2026_v1"]
        + df["availability_adjustment_2026_v1"]
        + df["validation_penalty_2026_v1"]
    ).clip(35, 95).round(1)

    keep = [
        "preview_team", "player_key", "matched_player_key", "player_name", "position",
        "position_group_2026_v1", "preview_status", "preview_confidence",
        "preview_sources", "is_current_rookie", "has_depth_chart_2026",
        "has_roster_movement_2026", "needs_validation", "team_conflict_2026",
        "draft_year", "draft_round", "draft_pick", "college",
        "internal_grade_v1", "availability_risk_v0", "base_player_grade_2026_v1",
        "availability_adjustment_2026_v1", "validation_penalty_2026_v1",
        "player_strength_2026_v1", "preview_weight_v1",
    ]
    return df[[c for c in keep if c in df.columns]].sort_values(
        ["preview_team", "player_strength_2026_v1"],
        ascending=[True, False],
    )


def build_team_strength(components: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rows = []
    for team, group in components.groupby("preview_team"):
        g = group.copy()
        g["rank_weight"] = g["preview_weight_v1"].clip(lower=0.2)
        top30 = g.sort_values("player_strength_2026_v1", ascending=False).head(30)

        def group_score(position_group: str, top_n: int | None = None):
            subset = g[g["position_group_2026_v1"] == position_group].sort_values("player_strength_2026_v1", ascending=False)
            if top_n:
                subset = subset.head(top_n)
            return weighted_average(subset["player_strength_2026_v1"], subset["rank_weight"])

        qb = group_score("QB", 2)
        skill = group_score("SKILL", 12)
        ol = group_score("OL", 10)
        dl = group_score("DL", 10)
        lb = group_score("LB", 8)
        db = group_score("DB", 12)
        st = group_score("ST", 4)
        depth = weighted_average(top30["player_strength_2026_v1"], top30["rank_weight"])

        fallback = depth or 55.0
        score = (
            (qb or fallback) * 0.20
            + (skill or fallback) * 0.16
            + (ol or fallback) * 0.14
            + (dl or fallback) * 0.14
            + (lb or fallback) * 0.10
            + (db or fallback) * 0.14
            + (depth or fallback) * 0.09
            + (st or fallback) * 0.03
        )
        validation_rate = float(g["needs_validation"].fillna(False).astype(str).str.lower().isin({"true", "1"}).mean())
        conflict_count = int(g["team_conflict_2026"].fillna(False).astype(str).str.lower().isin({"true", "1"}).sum())
        confidence_penalty = validation_rate * 5 + min(conflict_count, 8) * 0.25

        rows.append({
            "team": team,
            "team_strength_2026_v1": round(float(score - confidence_penalty), 1),
            "raw_strength_2026_v1": round(float(score), 1),
            "qb_score": qb,
            "skill_score": skill,
            "ol_score": ol,
            "dl_score": dl,
            "lb_score": lb,
            "db_score": db,
            "st_score": st,
            "top30_depth_score": depth,
            "players": int(len(g)),
            "graded_players": int(g["internal_grade_v1"].notna().sum()),
            "rookies": int(g["is_current_rookie"].fillna(False).astype(str).str.lower().isin({"true", "1"}).sum()),
            "needs_validation": int(g["needs_validation"].fillna(False).astype(str).str.lower().isin({"true", "1"}).sum()),
            "team_conflicts": conflict_count,
            "validation_rate": round(validation_rate, 3),
            "confidence_penalty": round(confidence_penalty, 1),
        })

    teams = pd.DataFrame(rows).sort_values("team_strength_2026_v1", ascending=False).reset_index(drop=True)
    teams["rank"] = teams.index + 1
    report = {
        "teams": int(len(teams)),
        "players_used": int(len(components)),
        "graded_players_used": int(components["internal_grade_v1"].notna().sum()),
        "preview_only_or_ungraded_players": int(components["internal_grade_v1"].isna().sum()),
        "needs_validation_players": int(components["needs_validation"].fillna(False).astype(str).str.lower().isin({"true", "1"}).sum()),
        "top_teams": teams.head(10).to_dict(orient="records"),
        "bottom_teams": teams.tail(10).to_dict(orient="records"),
        "limits": [
            "Uses 2026 preview roster/depth/rookie context, not official final 2026 rosters.",
            "Unmatched rookies use a bounded draft-capital prior until NFL performance exists.",
            "Preview-only and needs-validation rows are included with lower confidence and explicit penalties.",
            "This is a team-strength model, not yet a win-total or Super Bowl probability model.",
        ],
    }
    return teams, report


def write_report(report: dict, path: Path) -> None:
    lines = [
        "# Team Strength 2026 v1",
        "",
        "## Summary",
        "",
        f"- Teams ranked: {report['teams']:,}",
        f"- Players used: {report['players_used']:,}",
        f"- Graded players used: {report['graded_players_used']:,}",
        f"- Preview-only/ungraded players: {report['preview_only_or_ungraded_players']:,}",
        f"- Needs-validation players: {report['needs_validation_players']:,}",
        "",
        "## Top Teams",
        "",
    ]
    for row in report["top_teams"]:
        lines.append(
            f"- #{row['rank']} {row['team']}: {row['team_strength_2026_v1']} "
            f"(QB {row.get('qb_score')}, skill {row.get('skill_score')}, OL {row.get('ol_score')}, "
            f"def {row.get('dl_score')}/{row.get('lb_score')}/{row.get('db_score')}, "
            f"validation penalty {row.get('confidence_penalty')})"
        )
    lines.extend(["", "## Limits", ""])
    lines.extend(f"- {item}" for item in report["limits"])
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    DERIVED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    preview = read_csv(DERIVED / "players_preview_2026.csv")
    grades = read_csv(DERIVED / "internal_player_grades_v1.csv")
    availability = read_csv(DERIVED / "availability_risk_v0.csv")
    if preview.empty or grades.empty or availability.empty:
        raise SystemExit("Missing inputs. Run build_2026_preview_index.py and build_model_suite_v1.py first.")

    components = build_components(preview, grades, availability)
    teams, report = build_team_strength(components)

    components.to_csv(DERIVED / "team_strength_2026_player_components_v1.csv", index=False)
    teams.to_csv(DERIVED / "team_strength_2026_v1.csv", index=False)
    (REPORTS / "team_strength_2026_v1.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_report(report, REPORTS / "team_strength_2026_v1.md")

    print(f"Wrote {DERIVED / 'team_strength_2026_v1.csv'} ({len(teams):,} teams)")
    print(f"Wrote {DERIVED / 'team_strength_2026_player_components_v1.csv'} ({len(components):,} players)")


if __name__ == "__main__":
    main()
