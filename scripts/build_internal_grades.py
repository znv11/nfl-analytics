"""
Build v0 internal player grades and a data viability report.

Local-only by design:
- reads existing data/derived, data/master, and models CSVs
- writes generated outputs under data/derived and data/reports
- does not mutate raw source files
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"

OFFENSE = {"QB", "RB", "WR", "TE", "FB"}
OL = {"C", "G", "T", "OT", "OG", "OL"}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def clean_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def pos_group(pos) -> str:
    p = "" if pd.isna(pos) else str(pos).upper()
    if p in OFFENSE:
        return "offense"
    if p in OL:
        return "ol"
    if p:
        return "defense"
    return "unknown"


def first_present(row: pd.Series, cols: list[str]):
    for col in cols:
        if col in row.index and pd.notna(row[col]):
            return row[col]
    return np.nan


def percentile(series: pd.Series) -> pd.Series:
    values = clean_num(series)
    if values.notna().sum() < 3:
        return pd.Series(np.nan, index=series.index)
    return values.rank(pct=True) * 100


def weighted_grade(row: pd.Series) -> float | None:
    parts = []
    if pd.notna(row.get("pff_grade")):
        parts.append((float(row["pff_grade"]), 0.60))
    if pd.notna(row.get("epa_score")):
        parts.append((float(row["epa_score"]), 0.25))
    if pd.notna(row.get("availability_score")):
        parts.append((float(row["availability_score"]), 0.15))
    if not parts:
        return None
    total_weight = sum(weight for _, weight in parts)
    return round(sum(value * weight for value, weight in parts) / total_weight, 1)


def confidence(row: pd.Series) -> str:
    score = 0
    if pd.notna(row.get("pff_grade")):
        score += 2
    if pd.notna(row.get("epa_score")):
        score += 1
    if pd.notna(row.get("games")):
        score += 1
    if bool(row.get("has_master_v5")):
        score += 1
    if bool(row.get("has_roster")):
        score += 1
    if score >= 5:
        return "high"
    if score >= 3:
        return "medium"
    return "low"


def grade_bucket(grade) -> str:
    if pd.isna(grade):
        return "ungraded"
    g = float(grade)
    if g >= 85:
        return "elite"
    if g >= 75:
        return "strong"
    if g >= 65:
        return "starter"
    if g >= 55:
        return "depth"
    return "risk"


def add_season_grades(seasons: pd.DataFrame) -> pd.DataFrame:
    df = seasons.copy()
    df["position_group"] = df["position"].map(pos_group)
    df["season"] = clean_num(df["season"]).astype("Int64")
    df["games"] = clean_num(df.get("games", pd.Series(np.nan, index=df.index)))

    for col in [
        "pff_off_grades_offense",
        "pff_def_grades_defense",
        "pff_blk_grades_pass_block",
        "passing_epa",
        "rushing_epa",
        "receiving_epa",
    ]:
        if col in df.columns:
            df[col] = clean_num(df[col])

    df["pff_grade"] = df.apply(
        lambda row: first_present(
            row,
            ["pff_off_grades_offense"]
            if row["position_group"] == "offense"
            else ["pff_blk_grades_pass_block"]
            if row["position_group"] == "ol"
            else ["pff_def_grades_defense"],
        ),
        axis=1,
    )
    fallback = df.apply(
        lambda row: first_present(
            row,
            ["pff_off_grades_offense", "pff_def_grades_defense", "pff_blk_grades_pass_block"],
        ),
        axis=1,
    )
    df["pff_grade"] = df["pff_grade"].fillna(fallback)

    epa_cols = [c for c in ["passing_epa", "rushing_epa", "receiving_epa"] if c in df.columns]
    df["epa_total"] = df[epa_cols].fillna(0).sum(axis=1) if epa_cols else np.nan
    df.loc[df[epa_cols].isna().all(axis=1), "epa_total"] = np.nan
    df["epa_score"] = df.groupby(["season", "position_group"])["epa_total"].transform(percentile)
    df["availability_score"] = (df["games"].clip(lower=0, upper=17) / 17 * 100).round(1)
    df["season_grade"] = df.apply(weighted_grade, axis=1)
    df["season_confidence"] = df.apply(confidence, axis=1)
    df["grade_bucket"] = df["season_grade"].map(grade_bucket)
    return df


def latest_player_grades(season_grades: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    graded = season_grades[season_grades["season_grade"].notna()].copy()
    if graded.empty:
        return pd.DataFrame()

    graded = graded.sort_values(["player_key", "season"])
    rows = []
    for key, group in graded.groupby("player_key"):
        recent = group.tail(3).copy()
        weights = np.array([0.2, 0.3, 0.5])[-len(recent):]
        grade = np.average(recent["season_grade"], weights=weights)
        latest = recent.iloc[-1]
        pff_seasons = int(recent["pff_grade"].notna().sum())
        rows.append(
            {
                "player_key": key,
                "internal_grade": round(float(grade), 1),
                "grade_bucket": grade_bucket(grade),
                "grade_confidence": "high" if len(recent) >= 3 and pff_seasons >= 2 else "medium" if pff_seasons else "low",
                "latest_graded_season": int(latest["season"]),
                "graded_seasons": int(len(recent)),
                "latest_season_grade": latest["season_grade"],
                "latest_position_group": latest["position_group"],
            }
        )

    out = pd.DataFrame(rows)
    identity_cols = [
        "player_key", "player_name", "position", "latest_team", "first_season",
        "last_season", "is_current_local", "sources",
    ]
    identity = players[[c for c in identity_cols if c in players.columns]].copy()
    out = out.merge(identity, on="player_key", how="left")
    return out.sort_values(
        ["is_current_local", "internal_grade", "latest_graded_season"],
        ascending=[False, False, False],
        na_position="last",
    )


def viability_report(season_grades: pd.DataFrame, player_grades: pd.DataFrame) -> tuple[dict, str]:
    df = season_grades.copy()
    df = df[df["season_grade"].notna()].sort_values(["player_key", "season"])
    df["next_season_grade"] = df.groupby("player_key")["season_grade"].shift(-1)
    df["next_season"] = df.groupby("player_key")["season"].shift(-1)
    backtest = df[(df["next_season"] == df["season"] + 1) & df["next_season_grade"].notna()].copy()

    groups = []
    for group_name, g in backtest.groupby("position_group"):
        if len(g) < 50:
            continue
        corr = g["season_grade"].corr(g["next_season_grade"])
        cutoff_now = g["season_grade"].quantile(0.8)
        cutoff_next = g["next_season_grade"].quantile(0.8)
        top = g[g["season_grade"] >= cutoff_now]
        hit_rate = float((top["next_season_grade"] >= cutoff_next).mean()) if len(top) else np.nan
        groups.append(
            {
                "position_group": group_name,
                "samples": int(len(g)),
                "year_to_year_grade_corr": None if pd.isna(corr) else round(float(corr), 3),
                "top_quintile_repeat_rate": None if pd.isna(hit_rate) else round(hit_rate, 3),
            }
        )

    coverage = {
        "graded_player_seasons": int(season_grades["season_grade"].notna().sum()),
        "pff_graded_player_seasons": int(season_grades["pff_grade"].notna().sum()),
        "epa_player_seasons": int(season_grades["epa_score"].notna().sum()),
        "players_with_internal_grade": int(len(player_grades)),
        "current_players_with_internal_grade": int(player_grades["is_current_local"].fillna(False).sum())
        if "is_current_local" in player_grades
        else 0,
        "backtest_player_seasons": int(len(backtest)),
    }

    report = {
        "coverage": coverage,
        "backtest_by_position_group": groups,
        "can_do_now": [
            "Build transparent in-house player grades from local PFF, EPA, and availability data.",
            "Backtest grade stability and next-season signal on historical local seasons.",
            "Expose model confidence so thin-data players do not look as certain as fully graded players.",
            "Rank current/local players using only local derived files.",
        ],
        "needs_outside_or_user_help": [
            "True 2026 draft class, rookie signings, updated rosters, depth charts, and transactions.",
            "Fresh injury/news/off-field context unless it already exists locally.",
            "Current paid-source refreshes if subscriptions or cookies have expired.",
        ],
        "known_limits": [
            "This v0 grade is transparent and useful for triage, but it is not yet a trained prediction model.",
            "Defensive and offensive line outcomes have less EPA-style signal in the current derived table.",
            "Current local files do not fully cover the upcoming 2026 season.",
        ],
    }

    lines = [
        "# Internal Model Viability v0",
        "",
        "## Coverage",
    ]
    for key, value in coverage.items():
        lines.append(f"- {key.replace('_', ' ').title()}: {value:,}")

    lines.extend(["", "## Backtest Signal"])
    if groups:
        for item in groups:
            lines.append(
                "- {position_group}: {samples:,} samples, year-to-year corr {corr}, top-quintile repeat {hit}".format(
                    position_group=item["position_group"],
                    samples=item["samples"],
                    corr=item["year_to_year_grade_corr"],
                    hit=item["top_quintile_repeat_rate"],
                )
            )
    else:
        lines.append("- Not enough paired season samples for a reliable grouped backtest.")

    lines.extend(["", "## Can Do Internally Now"])
    lines.extend(f"- {item}" for item in report["can_do_now"])
    lines.extend(["", "## Needs Outside Data Or Your Help"])
    lines.extend(f"- {item}" for item in report["needs_outside_or_user_help"])
    lines.extend(["", "## Known Limits"])
    lines.extend(f"- {item}" for item in report["known_limits"])

    top_current = player_grades[player_grades["is_current_local"].fillna(False)].head(12)
    if not top_current.empty:
        lines.extend(["", "## Top Current Local Grades"])
        for _, row in top_current.iterrows():
            lines.append(
                f"- {row['player_name']} ({row.get('position')}, {row.get('latest_team')}): "
                f"{row['internal_grade']} {row['grade_bucket']} / {row['grade_confidence']}"
            )

    return report, "\n".join(lines) + "\n"


def main() -> None:
    DERIVED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    players = read_csv(DERIVED / "players_master.csv")
    seasons = read_csv(DERIVED / "player_seasons.csv")
    if players.empty or seasons.empty:
        raise SystemExit("Missing derived player index. Run scripts/build_player_index.py first.")

    season_grades = add_season_grades(seasons)
    player_grades = latest_player_grades(season_grades, players)
    report, markdown = viability_report(season_grades, player_grades)

    season_path = DERIVED / "internal_player_season_grades.csv"
    player_path = DERIVED / "internal_player_grades.csv"
    json_path = REPORTS / "internal_model_viability.json"
    md_path = REPORTS / "internal_model_viability.md"

    season_grades.to_csv(season_path, index=False)
    player_grades.to_csv(player_path, index=False)
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")

    print(f"Wrote {player_path} ({len(player_grades):,} rows)")
    print(f"Wrote {season_path} ({len(season_grades):,} rows)")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
