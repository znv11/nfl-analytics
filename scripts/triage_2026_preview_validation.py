"""
Triage 2026 preview validation issues without mutating the preview index.

Outputs:
- data/reports/preview_2026_validation_triage.md
- data/reports/preview_2026_team_conflict_triage.csv
- data/reports/preview_2026_missing_identity_triage.csv

This script is intentionally report-only. It helps separate likely-safe cleanup
from genuine uncertainty before any generated preview index changes are made.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"

SOURCE_PRIORITY = {
    "players_master": 10,
    "si_udfa_tracker": 40,
    "footballdb_free_agents": 50,
    "current_rookies_2025_draft_preview": 70,
    "nfl.com_transactions": 80,
    "depth_charts_2026": 90,
}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def truthy(series: pd.Series) -> pd.Series:
    if series.empty:
        return series.astype(bool)
    if series.dtype == bool:
        return series.fillna(False)
    return series.fillna(False).astype(str).str.lower().isin({"true", "1", "yes", "y"})


def parse_evidence(value) -> dict[str, list[str]]:
    if value is None or pd.isna(value):
        return {}
    text = str(value).strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        try:
            parsed = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            return {}
    if not isinstance(parsed, dict):
        return {}
    return {
        str(team): sorted(str(source) for source in sources)
        for team, sources in parsed.items()
        if team and isinstance(sources, (list, tuple, set))
    }


def team_score(sources: list[str]) -> tuple[int, int]:
    max_priority = max((SOURCE_PRIORITY.get(source, 30) for source in sources), default=0)
    return max_priority, len(set(sources))


def conflict_rows(df: pd.DataFrame) -> pd.DataFrame:
    conflicts = df[truthy(df["team_conflict_2026"])].copy()
    rows = []
    for _, row in conflicts.iterrows():
        evidence = parse_evidence(row.get("team_evidence_2026"))
        ranked = sorted(
            evidence.items(),
            key=lambda item: (*team_score(item[1]), item[0]),
            reverse=True,
        )
        suggested_team = ranked[0][0] if ranked else row.get("preview_team")
        suggested_sources = ranked[0][1] if ranked else []
        selected_sources = evidence.get(str(row.get("preview_team")), [])
        selected_score = team_score(selected_sources)
        suggested_score = team_score(suggested_sources)
        alternative_count = max(len(evidence) - 1, 0)
        if suggested_team == row.get("preview_team") and suggested_score[1] >= 2:
            bucket = "likely_selected_team_ok_corrobated"
        elif suggested_team == row.get("preview_team"):
            bucket = "selected_team_highest_priority"
        elif suggested_score > selected_score:
            bucket = "suggest_override_candidate"
        else:
            bucket = "manual_review"
        rows.append({
            "player_key": row.get("player_key"),
            "matched_player_key": row.get("matched_player_key"),
            "player_name": row.get("player_name"),
            "position": row.get("position"),
            "preview_team": row.get("preview_team"),
            "latest_local_team": row.get("latest_local_team"),
            "suggested_team": suggested_team,
            "suggested_sources": "|".join(suggested_sources),
            "selected_sources": "|".join(selected_sources),
            "alternative_team_count": alternative_count,
            "preview_status": row.get("preview_status"),
            "preview_confidence": row.get("preview_confidence"),
            "triage_bucket": bucket,
            "team_evidence_2026": row.get("team_evidence_2026"),
        })
    if not rows:
        return pd.DataFrame(columns=[
            "player_key", "matched_player_key", "player_name", "position",
            "preview_team", "latest_local_team", "suggested_team",
            "suggested_sources", "selected_sources", "alternative_team_count",
            "preview_status", "preview_confidence", "triage_bucket",
            "team_evidence_2026",
        ])
    return pd.DataFrame(rows).sort_values(["triage_bucket", "player_name"])


def missing_identity_rows(df: pd.DataFrame) -> pd.DataFrame:
    missing = df[df["preview_team"].isna() | df["position"].isna()].copy()
    keep = [
        "player_key", "matched_player_key", "player_name", "position",
        "preview_team", "latest_local_team", "preview_status",
        "preview_confidence", "preview_sources", "preview_roster_status",
        "team_evidence_2026",
    ]
    return missing[[c for c in keep if c in missing.columns]].sort_values(
        ["preview_status", "player_name"],
        na_position="last",
    )


def write_report(df: pd.DataFrame, conflicts: pd.DataFrame, missing: pd.DataFrame) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    conflicts.to_csv(REPORTS / "preview_2026_team_conflict_triage.csv", index=False)
    missing.to_csv(REPORTS / "preview_2026_missing_identity_triage.csv", index=False)

    needs = truthy(df["needs_validation"])
    low_conf = df["preview_confidence"].fillna("") == "low"
    preview_only = ~truthy(df["is_in_players_master"])
    missing_team = missing["preview_team"].isna() if "preview_team" in missing.columns else pd.Series(dtype=bool)
    missing_position = missing["position"].isna() if "position" in missing.columns else pd.Series(dtype=bool)
    missing_both = missing_team & missing_position
    roster_status = missing.get("preview_roster_status", pd.Series("", index=missing.index)).fillna("")
    free_agent_no_team = missing_team & (roster_status == "free_agent")
    unassigned_rookie_no_team = missing_team & missing["preview_status"].fillna("").astype(str).str.contains("rookie")
    lines = [
        "# 2026 Preview Validation Triage",
        "",
        "Report-only triage. No trusted or preview data files are changed by this script.",
        "",
        "## Summary",
        "",
        f"- preview rows: {len(df):,}",
        f"- needs validation: {int(needs.sum()):,}",
        f"- low confidence: {int(low_conf.sum()):,}",
        f"- preview-only: {int(preview_only.sum()):,}",
        f"- team conflicts: {len(conflicts):,}",
        f"- missing team or position: {len(missing):,}",
        f"- missing team: {int(missing_team.sum()):,}",
        f"- missing position: {int(missing_position.sum()):,}",
        f"- missing both: {int(missing_both.sum()):,}",
        f"- free-agent/no-team rows: {int(free_agent_no_team.sum()):,}",
        f"- rookie/no-team rows: {int(unassigned_rookie_no_team.sum()):,}",
        "",
        "## Team Conflict Buckets",
        "",
    ]
    if conflicts.empty:
        lines.append("- No team conflicts.")
    else:
        for bucket, count in conflicts["triage_bucket"].value_counts().sort_index().items():
            lines.append(f"- {bucket}: {count}")
        lines.extend([
            "",
            "| Player | Current | Suggested | Bucket | Evidence |",
            "|---|---|---|---|---|",
        ])
        for _, row in conflicts.iterrows():
            lines.append(
                f"| {row['player_name']} | {row['preview_team']} | {row['suggested_team']} | "
                f"{row['triage_bucket']} | `{row['team_evidence_2026']}` |"
            )

    lines.extend([
        "",
        "## Missing Team/Position",
        "",
    ])
    if missing.empty:
        lines.append("- No missing team/position rows.")
    else:
        lines.append("Counts below are report-only triage; they do not modify the trusted player index.")
        lines.append("")
        lines.append("| Player | Pos | Team | Status | Roster Status | Sources |")
        lines.append("|---|---|---|---|---|---|")
        for _, row in missing.head(60).iterrows():
            lines.append(
                f"| {row.get('player_name')} | {row.get('position') or '-'} | "
                f"{row.get('preview_team') or '-'} | {row.get('preview_status')} | "
                f"{row.get('preview_roster_status') or '-'} | "
                f"{row.get('preview_sources') or '-'} |"
            )

    lines.extend(["", "## Next Safe Actions", ""])
    if conflicts.empty:
        lines.append("- Team conflicts are clear; focus next on rookie/no-team rows and low-confidence preview-only coverage.")
    else:
        lines.append("- Convert only clear/corroborated suggestions into a small generated override file.")
        lines.append("- Rebuild `players_preview_2026.csv` from source scripts after applying overrides.")
    lines.extend([
        "- Re-run `scripts/audit_2026_preview_index.py`, `scripts/smoke_preview_api.py`, and team strength scripts.",
        "- Do not edit `data/nflverse` or `players_master.csv` for these preview-only corrections.",
    ])
    (REPORTS / "preview_2026_validation_triage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    preview = read_csv(DERIVED / "players_preview_2026.csv")
    if preview.empty:
        raise FileNotFoundError("Missing data/derived/players_preview_2026.csv")
    conflicts = conflict_rows(preview)
    missing = missing_identity_rows(preview)
    write_report(preview, conflicts, missing)
    print(
        "preview triage complete: "
        f"conflicts={len(conflicts)} missing_identity={len(missing)}"
    )
    if not conflicts.empty:
        print(conflicts[["player_name", "preview_team", "suggested_team", "triage_bucket"]].to_string(index=False))


if __name__ == "__main__":
    main()
