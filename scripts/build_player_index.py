"""
Build local player index and player-season coverage tables.

This script is intentionally local-only:
- reads existing files under data/nflverse/
- writes new generated files under data/derived/ and data/reports/
- does not mutate raw source files
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"


def rel(path: str) -> Path:
    return ROOT / path


def read_csv(path: str, cols: list[str] | None = None) -> pd.DataFrame:
    full = rel(path)
    if not full.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(full, usecols=cols, low_memory=False)
    except ValueError:
        return pd.read_csv(full, low_memory=False)


def clean_str(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text if text and text.lower() != "nan" else None


def clean_int(value):
    if value is None or pd.isna(value):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def name_key(name: str | None) -> str | None:
    if not name:
        return None
    key = re.sub(r"[^a-z0-9 ]+", "", name.lower())
    key = re.sub(r"\s+", " ", key).strip()
    return key or None


def player_key(row: dict) -> str | None:
    for field in ("gsis_id", "player_id"):
        val = clean_str(row.get(field))
        if val:
            return f"gsis:{val}"
    for field in ("pfr_id", "pfr_player_id"):
        val = clean_str(row.get(field))
        if val:
            return f"pfr:{val}"
    val = name_key(clean_str(row.get("player_name")))
    if val:
        return f"name:{val}"
    return None


def by_week(df: pd.DataFrame) -> pd.DataFrame:
    """Put roster rows in time order. The nflverse file is not sorted, and later rows win ties."""
    return df.sort_values(["season", "week"], kind="stable") if not df.empty else df


def append_records(records: list[dict], df: pd.DataFrame, source: str, mapping: dict[str, str]):
    if df.empty:
        return
    for _, raw in df.iterrows():
        rec = {"sources": source}
        for out_col, in_col in mapping.items():
            if in_col in raw.index:
                rec[out_col] = raw.get(in_col)
        key = player_key(rec)
        if key:
            rec["player_key"] = key
            records.append(rec)


def collapse_players(records: list[dict], official_names: dict[str, str]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()

    rows = pd.DataFrame(records)
    grouped = []

    for key, g in rows.groupby("player_key", dropna=False):
        out = {"player_key": key}

        for col in [
            "player_id", "gsis_id", "pfr_id", "pfr_player_id", "espn_id", "pff_id",
            "player_name", "first_name", "last_name", "position", "birth_date",
            "height", "weight", "college", "headshot_url",
        ]:
            vals = [clean_str(v) for v in g[col].tolist()] if col in g else []
            vals = [v for v in vals if v]
            out[col] = vals[-1] if vals else None

        if not out.get("player_name"):
            first = out.get("first_name") or ""
            last = out.get("last_name") or ""
            full = f"{first} {last}".strip()
            out["player_name"] = full or None

        # Roster files spell names inconsistently (AJ/A.J., missing Jr.). Other spellings stay as aliases.
        out["player_name"] = official_names.get(key) or out["player_name"]

        seasons = []
        for col in ("season", "draft_year", "rookie_year", "entry_year"):
            if col in g:
                seasons.extend([clean_int(v) for v in g[col].tolist()])
        seasons = sorted({s for s in seasons if s is not None})
        out["first_season"] = seasons[0] if seasons else None
        out["last_season"] = seasons[-1] if seasons else None

        teams = []
        latest_team = None
        latest_position = None
        latest_named_rows = g.copy()
        if "season" in latest_named_rows:
            latest_named_rows["_season_int"] = latest_named_rows["season"].map(clean_int)
            latest_named_rows = latest_named_rows.sort_values(
                "_season_int", na_position="first", kind="stable"
            )
        for _, team_row in latest_named_rows.iterrows():
            team_val = clean_str(team_row.get("team")) or clean_str(team_row.get("current_team"))
            pos_val = clean_str(team_row.get("position"))
            if team_val:
                teams.append(team_val)
                latest_team = team_val
            if pos_val:
                latest_position = pos_val
        if "draft_team" in g:
            teams.extend([clean_str(v) for v in g["draft_team"].tolist()])
        teams = [t for t in teams if t]
        out["teams"] = "|".join(sorted(set(teams))) if teams else None
        out["latest_team"] = latest_team or (teams[-1] if teams else None)
        out["position"] = latest_position or out.get("position")

        aliases = {name_key(out.get("player_name"))}
        for col in ("player_name", "first_name", "last_name"):
            if col in g:
                aliases.update(name_key(clean_str(v)) for v in g[col].tolist())
        aliases.discard(None)
        out["aliases"] = "|".join(sorted(aliases))

        source_values = sorted(set("|".join(g["sources"].fillna("").astype(str)).split("|")))
        source_values = [s for s in source_values if s]
        out["sources"] = "|".join(source_values)
        for source in [
            "rosters", "rosters_weekly", "draft_picks",
        ]:
            out[f"has_{source}"] = source in source_values

        out["is_current_local"] = bool(out.get("last_season") and out["last_season"] >= 2025)
        out["search_text"] = " ".join(
            str(v) for v in [
                out.get("player_name"), out.get("aliases"), out.get("position"),
                out.get("latest_team"), out.get("teams"),
            ] if v
        ).lower()
        grouped.append(out)

    result = pd.DataFrame(grouped)
    result = result.sort_values(
        ["is_current_local", "last_season", "player_name"],
        ascending=[False, False, True],
        na_position="last",
    )
    return result


def build_player_seasons(players: pd.DataFrame) -> pd.DataFrame:
    pieces = []

    roster = by_week(read_csv("data/nflverse/rosters_weekly.csv"))
    if not roster.empty:
        r = roster[["player_id", "season", "player_name", "position", "team", "status"]].drop_duplicates(keep="last")
        r["player_key"] = r.apply(lambda row: player_key(row.to_dict()), axis=1)
        r["has_roster"] = True
        pieces.append(r)

    stats = read_csv("data/nflverse/player_stats_seasonal.csv")
    if not stats.empty:
        stat_cols = [
            "player_id", "season", "games", "passing_epa", "rushing_epa", "receiving_epa",
            "passing_yards", "rushing_yards", "receiving_yards",
        ]
        s = stats[[c for c in stat_cols if c in stats.columns]].copy()
        s["player_key"] = s.apply(lambda row: player_key(row.to_dict()), axis=1)
        s["has_player_stats"] = True
        pieces.append(s)

    if not pieces:
        return pd.DataFrame()

    combined = pd.concat(pieces, ignore_index=True, sort=False)
    combined = combined[combined["player_key"].notna() & combined["season"].notna()].copy()
    combined["season"] = combined["season"].astype(int)

    agg = {}
    for col in combined.columns:
        if col in {"player_key", "season"}:
            continue
        if col.startswith("has_"):
            agg[col] = "max"
        else:
            agg[col] = lambda x: next((v for v in reversed(x.tolist()) if not pd.isna(v)), None)

    seasons = combined.groupby(["player_key", "season"], as_index=False).agg(agg)
    keep = players[["player_key", "player_name", "aliases", "first_season", "last_season", "is_current_local"]]
    seasons = seasons.merge(keep, on="player_key", how="left", suffixes=("", "_master"))
    if "player_name_master" in seasons.columns:
        seasons["player_name"] = seasons["player_name"].fillna(seasons["player_name_master"])
        seasons = seasons.drop(columns=["player_name_master"])
    return seasons.sort_values(["player_name", "season"], na_position="last")


def build_availability(seasons: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Availability risk v0: share of 17 games missed, averaged over the last three seasons with stats.

    The local "games" count only covers games with a recorded offensive stat, so this is limited to
    QB, RB, FB, WR and TE. Other positions would look unavailable when they were playing.
    """
    skill = players[players["position"].isin(["QB", "RB", "FB", "WR", "TE"])]
    rows = []
    s = seasons[seasons["player_key"].isin(skill["player_key"])].sort_values(["player_key", "season"])
    for key, group in s.groupby("player_key"):
        played = group.dropna(subset=["games"]).tail(3)
        if played.empty:
            continue
        games = played["games"].clip(lower=0, upper=17)
        avg_games = float(games.mean())
        risk = round((17 - avg_games) / 17 * 100, 1)
        rows.append({
            "player_key": key,
            "availability_risk_v0": risk,
            "availability_score_v0": round(100 - risk, 1),
            "avg_games_last3": round(avg_games, 1),
            "availability_confidence_v0": "high" if len(games) >= 3 else "medium" if len(games) == 2 else "low",
            "latest_availability_season": int(played["season"].iloc[-1]),
        })
    identity = players[["player_key", "player_name", "position", "latest_team", "is_current_local"]]
    out = pd.DataFrame(rows).merge(identity, on="player_key", how="left")
    return out.sort_values(["is_current_local", "availability_risk_v0"], ascending=[False, False])


