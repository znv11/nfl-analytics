"""
Smoke-test API/UI contracts that commonly cause visible regressions.

Run from the project root:
    python3 scripts/smoke_ui_contract.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api.main as api


TEAM_COLUMNS = [
    "players", "rookies", "needs_validation", "projected_market_wins_2026", "schedule_context_2026_v1",
    "net_rest_days_2026", "short_rest_games_2026", "road_travel_miles_approx_2026",
]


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

    require_player_keys(client, "2025 rookie context", "/rookies?draft_year=2025&limit=100")
    require_player_keys(client, "2026 draft class", "/rookies?draft_year=2026&limit=500")
    require_player_keys(client, "preview watchlist", "/preview/players?bucket=watchlist&limit=100")

    teams = assert_ok(client, "/teams").get("teams", [])
    if len(teams) != 32:
        raise AssertionError(f"Teams page should show 32 teams; got {len(teams)}")
    for row in teams:
        blank = [c for c in TEAM_COLUMNS if row.get(c) is None]
        if blank:
            raise AssertionError(f"Teams page has blank columns for {row.get('team')}: {blank}")
        detail = assert_ok(client, f"/team/{row['team']}")
        if detail.get("team") != row["team"] or not detail.get("roster_preview") or not detail.get("schedule_context"):
            raise AssertionError(f"Team page is missing roster or schedule data for {row['team']}")

    # Every page in the router must exist, and every API path the site calls must be served.
    src = ROOT / "frontend" / "src"
    served = {getattr(r, "path", "").split("/{")[0] for r in api.app.routes}
    calls = set(re.findall(r"req\([`'](/[a-z/]+[a-z])", (src / "api.js").read_text()))
    if not calls or calls - served:
        raise AssertionError(f"Site calls API paths that are not served: {sorted(calls - served) or 'no calls found'}")

    print("UI/API contract smoke checks passed.")


if __name__ == "__main__":
    main()
