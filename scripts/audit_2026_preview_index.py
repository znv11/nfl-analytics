"""
Audit the additive 2026 preview player index.

Writes reports only. This does not edit the trusted player index or raw data.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"


def truthy(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series.fillna(False)
    return series.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])


def main() -> None:
    path = DERIVED / "players_preview_2026.csv"
    df = pd.read_csv(path, low_memory=False)

    is_master = truthy(df["is_in_players_master"])
    needs_validation = truthy(df["needs_validation"])
    team_conflict = truthy(df["team_conflict_2026"])
    preview_only = ~is_master
    missing_team = df["preview_team"].isna() | (df["preview_team"].astype(str).str.strip() == "")
    missing_position = df["position"].isna() | (df["position"].astype(str).str.strip() == "")
    low_conf = df["preview_confidence"].fillna("") == "low"
    movement = truthy(df["has_roster_movement_2026"])
    depth = truthy(df["has_depth_chart_2026"])
    rookie = truthy(df["is_current_rookie"])

    buckets = {
        "needs_validation": int(needs_validation.sum()),
        "preview_only": int(preview_only.sum()),
        "team_conflict_2026": int(team_conflict.sum()),
        "low_confidence": int(low_conf.sum()),
        "missing_preview_team": int(missing_team.sum()),
        "missing_position": int(missing_position.sum()),
        "movement_without_depth": int((movement & ~depth).sum()),
        "rookie_without_depth": int((rookie & ~depth).sum()),
    }

    duplicate_names = (
        df.groupby("player_name_norm")
        .agg(rows=("player_key", "count"), names=("player_name", lambda s: sorted(set(map(str, s)))[:5]))
        .query("rows > 1")
        .sort_values("rows", ascending=False)
        .head(50)
        .reset_index()
    )

    by_status = df["preview_status"].value_counts(dropna=False).to_dict()
    by_confidence = df["preview_confidence"].value_counts(dropna=False).to_dict()
    by_source = (
        df["preview_sources"]
        .fillna("")
        .str.get_dummies(sep="|")
        .sum()
        .sort_values(ascending=False)
        .to_dict()
    )

    validation_sample_cols = [
        "player_key", "player_name", "position", "preview_team", "latest_local_team",
        "preview_status", "preview_confidence", "preview_sources", "team_evidence_2026",
    ]
    validation_sample = df[needs_validation][validation_sample_cols].head(100)
    conflict_sample = df[team_conflict][validation_sample_cols].head(100)
    preview_only_sample = df[preview_only][validation_sample_cols].head(100)

    REPORTS.mkdir(parents=True, exist_ok=True)
    validation_sample.to_csv(REPORTS / "players_preview_2026_validation_sample.csv", index=False)
    conflict_sample.to_csv(REPORTS / "players_preview_2026_team_conflicts_sample.csv", index=False)
    preview_only_sample.to_csv(REPORTS / "players_preview_2026_preview_only_sample.csv", index=False)

    report = {
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "input": str(path.relative_to(ROOT)),
        "rows": int(len(df)),
        "buckets": buckets,
        "status_counts": by_status,
        "confidence_counts": by_confidence,
        "source_counts": by_source,
        "duplicate_name_groups_top50": duplicate_names.to_dict(orient="records"),
        "sample_files": [
            "data/reports/players_preview_2026_validation_sample.csv",
            "data/reports/players_preview_2026_team_conflicts_sample.csv",
            "data/reports/players_preview_2026_preview_only_sample.csv",
        ],
    }

    json_path = REPORTS / "players_preview_2026_validation.json"
    md_path = REPORTS / "players_preview_2026_validation.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [
        "# 2026 Preview Player Index Validation",
        "",
        f"- Built at: `{report['built_at']}`",
        f"- Input: `{report['input']}`",
        f"- Rows audited: {report['rows']:,}",
        "- Trusted player index overwritten: no",
        "",
        "## Validation Buckets",
    ]
    for key, value in buckets.items():
        lines.append(f"- {key}: {value:,}")
    lines.extend(["", "## Status Counts"])
    for key, value in by_status.items():
        lines.append(f"- {key}: {value:,}")
    lines.extend(["", "## Confidence Counts"])
    for key, value in by_confidence.items():
        lines.append(f"- {key}: {value:,}")
    lines.extend(["", "## Source Counts"])
    for key, value in by_source.items():
        lines.append(f"- {key}: {int(value):,}")
    lines.extend(["", "## Sample Files"])
    for item in report["sample_files"]:
        lines.append(f"- `{item}`")
    lines.extend(["", "## Notes"])
    lines.append("- Team conflicts mean multiple non-local 2026 sources point to different teams.")
    lines.append("- Preview-only rows are useful leads, not validated canonical players.")
    lines.append("- Low-confidence rows should not drive team models until validated or corroborated.")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Wrote {md_path}")
    print(json.dumps(buckets, indent=2))


if __name__ == "__main__":
    main()
