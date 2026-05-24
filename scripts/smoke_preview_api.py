"""
Smoke-test core player/search behavior for the local API.

Run from the project root:
    python3 scripts/smoke_preview_api.py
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


def main() -> None:
    api.load_data()
    client = TestClient(api.app)

    assert_ok(client, "/health")

    searches = {
        "/players/search?q=tom%20brad&limit=3": "Tom Brady",
        "/players/search?q=cam%20war&limit=3": "Cam Ward",
        "/players/search?q=travis%20hun&limit=3": "Travis Hunter",
        "/players/search?q=aamaris&limit=3": "Aamaris Brown",
        "/players/search?q=fernando%20mendoza&limit=3": "Fernando Mendoza",
    }
    for path, expected_name in searches.items():
        data = assert_ok(client, path)
        names = [p.get("player_name") for p in data.get("players", [])]
        if expected_name not in names:
            raise AssertionError(f"{path} missing {expected_name}; got {names}")

    brady = assert_ok(client, "/player/Tom%20Brady")
    if brady.get("preview_details") is not None:
        raise AssertionError("Tom Brady should not have 2026 preview details")
    brady_career = brady.get("career_stats", {})
    if len(brady_career.get("regular_season", [])) < 20:
        raise AssertionError("Tom Brady should expose full regular-season career rows")
    if brady_career.get("totals", {}).get("postseason", {}).get("games", 0) < 40:
        raise AssertionError("Tom Brady should expose local playoff career rows")

    milton = assert_ok(client, "/player/Milton%20Williams")
    contract = milton.get("current_contract", {})
    if contract.get("team") != "Patriots" or not contract.get("has_2026_contract"):
        raise AssertionError(f"Milton Williams current contract should be Patriots/2026; got {contract}")
    if contract.get("active_year", {}).get("cap_number") != 28.5:
        raise AssertionError(f"Milton Williams 2026 cap should be 28.5M; got {contract.get('active_year')}")

    cam = assert_ok(client, "/player/Cam%20Ward")
    if not cam.get("preview_details", {}).get("is_current_rookie"):
        raise AssertionError("Cam Ward should be flagged as current rookie preview")

    preview = assert_ok(client, "/player/preview%3A2026%3Aaamaris-brown")
    if preview.get("source") != "preview_2026":
        raise AssertionError("Aamaris Brown should resolve as preview_2026")

    prospect = assert_ok(client, "/player/Fernando%20Mendoza")
    if prospect.get("source") != "draft_prospect":
        raise AssertionError("Fernando Mendoza should resolve as draft_prospect")

    draft = assert_ok(client, "/rookies?draft_year=2026&limit=5")
    names = [p.get("player_name") for p in draft.get("players", [])]
    if "Fernando Mendoza" not in names or "Jeremiyah Love" not in names:
        raise AssertionError(f"2026 draft board missing expected prospects; got {names}")

    rookies = assert_ok(client, "/rookies?draft_year=2025&limit=5")
    names = [p.get("player_name") for p in rookies.get("players", [])]
    if "Cam Ward" not in names:
        raise AssertionError(f"2025 rookie view missing Cam Ward; got {names}")

    team_2026 = assert_ok(client, "/team/NE?season=2026")
    if team_2026.get("source") != "players_preview_2026" or team_2026.get("season") != 2026:
        raise AssertionError(f"2026 team page should stay in preview mode; got {team_2026.get('source')} {team_2026.get('season')}")
    team_2024 = assert_ok(client, "/team/NE?season=2024")
    if team_2024.get("season") != 2024:
        raise AssertionError("2024 team page should still expose the 2024 model")

    print("Preview API smoke checks passed.")


if __name__ == "__main__":
    main()
