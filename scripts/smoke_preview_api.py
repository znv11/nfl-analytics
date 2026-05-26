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
        "/players/search?q=sean%20brown&limit=3": "Sean Brown",
    }
    for path, expected_name in searches.items():
        data = assert_ok(client, path)
        names = [p.get("player_name") for p in data.get("players", [])]
        if expected_name not in names:
            raise AssertionError(f"{path} missing {expected_name}; got {names}")

    sean_search = assert_ok(client, "/players/search?q=sean%20brown&limit=3")
    first = sean_search.get("players", [{}])[0]
    if first.get("player_name") != "Sean Brown" or first.get("result_type") != "preview_player":
        raise AssertionError(f"Exact preview search should rank Sean Brown first; got {first}")

    courtney_search = assert_ok(client, "/players/search?q=courtney%20jackson&limit=3")
    courtney_first = courtney_search.get("players", [{}])[0]
    if (
        courtney_first.get("player_name") != "Courtney Jackson"
        or courtney_first.get("team") != "TEN"
        or courtney_first.get("team_conflict_2026")
    ):
        raise AssertionError(f"Courtney Jackson should resolve to the TEN override with no team conflict; got {courtney_first}")

    bru_search = assert_ok(client, "/players/search?q=bru%20mccoy&limit=3")
    bru_first = bru_search.get("players", [{}])[0]
    if (
        bru_first.get("player_name") != "Bru McCoy"
        or bru_first.get("preview_roster_status") != "retired_before_nfl_roster"
    ):
        raise AssertionError(f"Bru McCoy search should expose retired-before-roster context; got {bru_first}")

    brady = assert_ok(client, "/player/Tom%20Brady")
    if brady.get("preview_details") is not None:
        raise AssertionError("Tom Brady should not have 2026 preview details")
    brady_career = brady.get("career_stats", {})
    if len(brady_career.get("regular_season", [])) < 20:
        raise AssertionError("Tom Brady should expose full regular-season career rows")
    if brady_career.get("totals", {}).get("postseason", {}).get("games", 0) < 40:
        raise AssertionError("Tom Brady should expose local playoff career rows")
    if brady_career.get("totals", {}).get("regular_season", {}).get("completion_pct") is None:
        raise AssertionError("Tom Brady career totals should include completion percentage")

    hester = assert_ok(client, "/player/Devin%20Hester")
    hester_returns = hester.get("return_stats", {})
    if hester_returns.get("punt_return_tds") != 14 or hester_returns.get("kick_return_tds") != 5:
        raise AssertionError(f"Devin Hester return summary missing kick/punt return TDs; got {hester_returns}")

    cribbs = assert_ok(client, "/player/Josh%20Cribbs")
    if cribbs.get("player_name") != "Joshua Cribbs" or cribbs.get("return_stats", {}).get("total_return_yards") != 13488:
        raise AssertionError("Josh Cribbs alias/search should resolve to Joshua Cribbs with return stats")

    jacoby_old = assert_ok(client, "/player/gsis%3A00-0025460")
    jacoby_current = assert_ok(client, "/player/gsis%3A00-0040317")
    if jacoby_old.get("player_name") != "Jacoby Jones" or jacoby_old.get("team") != "PIT":
        raise AssertionError(f"Stable key for veteran Jacoby Jones should not fuzzy-route elsewhere; got {jacoby_old}")
    if jacoby_current.get("player_name") != "Jacoby Jones" or jacoby_current.get("team") != "WAS":
        raise AssertionError(f"Stable key for current Jacoby Jones should not fuzzy-route elsewhere; got {jacoby_current}")

    milton = assert_ok(client, "/player/Milton%20Williams")
    contract = milton.get("current_contract", {})
    if contract.get("team") != "Patriots" or not contract.get("has_2026_contract"):
        raise AssertionError(f"Milton Williams current contract should be Patriots/2026; got {contract}")
    if contract.get("active_year", {}).get("cap_number") != 28.5:
        raise AssertionError(f"Milton Williams 2026 cap should be 28.5M; got {contract.get('active_year')}")

    cam = assert_ok(client, "/player/Cam%20Ward")
    if not cam.get("preview_details", {}).get("is_current_rookie"):
        raise AssertionError("Cam Ward should be flagged as current rookie preview")
    cam_passing = cam.get("college_stats", {}).get("pff", {}).get("passing", [])
    if len(cam_passing) < 5 or cam_passing[-1].get("yards") != 4313:
        raise AssertionError("Cam Ward should expose local PFF NCAA passing rows through 2024")

    cam_miller = assert_ok(client, "/player/Cam%20Miller")
    cam_miller_preview = cam_miller.get("preview_details", {})
    if cam_miller_preview.get("preview_team") != "CAR" or not cam_miller_preview.get("team_override_applied_2026"):
        raise AssertionError(f"Cam Miller should expose the source-labeled 2026 CAR override; got {cam_miller_preview}")

    stamps = assert_ok(client, "/player/A.J.%20Stamps")
    stamps_preview = stamps.get("preview_details", {})
    if stamps.get("position") != "FS" or not stamps_preview.get("identity_override_applied_2026"):
        raise AssertionError(f"A.J. Stamps should expose the source-labeled FS identity override; got {stamps}")

    preview = assert_ok(client, "/player/preview%3A2026%3Aaamaris-brown")
    if preview.get("source") != "preview_2026":
        raise AssertionError("Aamaris Brown should resolve as preview_2026")

    prospect = assert_ok(client, "/player/Fernando%20Mendoza")
    if prospect.get("source") != "draft_prospect":
        raise AssertionError("Fernando Mendoza should resolve as draft_prospect")
    if len(prospect.get("college_stats", {}).get("cfbd_seasons", [])) < 2:
        raise AssertionError("Fernando Mendoza should expose CFBD college production rows")

    bain = assert_ok(client, "/player/Rueben%20Bain%20Jr.")
    if not bain.get("college_stats", {}).get("pff", {}).get("defense"):
        raise AssertionError("Rueben Bain Jr. should expose PFF NCAA defensive rows")

    draft = assert_ok(client, "/rookies?draft_year=2026&limit=5")
    names = [p.get("player_name") for p in draft.get("players", [])]
    if "Fernando Mendoza" not in names or "Jeremiyah Love" not in names:
        raise AssertionError(f"2026 draft board missing expected prospects; got {names}")

    rookies = assert_ok(client, "/rookies?draft_year=2025&limit=5")
    names = [p.get("player_name") for p in rookies.get("players", [])]
    if "Cam Ward" not in names:
        raise AssertionError(f"2025 rookie view missing Cam Ward; got {names}")

    historical_all = assert_ok(client, "/rookies?mode=historical&limit=20")
    if historical_all.get("source") != "model4_rookie_projections":
        raise AssertionError("Historical draft view should use model4 rookie projections")
    years = historical_all.get("available_draft_years", [])
    if 2024 not in years or 2000 not in years:
        raise AssertionError(f"Historical draft view should expose all modeled years; got {years[:5]} ... {years[-5:]}")

    historical_2024 = assert_ok(client, "/rookies?draft_year=2024&limit=5")
    if {p.get("draft_year") for p in historical_2024.get("players", [])} != {2024}:
        raise AssertionError("2024 draft model view should return only 2024 rows")

    team_2026 = assert_ok(client, "/team/NE?season=2026")
    if team_2026.get("source") not in {"players_preview_2026", "team_strength_2026_v1"} or team_2026.get("season") != 2026:
        raise AssertionError(f"2026 team page should stay in preview mode; got {team_2026.get('source')} {team_2026.get('season')}")
    if team_2026.get("source") == "team_strength_2026_v1" and team_2026.get("team_strength_2026_v1") is None:
        raise AssertionError("2026 team strength source should include team_strength_2026_v1")
    preview_rows = team_2026.get("roster_preview", [])
    if preview_rows and "preview_roster_status" not in preview_rows[0]:
        raise AssertionError("2026 team preview rows should expose preview_roster_status")
    teams_2026 = assert_ok(client, "/teams?season=2026")
    if teams_2026.get("source") == "team_strength_2026_v1" and len(teams_2026.get("teams", [])) != 32:
        raise AssertionError("2026 team strength list should include exactly 32 teams")
    preview_watchlist = assert_ok(client, "/preview/players?bucket=unassigned&limit=25")
    if preview_watchlist.get("summary", {}).get("unassigned", 0) < 13 or preview_watchlist.get("summary", {}).get("retired", 0) < 1:
        raise AssertionError(f"Preview watchlist should expose unassigned/retired no-team rows; got {preview_watchlist.get('summary')}")
    if not all(p.get("preview_roster_status") == "unassigned_rookie_preview" for p in preview_watchlist.get("players", [])):
        raise AssertionError("Unassigned preview bucket should only return unassigned rookie preview rows")
    team_2024 = assert_ok(client, "/team/NE?season=2024")
    if team_2024.get("season") != 2024:
        raise AssertionError("2024 team page should still expose the 2024 model")

    print("Preview API smoke checks passed.")


if __name__ == "__main__":
    main()
