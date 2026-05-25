"""
Audit player identity collision and canonical click-through behavior.

Outputs:
- data/reports/player_identity_collision_audit.md
- data/reports/player_identity_collision_audit.csv

The goal is to catch cases where UI clicks or fuzzy lookup can send a user to
the wrong player. Stable player_key routes should always beat name matching.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
REPORTS = ROOT / "data" / "reports"
sys.path.insert(0, str(ROOT))

from api.main import app, load_data, normalize_person_name


CHECKS = [
    ("Jacoby Jones", "Jacoby Jones"),
    ("Jack Stonehouse", "Jack Stonehouse"),
    ("Tom Brady", "Tom Brady"),
    ("Devin Hester", "Devin Hester"),
    ("Josh Cribbs", "Joshua Cribbs"),
    ("Cam Ward", "Cam Ward"),
    ("Fernando Mendoza", "Fernando Mendoza"),
    ("Rueben Bain Jr.", "Rueben Bain"),
    ("Aiden Hubbard", "Aiden Hubbard"),
    ("Jerand Bradley", "Jerand Bradley"),
    ("Sean Brown", "Sean Brown"),
    ("Brock Rechsteiner", "Brock Rechsteiner"),
]


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False)


def slug(value) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    return text or "unknown"


def collision_report(players: pd.DataFrame) -> pd.DataFrame:
    if players.empty:
        return pd.DataFrame()
    df = players.copy()
    df["name_norm"] = df["player_name"].map(normalize_person_name)
    grouped = (
        df.groupby("name_norm", dropna=False)
        .agg(
            player_count=("player_key", "nunique"),
            player_keys=("player_key", lambda s: " | ".join(sorted(set(map(str, s)))[:12])),
            names=("player_name", lambda s: " | ".join(sorted(set(map(str, s)))[:12])),
            positions=("position", lambda s: " | ".join(sorted(set(str(v) for v in s.dropna()))[:12])),
            first_season=("first_season", "min"),
            last_season=("last_season", "max"),
        )
        .reset_index()
    )
    grouped = grouped[(grouped["name_norm"] != "") & (grouped["player_count"] > 1)]
    return grouped.sort_values(["player_count", "last_season", "name_norm"], ascending=[False, False, True])


def route_checks(players: pd.DataFrame) -> list[dict]:
    load_data()
    client = TestClient(app)
    rows = []

    for query, expected_name in CHECKS:
        response = client.get(f"/player/{query}")
        data = response.json() if response.status_code == 200 else {}
        rows.append({
            "query": query,
            "route": f"/player/{query}",
            "status_code": response.status_code,
            "expected_contains": expected_name,
            "actual_player_name": data.get("player_name"),
            "actual_player_key": data.get("player_key"),
            "pass": response.status_code == 200 and expected_name.lower() in str(data.get("player_name", "")).lower(),
        })

    if not players.empty:
        for _, player in players[players["player_name"].fillna("").isin(["Jacoby Jones", "Jack Stonehouse"])].iterrows():
            key = str(player.get("player_key"))
            response = client.get(f"/player/{key}")
            data = response.json() if response.status_code == 200 else {}
            expected = str(player.get("player_name"))
            rows.append({
                "query": key,
                "route": f"/player/{key}",
                "status_code": response.status_code,
                "expected_contains": expected,
                "actual_player_name": data.get("player_name"),
                "actual_player_key": data.get("player_key"),
                "pass": response.status_code == 200 and data.get("player_key") == key,
            })
            canonical = client.get(f"/players/{key}")
            canonical_data = canonical.json() if canonical.status_code == 200 else {}
            rows.append({
                "query": key,
                "route": f"/players/{key}",
                "status_code": canonical.status_code,
                "expected_contains": expected,
                "actual_player_name": canonical_data.get("player_name"),
                "actual_player_key": canonical_data.get("player_key"),
                "pass": canonical.status_code == 200 and canonical_data.get("player_key") == key,
            })

    for key, expected in [
        ("preview:2026:aiden-hubbard", "Aiden Hubbard"),
        ("preview:2026:jerand-bradley", "Jerand Bradley"),
        ("draft:2026:fernando-mendoza", "Fernando Mendoza"),
    ]:
        response = client.get(f"/players/{key}")
        data = response.json() if response.status_code == 200 else {}
        rows.append({
            "query": key,
            "route": f"/players/{key}",
            "status_code": response.status_code,
            "expected_contains": expected,
            "actual_player_name": data.get("player_name"),
            "actual_player_key": data.get("player_key"),
            "pass": response.status_code == 200 and data.get("player_key") == key,
        })

    return rows


def write_report(collisions: pd.DataFrame, checks: list[dict]) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    collisions.to_csv(REPORTS / "player_identity_collision_audit.csv", index=False)

    failed = [row for row in checks if not row["pass"]]
    lines = [
        "# Player Identity Collision Audit",
        "",
        "Stable player-key routes must win over name and fuzzy matching.",
        "",
        "## Summary",
        "",
        f"- normalized duplicate-name groups: {len(collisions)}",
        f"- route checks: {len(checks)}",
        f"- failed route checks: {len(failed)}",
        "",
        "## Route Checks",
        "",
        "| Query | Expected | Actual | Player Key | Pass |",
        "|---|---:|---:|---|---:|",
    ]
    for row in checks:
        lines.append(
            f"| `{row['query']}` | {row['expected_contains']} | {row.get('actual_player_name') or '-'} | "
            f"`{row.get('actual_player_key') or '-'}` | {row['pass']} |"
        )

    lines.extend(["", "## Highest-Risk Duplicate Names", ""])
    if collisions.empty:
        lines.append("No duplicate normalized names found in `players_master.csv`.")
    else:
        lines.append("| Name | Count | Positions | Seasons | Keys |")
        lines.append("|---|---:|---|---|---|")
        for _, row in collisions.head(40).iterrows():
            lines.append(
                f"| {row['name_norm']} | {int(row['player_count'])} | {row['positions']} | "
                f"{row['first_season']}-{row['last_season']} | `{row['player_keys']}` |"
            )

    (REPORTS / "player_identity_collision_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    players = read_csv(DERIVED / "players_master.csv")
    collisions = collision_report(players)
    checks = route_checks(players)
    write_report(collisions, checks)
    failures = [row for row in checks if not row["pass"]]
    print(f"identity audit complete: collisions={len(collisions)} route_checks={len(checks)} failures={len(failures)}")
    if failures:
        for row in failures:
            print(f"FAIL {row['query']}: got {row.get('actual_player_name')} / {row.get('actual_player_key')}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
