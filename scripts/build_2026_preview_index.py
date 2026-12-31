"""
Build a separate 2026 preview player index.

This is intentionally additive:
- reads trusted local player index plus preview/current data
- writes only data/derived/players_preview_2026.csv
- does not mutate data/derived/players_master.csv or raw data
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
PREVIEW_ROOT = DERIVED / "2026_preview"
REPORTS = ROOT / "data" / "reports"
OVERRIDES_PATH = ROOT / "scripts" / "preview_2026_team_overrides.csv"
IDENTITY_OVERRIDES_PATH = ROOT / "scripts" / "preview_2026_identity_overrides.csv"

TEAM_SOURCE_PRIORITY = {
    "players_master": 10,
    "si_udfa_tracker": 40,
    "footballdb_free_agents": 50,
    "current_rookies_2025_draft_preview": 70,
    "nfl.com_transactions": 80,
    "depth_charts_2026": 90,
    "preview_team_override": 100,
}

NON_PLAYER_NAMES = {
    "a z index",
    "az index",
    "cookie policy",
    "cookie settings",
    "privacy policy",
    "si accessibility statement",
    "takedown policy",
    "terms and conditions",
}

POSITION_PREFIXES = {
    "ed": "EDGE",
    "edge": "EDGE",
    "wr te": "WR/TE",
    "wr": "WR",
    "te": "TE",
    "ol": "OL",
    "ot": "OT",
    "og": "OG",
    "dl": "DL",
    "dt": "DT",
    "de": "DE",
    "lb": "LB",
    "cb": "CB",
    "db": "DB",
    "s": "S",
}


def norm_name(value) -> str:
    text = "" if value is None or pd.isna(value) else str(value)
    text = text.lower()
    text = re.sub(r"[^a-z0-9 ]+", "", text)
    text = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", text)
    return re.sub(r"\s+", " ", text).strip()


def clean_preview_name_and_position(player_name, position=None) -> tuple[str | None, str | None]:
    if player_name is None or pd.isna(player_name):
        return None, position
    raw = str(player_name).strip()
    clean_input_position = None if position is None or pd.isna(position) else position
    if not raw:
        return None, position
    normalized = norm_name(raw)
    if normalized in NON_PLAYER_NAMES:
        return None, position

    for prefix, clean_position in POSITION_PREFIXES.items():
        prefix_text = prefix.replace(" ", "/")
        if raw.lower().startswith(prefix_text.lower() + " "):
            cleaned = raw[len(prefix_text):].strip()
            return cleaned or None, clean_input_position or clean_position
        if normalized.startswith(prefix + " "):
            cleaned = " ".join(raw.split()[1:]).strip()
            return cleaned or None, clean_input_position or clean_position

    return raw, clean_input_position


def slug(value) -> str:
    text = norm_name(value)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "unknown"


def latest_dir(suffix: str | None = None) -> Path | None:
    if not PREVIEW_ROOT.exists():
        return None
    dirs = [p for p in PREVIEW_ROOT.iterdir() if p.is_dir()]
    if suffix:
        dirs = [p for p in dirs if p.name.endswith(suffix)]
    if not dirs:
        return None
    return sorted(dirs, key=lambda p: p.name)[-1]


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def add_source(row: dict, source: str) -> None:
    sources = set(filter(None, str(row.get("preview_sources") or "").split("|")))
    sources.add(source)
    row["preview_sources"] = "|".join(sorted(sources))


def set_preview_team(row: dict, team, source: str) -> None:
    if team is None or pd.isna(team):
        return
    team = str(team)
    priority = TEAM_SOURCE_PRIORITY.get(source, 30)
    evidence = row.setdefault("_team_evidence", {})
    evidence.setdefault(team, set()).add(source)

    current_priority = row.get("_preview_team_priority", 0) or 0
    if not row.get("preview_team") or priority >= current_priority:
        row["preview_team"] = team
        row["team"] = team
        row["preview_team_source"] = source
        row["_preview_team_priority"] = priority


def choose_confidence(row: dict) -> str:
    if row.get("team_conflict_2026") or row.get("needs_validation"):
        if row.get("is_in_players_master") and row.get("has_depth_chart_2026"):
            return "medium"
        return "low"
    if row.get("is_in_players_master") and row.get("has_depth_chart_2026"):
        return "high"
    if row.get("is_in_players_master") or row.get("is_current_rookie"):
        return "medium"
    if "nfl.com_transactions" in str(row.get("preview_sources") or ""):
        return "medium"
    return "low"


def choose_status(row: dict) -> str:
    if row.get("is_in_players_master") and row.get("is_current_rookie"):
        return "known_rookie_preview"
    if row.get("is_in_players_master") and row.get("has_depth_chart_2026"):
        return "known_depth_preview"
    if row.get("is_in_players_master") and row.get("has_roster_movement_2026"):
        return "known_movement_preview"
    if row.get("is_in_players_master"):
        return "known_local"
    if row.get("is_current_rookie"):
        return "rookie_preview_only"
    if row.get("has_roster_movement_2026"):
        return "movement_preview_only"
    if row.get("has_depth_chart_2026"):
        return "depth_preview_only"
    return "preview_only"


def base_rows(players: pd.DataFrame) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for _, p in players.iterrows():
        key = str(p.get("player_key"))
        rows[key] = {
            "player_key": key,
            "matched_player_key": key,
            "aliases": p.get("aliases"),
            "player_name": p.get("player_name"),
            "player_name_norm": norm_name(p.get("player_name")),
            "position": p.get("position"),
            "team": p.get("latest_team"),
            "preview_team": p.get("latest_team"),
            "latest_local_team": p.get("latest_team"),
            "first_season": p.get("first_season"),
            "last_season": p.get("last_season"),
            "sources": p.get("sources"),
            "is_current_local": bool(p.get("is_current_local")),
            "is_in_players_master": True,
            "is_current_rookie": False,
            "has_depth_chart_2026": False,
            "has_roster_movement_2026": False,
            "team_conflict_2026": False,
            "needs_validation": False,
            "preview_sources": "players_master",
            "preview_team_source": "players_master",
            "_preview_team_priority": TEAM_SOURCE_PRIORITY["players_master"],
            "_team_evidence": {p.get("latest_team"): {"players_master"}} if p.get("latest_team") else {},
            "draft_year": None,
            "draft_round": None,
            "draft_pick": None,
            "college": p.get("college"),
        }
    return rows


def find_existing_key(row: pd.Series, players: pd.DataFrame, by_gsis: dict[str, str], by_name: dict[str, str]) -> str | None:
    for col in ("gsis_id", "player_id"):
        val = row.get(col)
        if val is not None and not pd.isna(val) and str(val) in by_gsis:
            return by_gsis[str(val)]
    name = norm_name(row.get("player_name") or row.get("pfr_player_name"))
    if name in by_name:
        return by_name[name]
    return None


def ensure_preview_row(rows: dict[str, dict], player_name: str, key: str | None = None) -> dict:
    if key and key in rows:
        return rows[key]
    preview_key = key or f"preview:2026:{slug(player_name)}"
    if preview_key not in rows:
        rows[preview_key] = {
            "player_key": preview_key,
            "matched_player_key": None,
            "player_name": player_name,
            "player_name_norm": norm_name(player_name),
            "position": None,
            "team": None,
            "preview_team": None,
            "latest_local_team": None,
            "first_season": None,
            "last_season": None,
            "sources": None,
            "is_current_local": False,
            "is_in_players_master": False,
            "is_current_rookie": False,
            "has_depth_chart_2026": False,
            "has_roster_movement_2026": False,
            "team_conflict_2026": False,
            "needs_validation": True,
            "preview_sources": "",
            "preview_team_source": None,
            "_preview_team_priority": 0,
            "_team_evidence": {},
            "draft_year": None,
            "draft_round": None,
            "draft_pick": None,
            "college": None,
        }
    return rows[preview_key]


def apply_team_overrides(rows: dict[str, dict], overrides: pd.DataFrame) -> int:
    if overrides.empty:
        return 0
    by_name = {
        norm_name(row.get("player_name")): key
        for key, row in rows.items()
        if row.get("player_name")
    }
    applied = 0
    for _, override in overrides.iterrows():
        key = override.get("player_key")
        if key is None or pd.isna(key) or str(key) not in rows:
            key = by_name.get(norm_name(override.get("player_name")))
        if not key or key not in rows:
            continue
        team = override.get("override_team")
        if team is None or pd.isna(team):
            continue
        item = rows[str(key)]
        set_preview_team(item, team, "preview_team_override")
        add_source(item, "preview_team_override")
        item["_team_override_applied"] = True
        item["_team_override_reason"] = override.get("reason")
        item["_team_override_sources"] = override.get("sources")
        item["needs_validation"] = False if item.get("is_in_players_master") else item.get("needs_validation")
        applied += 1
    return applied


def apply_identity_overrides(rows: dict[str, dict], overrides: pd.DataFrame) -> int:
    if overrides.empty:
        return 0
    by_name = {
        norm_name(row.get("player_name")): key
        for key, row in rows.items()
        if row.get("player_name")
    }
    applied = 0
    for _, override in overrides.iterrows():
        key = override.get("player_key")
        if key is None or pd.isna(key) or str(key) not in rows:
            key = by_name.get(norm_name(override.get("player_name")))
        if not key or key not in rows:
            continue
        item = rows[str(key)]
        position = override.get("override_position")
        if position is not None and not pd.isna(position) and str(position).strip():
            item["position"] = str(position).strip()
        team = override.get("override_team")
        if team is not None and not pd.isna(team) and str(team).strip():
            set_preview_team(item, str(team).strip(), "preview_identity_override")
        status = override.get("preview_roster_status")
        if status is not None and not pd.isna(status) and str(status).strip():
            item["preview_roster_status"] = str(status).strip()
        add_source(item, "preview_identity_override")
        item["_identity_override_applied"] = True
        item["_identity_override_reason"] = override.get("reason")
        item["_identity_override_sources"] = override.get("sources")
        applied += 1
    return applied


def main() -> None:
    players_path = DERIVED / "players_master.csv"
    players = read_csv(players_path)
    if players.empty:
        raise SystemExit(f"Missing or empty {players_path}")

    structured_dir = latest_dir(None)
    web_dir = latest_dir("_web")
    # The latest non-web structured run has the current-rookie/depth-chart files.
    structured_dirs = [p for p in PREVIEW_ROOT.iterdir() if p.is_dir() and not p.name.endswith("_web")]
    structured_dir = sorted(structured_dirs, key=lambda p: p.name)[-1] if structured_dirs else structured_dir

    rookies = read_csv(structured_dir / "rookies_current_2025_draft_preview.csv") if structured_dir else pd.DataFrame()
    depth = read_csv(structured_dir / "depth_charts_2026_normalized.csv") if structured_dir else pd.DataFrame()
    movement = read_csv(web_dir / "roster_movement_preview_2026.csv") if web_dir else pd.DataFrame()
    overrides = read_csv(OVERRIDES_PATH)
    identity_overrides = read_csv(IDENTITY_OVERRIDES_PATH)

    by_gsis = {}
    for _, p in players.iterrows():
        for col in ("gsis_id", "player_id"):
            val = p.get(col)
            if val is not None and not pd.isna(val):
                by_gsis[str(val)] = str(p.get("player_key"))
    by_name = {}
    for _, p in players.iterrows():
        name = norm_name(p.get("player_name"))
        if name and name not in by_name:
            by_name[name] = str(p.get("player_key"))
    # Nicknames and older spellings (Chigoziem/Chig Okonkwo). Only used when one current player has it.
    alias_keys: dict[str, set[str]] = {}
    for _, p in players[players["is_current_local"].fillna(False).astype(bool)].iterrows():
        for alias in str(p.get("aliases") or "").split("|"):
            if " " in alias:
                alias_keys.setdefault(norm_name(alias), set()).add(str(p.get("player_key")))
    for alias, keys in alias_keys.items():
        if alias not in by_name and len(keys) == 1:
            by_name[alias] = next(iter(keys))

    rows = base_rows(players)

    for _, r in rookies.iterrows():
        name = r.get("player_name") or r.get("pfr_player_name")
        if not name or pd.isna(name):
            continue
        key = find_existing_key(r, players, by_gsis, by_name)
        item = ensure_preview_row(rows, str(name), key)
        item["is_current_rookie"] = True
        item["needs_validation"] = not bool(item.get("is_in_players_master"))
        item["position"] = item.get("position") or r.get("position")
        set_preview_team(item, r.get("team"), "current_rookies_2025_draft_preview")
        item["draft_year"] = r.get("draft_year") or r.get("season") or 2025
        item["draft_round"] = r.get("draft_round") or r.get("round")
        item["draft_pick"] = r.get("draft_ovr") or r.get("pick")
        item["college"] = item.get("college") or r.get("college")
        add_source(item, "current_rookies_2025_draft_preview")

    for _, r in depth.iterrows():
        name = r.get("player_name")
        if not name or pd.isna(name):
            continue
        key = find_existing_key(r, players, by_gsis, by_name)
        item = ensure_preview_row(rows, str(name), key)
        item["has_depth_chart_2026"] = True
        item["needs_validation"] = not bool(item.get("is_in_players_master"))
        item["position"] = item.get("position") or r.get("position")
        set_preview_team(item, r.get("team"), "depth_charts_2026")
        add_source(item, "depth_charts_2026")

    for _, r in movement.iterrows():
        name, cleaned_position = clean_preview_name_and_position(r.get("player_name"), r.get("position"))
        if not name or pd.isna(name):
            continue
        key = find_existing_key(r, players, by_gsis, by_name)
        item = ensure_preview_row(rows, str(name), key)
        item["has_roster_movement_2026"] = True
        item["needs_validation"] = True
        item["position"] = item.get("position") or cleaned_position
        item["college"] = item.get("college") or r.get("college")
        new_team = r.get("team") or r.get("new_team")
        source = str(r.get("source") or "roster_movement_preview_2026")
        set_preview_team(item, new_team, source)
        add_source(item, source)

    identity_overrides_applied = apply_identity_overrides(rows, identity_overrides)
    overrides_applied = apply_team_overrides(rows, overrides)

    for item in rows.values():
        evidence = item.get("_team_evidence", {})
        preview_teams = {team: sorted(sources) for team, sources in evidence.items() if team and team != item.get("latest_local_team")}
        all_non_local_teams = sorted(preview_teams)
        item["team_evidence_2026"] = json.dumps(preview_teams, sort_keys=True)
        item["team_conflict_2026"] = False if item.get("_team_override_applied") else len(all_non_local_teams) > 1
        item["needs_validation"] = bool(
            item.get("needs_validation")
            or item.get("team_conflict_2026")
            or (not item.get("is_in_players_master"))
        )
        item["team_override_applied_2026"] = bool(item.get("_team_override_applied"))
        item["team_override_reason_2026"] = item.get("_team_override_reason")
        item["team_override_sources_2026"] = item.get("_team_override_sources")
        item["identity_override_applied_2026"] = bool(item.get("_identity_override_applied"))
        item["identity_override_reason_2026"] = item.get("_identity_override_reason")
        item["identity_override_sources_2026"] = item.get("_identity_override_sources")
        item["preview_roster_status"] = item.get("preview_roster_status")
        item.pop("_team_evidence", None)
        item.pop("_preview_team_priority", None)
        item.pop("_team_override_applied", None)
        item.pop("_team_override_reason", None)
        item.pop("_team_override_sources", None)
        item.pop("_identity_override_applied", None)
        item.pop("_identity_override_reason", None)
        item.pop("_identity_override_sources", None)

    output = pd.DataFrame(rows.values())
    output["preview_status"] = output.apply(lambda r: choose_status(r.to_dict()), axis=1)
    output["preview_confidence"] = output.apply(lambda r: choose_confidence(r.to_dict()), axis=1)
    output["search_text"] = (
        output["player_name"].fillna("").astype(str) + " "
        + output["aliases"].fillna("").astype(str).str.replace("|", " ", regex=False) + " "
        + output["position"].fillna("").astype(str) + " "
        + output["team"].fillna("").astype(str) + " "
        + output["preview_team"].fillna("").astype(str) + " "
        + output["college"].fillna("").astype(str) + " "
        + output["preview_status"].fillna("").astype(str)
    ).str.lower()

    output = output.sort_values(
        ["is_current_local", "has_depth_chart_2026", "is_current_rookie", "has_roster_movement_2026", "player_name"],
        ascending=[False, False, False, False, True],
        na_position="last",
    )

    out_path = DERIVED / "players_preview_2026.csv"
    output.to_csv(out_path, index=False)

    stats = {
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "inputs": {
            "players_master": str(players_path.relative_to(ROOT)),
            "structured_preview_dir": str(structured_dir.relative_to(ROOT)) if structured_dir else None,
            "web_preview_dir": str(web_dir.relative_to(ROOT)) if web_dir else None,
        },
        "rows": int(len(output)),
        "players_master_rows": int(len(players)),
        "preview_only_rows": int((~output["is_in_players_master"].fillna(False)).sum()),
        "current_rookie_rows": int(output["is_current_rookie"].fillna(False).sum()),
        "depth_chart_rows": int(output["has_depth_chart_2026"].fillna(False).sum()),
        "roster_movement_rows": int(output["has_roster_movement_2026"].fillna(False).sum()),
        "team_conflicts": int(output["team_conflict_2026"].fillna(False).sum()),
        "team_overrides_applied": int(overrides_applied),
        "identity_overrides_applied": int(identity_overrides_applied),
        "needs_validation": int(output["needs_validation"].fillna(False).sum()),
        "status_counts": output["preview_status"].value_counts(dropna=False).to_dict(),
        "confidence_counts": output["preview_confidence"].value_counts(dropna=False).to_dict(),
    }

    REPORTS.mkdir(parents=True, exist_ok=True)
    report_json = REPORTS / "players_preview_2026_report.json"
    report_md = REPORTS / "players_preview_2026_report.md"
    report_json.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    lines = [
        "# 2026 Preview Player Index Report",
        "",
        f"- Built at: `{stats['built_at']}`",
        f"- Output: `data/derived/players_preview_2026.csv`",
        "- Trusted player index overwritten: no",
        "",
        "## Counts",
        f"- Total preview index rows: {stats['rows']:,}",
        f"- Trusted players included: {stats['players_master_rows']:,}",
        f"- Preview-only players: {stats['preview_only_rows']:,}",
        f"- Current rookie rows flagged: {stats['current_rookie_rows']:,}",
        f"- 2026 depth-chart rows flagged: {stats['depth_chart_rows']:,}",
        f"- 2026 roster-movement rows flagged: {stats['roster_movement_rows']:,}",
        f"- Team conflicts flagged: {stats['team_conflicts']:,}",
        f"- Team overrides applied: {stats['team_overrides_applied']:,}",
        f"- Identity overrides applied: {stats['identity_overrides_applied']:,}",
        f"- Rows needing validation: {stats['needs_validation']:,}",
        "",
        "## Status Counts",
    ]
    for key, value in stats["status_counts"].items():
        lines.append(f"- {key}: {value:,}")
    lines.extend(["", "## Notes"])
    lines.append("- This file is a preview/search layer, not the canonical trusted player index.")
    lines.append("- Preview-only rows should be treated as current-context leads until validated.")
    lines.append("- Current rookies come from the 2025 draft class because that class feeds the upcoming 2026 season context.")
    report_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Wrote {out_path} ({len(output):,} rows)")
    print(f"Wrote {report_md}")


if __name__ == "__main__":
    main()
