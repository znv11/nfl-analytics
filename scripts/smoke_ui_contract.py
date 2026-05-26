"""
Smoke-test API/UI contracts that commonly cause visible regressions.

Run from the project root:
    python3 scripts/smoke_ui_contract.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api.main as api


def assert_ok(client: TestClient, path: str) -> dict:
    res = client.get(path)
    if res.status_code != 200:
        raise AssertionError(f"{path} returned {res.status_code}: {res.text[:300]}")
    return res.json()


def require_player_keys(client: TestClient, label: str, path: str) -> None:
    data = assert_ok(client, path)
    rows = data.get("players", [])
    missing = [r.get("player_name") for r in rows if not r.get("player_key")]
    if missing:
        raise AssertionError(f"{label} has rows without stable player_key: {missing[:10]}")


def main() -> None:
    api.load_data()
    client = TestClient(api.app)

    require_player_keys(client, "internal rankings", "/internal-rankings?limit=100")
    require_player_keys(client, "contract value rankings", "/rankings?limit=100")
    require_player_keys(client, "2025 rookie context", "/rookies?draft_year=2025&limit=100")
    require_player_keys(client, "2026 draft class", "/rookies?draft_year=2026&limit=100")
    require_player_keys(client, "preview watchlist", "/preview/players?bucket=watchlist&limit=100")

    team_2026 = assert_ok(client, "/team/NE?season=2026")
    team_2024 = assert_ok(client, "/team/NE?season=2024")
    if team_2026.get("season") != 2026 or team_2024.get("season") != 2024:
        raise AssertionError("Team detail endpoints must preserve explicit season context")

    teams_2026 = assert_ok(client, "/teams?season=2026")
    teams_2024 = assert_ok(client, "/teams?season=2024")
    if len(teams_2026.get("teams", [])) != 32 or len(teams_2024.get("teams", [])) != 32:
        raise AssertionError("League overview should expose 32 teams for both 2026 preview and 2024 model views")

    team_badge = (ROOT / "frontend" / "src" / "components" / "TeamBadge.jsx").read_text()
    rankings_page = (ROOT / "frontend" / "src" / "pages" / "Rankings.jsx").read_text()
    if "?season=${season}" not in team_badge:
        raise AssertionError("TeamBadge must preserve season in its navigation target")
    if "mode === 'surplus' ? 2024 : 2026" not in rankings_page:
        raise AssertionError("Rankings team badges must keep Contract Value in 2024 and Internal Grade in 2026 context")

    print("UI/API contract smoke checks passed.")


if __name__ == "__main__":
    main()