def build_report(players: pd.DataFrame, seasons: pd.DataFrame, dataset_summary: dict) -> tuple[dict, str]:
    audit = {
        "players_total": int(len(players)),
        "player_seasons_total": int(len(seasons)),
        "current_local_players": int(players["is_current_local"].sum()) if "is_current_local" in players else 0,
        "max_player_season": clean_int(seasons["season"].max()) if not seasons.empty else None,
        "min_player_season": clean_int(seasons["season"].min()) if not seasons.empty else None,
        "datasets": dataset_summary,
        "known_gaps": [
            "The 2026 draft class is only in the 2026 preview files.",
            "The 2025 depth charts use a new format and are in their own file.",
            "2026 rosters, injuries, snap counts and season stats have not been pulled.",
        ],
    }
    lines = [
        "# Data Audit",
        "",
        f"- Players indexed: {audit['players_total']:,}",
        f"- Player seasons indexed: {audit['player_seasons_total']:,}",
        f"- Current/local players, based on max local roster season: {audit['current_local_players']:,}",
        f"- Player-season range: {audit['min_player_season']} - {audit['max_player_season']}",
        "",
        "## Dataset Summary",
    ]
    for name, info in dataset_summary.items():
        lines.append(f"- `{name}`: {info}")
    lines.extend(["", "## Known Gaps"])
    lines.extend(f"- {gap}" for gap in audit["known_gaps"])
    return audit, "\n".join(lines) + "\n"


