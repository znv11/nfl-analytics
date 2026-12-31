"""
Pull a safe 2026 public-data preview.

This script is intentionally non-destructive:
- pulls only public/free data from nflverse
- writes to a timestamped folder under data/derived/2026_preview/
- never writes to data/nflverse or other raw source folders
- emits a markdown/json report under data/reports/
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from download_utils import NFLVERSE_URL, read_url


ROOT = Path(__file__).resolve().parents[1]
PREVIEW_ROOT = ROOT / "data" / "derived" / "2026_preview"
REPORTS = ROOT / "data" / "reports"
SEASON = 2026
CURRENT_ROOKIE_DRAFT_SEASON = 2025


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def safe_cols(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    return df[[c for c in cols if c in df.columns]].copy()


def clean_depth(depth: pd.DataFrame) -> pd.DataFrame:
    if depth.empty:
        return depth

    out = depth.copy()
    out["season"] = SEASON
    if "dt" in out.columns:
        out["depth_date"] = pd.to_datetime(out["dt"], errors="coerce")
    else:
        out["depth_date"] = pd.NaT

    rename = {
        "pos_abb": "position",
        "pos_name": "position_name",
        "pos_grp": "position_group",
    }
    out = out.rename(columns={k: v for k, v in rename.items() if k in out.columns})
    cols = [
        "season", "depth_date", "team", "player_name", "gsis_id", "espn_id",
        "position", "position_name", "position_group", "depth_team",
        "formation", "depth_position",
    ]
    out = safe_cols(out, cols)
    sort_cols = [c for c in ["team", "player_name", "position", "depth_date"] if c in out.columns]
    if sort_cols:
        out = out.sort_values(sort_cols, na_position="first")
    dedupe_cols = [c for c in ["team", "player_name", "position"] if c in out.columns]
    if dedupe_cols:
        out = out.drop_duplicates(dedupe_cols, keep="last")
    return out


def build_rookie_preview(draft: pd.DataFrame, combine: pd.DataFrame, label: str) -> pd.DataFrame:
    if draft.empty and combine.empty:
        return pd.DataFrame()

    draft_cols = [
        "season", "round", "pick", "team", "gsis_id", "pfr_player_id",
        "pfr_player_name", "position", "category", "side", "college",
    ]
    d = safe_cols(draft, draft_cols).rename(columns={"pfr_player_name": "player_name"})

    combine_cols = [
        "season", "draft_year", "draft_team", "draft_round", "draft_ovr",
        "pfr_id", "cfb_id", "player_name", "pos", "school", "ht", "wt",
        "forty", "bench", "vertical", "broad_jump", "cone", "shuttle",
    ]
    c = safe_cols(combine, combine_cols).rename(columns={"pos": "position", "school": "combine_school"})

    if d.empty:
        rookies = c.copy()
    elif c.empty:
        rookies = d.copy()
    else:
        rookies = d.merge(
            c,
            on=["player_name", "position"],
            how="outer",
            suffixes=("_draft", "_combine"),
        )
        if "season_draft" in rookies.columns:
            rookies["season"] = rookies["season_draft"].fillna(rookies.get("season_combine"))
            rookies = rookies.drop(columns=[col for col in ["season_draft", "season_combine"] if col in rookies.columns])

    if "season" not in rookies.columns:
        rookies["season"] = CURRENT_ROOKIE_DRAFT_SEASON
    rookies["season"] = pd.to_numeric(rookies["season"], errors="coerce").fillna(CURRENT_ROOKIE_DRAFT_SEASON).astype(int)
    rookies["preview_label"] = label
    return rookies.sort_values(["round", "pick", "player_name"], na_position="last")


def pull_sources() -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    def seasons(path, year):
        df = read_url(NFLVERSE_URL + path)
        return df[df["season"] == year]

    data = {}
    errors = {}
    pulls = {
        "schedules_2026": lambda: seasons("schedules/games.csv", SEASON),
        "draft_picks_current_rookies_2025": lambda: seasons("draft_picks/draft_picks.parquet", CURRENT_ROOKIE_DRAFT_SEASON),
        "combine_current_rookies_2025": lambda: seasons("combine/combine.parquet", CURRENT_ROOKIE_DRAFT_SEASON),
        "draft_picks_candidate_2026": lambda: seasons("draft_picks/draft_picks.parquet", SEASON),
        "combine_candidate_2026": lambda: seasons("combine/combine.parquet", SEASON),
        "depth_charts_2026_raw": lambda: read_url(f"{NFLVERSE_URL}depth_charts/depth_charts_{SEASON}.parquet"),
    }

    for name, fn in pulls.items():
        try:
            data[name] = fn()
            if data[name].empty:
                errors[name] = 'download was empty'
        except Exception as exc:
            data[name] = pd.DataFrame()
            errors[name] = f"{type(exc).__name__}: {str(exc)[:240]}"

    return data, errors


def summarize(name: str, df: pd.DataFrame) -> dict:
    seasons = []
    if "season" in df.columns and not df.empty:
        seasons = sorted(pd.to_numeric(df["season"], errors="coerce").dropna().astype(int).unique().tolist())
    return {
        "name": name,
        "rows": int(len(df)),
        "columns": int(df.shape[1]) if hasattr(df, "shape") else 0,
        "seasons": seasons,
        "sample_columns": list(df.columns[:15]) if hasattr(df, "columns") else [],
    }


def write_report(report: dict, md_path: Path) -> None:
    lines = [
        "# 2026 Preview Import Report",
        "",
        f"- Run ID: `{report['run_id']}`",
        f"- Output directory: `{report['output_dir']}`",
        "- Raw project data overwritten: no",
        "",
        "## Outputs",
    ]
    for item in report["outputs"]:
        lines.append(f"- `{item['file']}`: {item['rows']:,} rows x {item['columns']} cols")

    lines.extend(["", "## Source Pulls"])
    for item in report["sources"]:
        season_text = ", ".join(str(s) for s in item["seasons"]) or "n/a"
        lines.append(f"- {item['name']}: {item['rows']:,} rows x {item['columns']} cols, seasons {season_text}")

    if report["errors"]:
        lines.extend(["", "## Errors"])
        lines.extend(f"- {name}: {err}" for name, err in report["errors"].items())

    lines.extend(["", "## Known Gaps"])
    lines.extend(f"- {gap}" for gap in report["known_gaps"])
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Pull and validate but do not write preview CSVs.")
    parser.add_argument("--run-id", default=now_stamp())
    args = parser.parse_args()

    REPORTS.mkdir(parents=True, exist_ok=True)
    out_dir = PREVIEW_ROOT / args.run_id
    data, errors = pull_sources()
    if errors:
        raise SystemExit(f"Nothing written. Downloads failed: {errors}")

    cleaned_depth = clean_depth(data["depth_charts_2026_raw"])
    rookie_preview = build_rookie_preview(
        data["draft_picks_current_rookies_2025"],
        data["combine_current_rookies_2025"],
        "current_rookies_2025_draft",
    )
    candidate_preview = build_rookie_preview(
        data["draft_picks_candidate_2026"],
        data["combine_candidate_2026"],
        "candidate_2026_draft",
    )
    outputs = {
        "schedules_2026.csv": data["schedules_2026"],
        "draft_picks_current_rookies_2025.csv": data["draft_picks_current_rookies_2025"],
        "combine_current_rookies_2025.csv": data["combine_current_rookies_2025"],
        "draft_picks_candidate_2026.csv": data["draft_picks_candidate_2026"],
        "combine_candidate_2026.csv": data["combine_candidate_2026"],
        "depth_charts_2026_raw.csv": data["depth_charts_2026_raw"],
        "depth_charts_2026_normalized.csv": cleaned_depth,
        "rookies_current_2025_draft_preview.csv": rookie_preview,
        "rookies_candidate_2026_draft_preview.csv": candidate_preview,
    }

    source_summary = [summarize(name, df) for name, df in data.items()]
    output_summary = [
        {"file": name, "rows": int(len(df)), "columns": int(df.shape[1])}
        for name, df in outputs.items()
    ]
    report = {
        "run_id": args.run_id,
        "output_dir": str(out_dir.relative_to(ROOT)),
        "dry_run": bool(args.dry_run),
        "sources": source_summary,
        "outputs": output_summary,
        "errors": errors,
        "known_gaps": [
            "This preview does not include 2026 weekly rosters, injuries, snap counts, or seasonal stats.",
            "Draft season 2025 is the 2025 rookie class.",
            "Draft season 2026 is the 2026 draft class.",
            "Depth chart data is public but needs validation before it becomes roster truth.",
            "Rookie preview rows are draft/combine context, not trained rookie projections yet.",
        ],
    }

    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=False)
        for name, df in outputs.items():
            df.to_csv(out_dir / name, index=False)
        (out_dir / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    suffix = "dry_run" if args.dry_run else args.run_id
    json_path = REPORTS / f"preview_2026_import_{suffix}.json"
    md_path = REPORTS / f"preview_2026_import_{suffix}.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_report(report, md_path)

    for item in output_summary:
        print(f"{item['file']}: {item['rows']:,} rows x {item['columns']} cols")
    print(f"Report: {md_path}")
    if args.dry_run:
        print("Dry run only: no preview CSVs written.")
    else:
        print(f"Preview files written to {out_dir}")


if __name__ == "__main__":
    main()