def main():
    DERIVED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    dataset_summary = {}
    records: list[dict] = []

    roster_cols = [
        "player_id", "player_name", "first_name", "last_name", "position", "team",
        "season", "birth_date", "height", "weight", "college", "espn_id", "pff_id",
        "pfr_id", "headshot_url", "entry_year", "rookie_year",
    ]
    for source, path in [
        ("rosters", "data/nflverse/rosters.csv"),
        ("rosters_weekly", "data/nflverse/rosters_weekly.csv"),
    ]:
        df = by_week(read_csv(path))
        dataset_summary[path] = f"{len(df):,} rows, {len(df.columns):,} cols" if not df.empty else "missing"
        append_records(records, df, source, {c: c for c in roster_cols})

    draft = read_csv("data/nflverse/draft_picks.csv")
    dataset_summary["data/nflverse/draft_picks.csv"] = (
        f"{len(draft):,} rows, {len(draft.columns):,} cols" if not draft.empty else "missing"
    )
    append_records(records, draft, "draft_picks", {
        "gsis_id": "gsis_id", "player_name": "pfr_player_name", "position": "position",
        "draft_team": "team", "draft_year": "season", "pfr_player_id": "pfr_player_id",
        "college": "college",
    })

    ref = read_csv("data/nflverse/players_ref.csv", ["gsis_id", "display_name"]).dropna()
    official_names = {f"gsis:{i}": n for i, n in zip(ref["gsis_id"], ref["display_name"])}
    players = collapse_players(records, official_names)
    seasons = build_player_seasons(players)

    availability = build_availability(seasons, players)

    coverage = players[[
        "player_key", "player_name", "position", "latest_team", "first_season", "last_season",
        "is_current_local", "has_rosters", "has_rosters_weekly", "has_draft_picks",
    ]].copy()

    players.to_csv(DERIVED / "players_master.csv", index=False)
    seasons.to_csv(DERIVED / "player_seasons.csv", index=False)
    coverage.to_csv(DERIVED / "data_coverage.csv", index=False)
    availability.to_csv(DERIVED / "availability_risk_v0.csv", index=False)

    audit, markdown = build_report(players, seasons, dataset_summary)
    (REPORTS / "data_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    (REPORTS / "data_audit.md").write_text(markdown, encoding="utf-8")

    print(f"Wrote {DERIVED / 'players_master.csv'} ({len(players):,} rows)")
    print(f"Wrote {DERIVED / 'player_seasons.csv'} ({len(seasons):,} rows)")
    print(f"Wrote {DERIVED / 'data_coverage.csv'} ({len(coverage):,} rows)")
    print(f"Wrote {DERIVED / 'availability_risk_v0.csv'} ({len(availability):,} rows)")
    print(f"Wrote {REPORTS / 'data_audit.md'}")


if __name__ == "__main__":
    main()
