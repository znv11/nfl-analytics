"""
NFL Player Intelligence API
Run: uvicorn api.main:app --reload  (from project root)

Endpoints:
  GET /health                         health check + data status
  GET /players/search                 player and prospect autocomplete
  GET /players/{player_key}           canonical profile by stable key
  GET /players/{player_key}/seasons   season history
  GET /player/{name}                  full player report (exact match first, then fuzzy)
  GET /preview/players                2026 preview watchlist
  GET /team/{abbr}                    2026 roster preview + schedule context
  GET /teams                          all 32 teams
  GET /rookies                        2026 draft class or 2025 rookies
"""

import glob
import os
import ast
import re
import warnings
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from rapidfuzz import fuzz, process

warnings.filterwarnings("ignore")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def p(path):
    return os.path.join(ROOT, path)


NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def normalize_person_name(value) -> str:
    text = "" if value is None else str(value).lower()
    text = re.sub(r"[^a-z0-9\\s]", " ", text)
    parts = [part for part in text.split() if part and part not in NAME_SUFFIXES]
    return " ".join(parts)


# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(
    title="NFL Player Intelligence API",
    description="Player reports, 2026 draft class and roster previews from open data",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Data loading ──────────────────────────────────────────────────────────────
_DATA: dict = {}
_LOAD_ERRORS: list = []
COLLEGE_NAME_COLUMNS = {
    "college_player_stats": "player",
    "college_ppa_season": "name",
}


def _latest_preview(filename: str) -> str:
    """Path of a file in the newest 2026 preview folder. Folder names start with the date."""
    folder = "data/derived/2026_preview"
    found = sorted(glob.glob(os.path.join(ROOT, folder, "*", filename)))
    return os.path.relpath(found[-1], ROOT) if found else f"{folder}/{filename}"


@app.on_event("startup")
def load_data():
    """Load local CSVs into memory at startup. Non-fatal if files are missing."""
    _LOAD_ERRORS.clear()
    _DATA.clear()
    files = {
        "players": "data/derived/players_master.csv",
        "seasons": "data/derived/player_seasons.csv",
        "availability_risk": "data/derived/availability_risk_v0.csv",
        "players_preview_2026": "data/derived/players_preview_2026.csv",
        "draft_class_2026": _latest_preview("rookies_candidate_2026_draft_preview.csv"),
        "team_schedule_context_2026": "data/derived/team_schedule_context_2026_v1.csv",
        "stats_weekly": "data/nflverse/player_stats_weekly.csv",
        "contracts_current": "data/nflverse/contracts.csv",
        "college_player_stats": "data/external/college/player_season_stats.csv",
        "college_ppa_season": "data/external/college/player_ppa_season.csv",
        "rec": "models/recruiting_features.csv",
        "college": "models/college_ppa_features.csv",
        "ngs": "data/nflverse/ngs_integrated.csv",
        "return_summary": "api/seeds/return_stats_public_seed.csv",
    }
    required = {"players", "players_preview_2026"}

    for key, rel_path in files.items():
        full = p(rel_path)
        try:
            _DATA[key] = pd.read_csv(full)
            name_col = COLLEGE_NAME_COLUMNS.get(key)
            if name_col and name_col in _DATA[key].columns:
                _DATA[key]["_name_norm"] = _DATA[key][name_col].map(normalize_person_name)
        except FileNotFoundError:
            msg = f"Missing data file: {rel_path}"
            _LOAD_ERRORS.append(msg)
            if key in required:
                print(f"ERROR: {msg}")
            else:
                print(f"WARNING: {msg} (optional, skipping)")

    print(f"Data loaded: {len(_DATA)} files. Errors: {len(_LOAD_ERRORS)}")


# ── Constants ─────────────────────────────────────────────────────────────────
TEAM_ALIASES = {
    "chiefs": "KC", "eagles": "PHI", "patriots": "NE",
    "cowboys": "DAL", "packers": "GB", "49ers": "SF",
    "ravens": "BAL", "bills": "BUF", "bengals": "CIN",
    "browns": "CLE", "steelers": "PIT", "texans": "HOU",
    "colts": "IND", "jaguars": "JAX", "titans": "TEN",
    "broncos": "DEN", "raiders": "LV", "chargers": "LAC",
    "bears": "CHI", "lions": "DET", "vikings": "MIN",
    "buccaneers": "TB", "falcons": "ATL", "panthers": "CAR",
    "saints": "NO", "cardinals": "ARI", "rams": "LA",
    "seahawks": "SEA", "giants": "NYG", "jets": "NYJ",
    "commanders": "WAS", "dolphins": "MIA",
    "kansas city": "KC", "philadelphia": "PHI",
    "new england": "NE", "dallas": "DAL", "green bay": "GB",
    "san francisco": "SF", "baltimore": "BAL", "buffalo": "BUF",
    "cincinnati": "CIN", "cleveland": "CLE", "pittsburgh": "PIT",
    "houston": "HOU", "indianapolis": "IND", "jacksonville": "JAX",
    "tennessee": "TEN", "denver": "DEN", "las vegas": "LV",
    "chicago": "CHI", "detroit": "DET", "minnesota": "MIN",
    "tampa bay": "TB", "atlanta": "ATL", "carolina": "CAR",
    "new orleans": "NO", "arizona": "ARI", "seattle": "SEA",
    "washington": "WAS", "miami": "MIA",
}

TEAM_CODE_ALIASES = {
    "ARZ": "ARI",
    "BLT": "BAL",
    "CLV": "CLE",
    "GNB": "GB",
    "HST": "HOU",
    "KAN": "KC",
    "LVR": "LV",
    "OAK": "LV",
    "NWE": "NE",
    "NOR": "NO",
    "SD": "LAC",
    "SDG": "LAC",
    "SL": "LA",
    "STL": "LA",
    "SFO": "SF",
    "LAR": "LA",
    "TAM": "TB",
}
FIRST_NAME_ALIASES = {
    "josh": "joshua",
    "mike": "michael",
    "matt": "matthew",
    "chris": "christopher",
    "joe": "joseph",
    "jim": "james",
    "jimmy": "james",
    "bob": "robert",
    "rob": "robert",
    "pat": "patrick",
    "tony": "anthony",
}


# ── Helper utilities ──────────────────────────────────────────────────────────
def nan_to_none(val):
    """Convert NaN/numpy types to JSON-safe Python types."""
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    import numpy as np
    if isinstance(val, np.integer):
        return int(val)
    if isinstance(val, np.floating):
        return float(val)
    if isinstance(val, np.bool_):
        return bool(val)
    return val


def truthy(val) -> bool:
    if val is None:
        return False
    try:
        if pd.isna(val):
            return False
    except (TypeError, ValueError):
        pass
    if isinstance(val, str):
        return val.strip().lower() in {"true", "1", "yes", "y"}
    return bool(val)


def slugify(value) -> str:
    text = "" if value is None else str(value).lower()
    text = "".join(ch if ch.isalnum() else "-" for ch in text)
    return "-".join(part for part in text.split("-") if part) or "unknown"


def safe_get(row, key, default=None):
    """Get a value from a Series/dict, returning None if missing or NaN."""
    try:
        val = row.get(key, default)
        if val is None:
            return default
        if pd.isna(val):
            return default
        return val
    except (TypeError, ValueError, AttributeError):
        return default


def _query_variants(query: str) -> list[str]:
    q = (query or "").strip().lower()
    if not q:
        return []
    variants = [q]
    parts = q.split()
    if len(parts) >= 2 and parts[0] in FIRST_NAME_ALIASES:
        variants.append(" ".join([FIRST_NAME_ALIASES[parts[0]], *parts[1:]]))
    return list(dict.fromkeys(variants))


def canonical_team_code(team) -> str | None:
    if team is None:
        return None
    try:
        if pd.isna(team):
            return None
    except (TypeError, ValueError):
        pass
    code = str(team).upper().strip()
    return TEAM_CODE_ALIASES.get(code, code)


def row_to_dict(row, cols):
    """Convert selected columns of a Series to a clean JSON-safe dict."""
    return {c: nan_to_none(row.get(c)) for c in cols if c in row.index}


def _player_identity(row) -> dict:
    """Return the stable public identity fields for a row from players_master."""
    return {
        "player_key":   nan_to_none(row.get("player_key")),
        "player_name":  nan_to_none(row.get("player_name")),
        "position":     nan_to_none(row.get("position")),
        "team":         nan_to_none(row.get("latest_team")),
        "first_season": nan_to_none(row.get("first_season")),
        "last_season":  nan_to_none(row.get("last_season")),
        "is_current":   nan_to_none(row.get("is_current_local")),
        "sources":      nan_to_none(row.get("sources")),
    }


def _preview_identity(row) -> dict:
    """Return public identity fields for the 2026 preview search layer."""
    return {
        "player_key": nan_to_none(row.get("player_key")),
        "player_name": nan_to_none(row.get("player_name")),
        "position": nan_to_none(row.get("position")),
        "team": nan_to_none(row.get("preview_team") or row.get("team")),
        "first_season": nan_to_none(row.get("first_season")),
        "last_season": nan_to_none(row.get("last_season")),
        "is_current": truthy(row.get("is_current_local")) or truthy(row.get("has_depth_chart_2026")),
        "sources": nan_to_none(row.get("preview_sources")),
        "preview_status": nan_to_none(row.get("preview_status")),
        "preview_confidence": nan_to_none(row.get("preview_confidence")),
        "preview_roster_status": nan_to_none(row.get("preview_roster_status")),
        "needs_validation": truthy(row.get("needs_validation")),
        "team_conflict_2026": truthy(row.get("team_conflict_2026")),
        "result_type": "preview_player" if not truthy(row.get("is_in_players_master")) else "nfl_player",
    }


def _prospect_key(row) -> str:
    season = int(row.get("season") or 2026)
    return f"draft:{season}:{slugify(row.get('player_name'))}"


def _prospect_identity(row) -> dict:
    return {
        "player_key": _prospect_key(row),
        "player_name": nan_to_none(row.get("player_name")),
        "position": nan_to_none(row.get("position")),
        "team": canonical_team_code(row.get("team")),
        "first_season": None,
        "last_season": None,
        "is_current": False,
        "sources": "draft_class_2026",
        "preview_status": "draft_class_2026",
        "preview_confidence": "high" if pd.notna(row.get("pick")) else "medium",
        "needs_validation": bool(pd.isna(row.get("pick"))),
        "result_type": "draft_prospect",
        "college": nan_to_none(row.get("college")),
        "draft_year": nan_to_none(row.get("season") or 2026),
        "draft_round": nan_to_none(row.get("round")),
        "draft_pick": nan_to_none(row.get("pick")),
    }


def find_player_index(query: str):
    """Fuzzy search the all-local player index."""
    players = _DATA.get("players")
    if players is None or players.empty or not query or not query.strip():
        return None

    q = query.strip()
    direct = players[players["player_key"].astype(str) == q]
    if not direct.empty:
        return direct.iloc[0]

    variants = _query_variants(q)
    q_lower = variants[0]
    exact_name = players[players["player_name"].fillna("").astype(str).str.lower().isin(variants)]
    if not exact_name.empty:
        return exact_name.sort_values(
            ["is_current_local", "last_season"],
            ascending=[False, False],
            na_position="last",
        ).iloc[0]

    search = players["search_text"].fillna("").astype(str)
    contains_mask = pd.Series(False, index=players.index)
    for variant in variants:
        contains_mask = contains_mask | search.str.contains(variant, case=False, regex=False)
    contains = players[contains_mask]
    if not contains.empty:
        return contains.sort_values(
            ["is_current_local", "last_season", "player_name"],
            ascending=[False, False, True],
            na_position="last",
        ).iloc[0]

    names = players["player_name"].fillna("").astype(str).str.lower().tolist()
    aliases = players["aliases"].fillna("").astype(str).str.lower().tolist()
    search_space = [f"{n} {a}".strip() for n, a in zip(names, aliases)]
    match = process.extractOne(
        variants[-1],
        search_space,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=55,
    )
    if not match:
        return None
    _, _, idx = match
    return players.iloc[idx]


def find_player_index_exact(query: str):
    """Exact player-key/name search of the local player index. No contains/fuzzy fallback."""
    players = _DATA.get("players")
    if players is None or players.empty or not query or not query.strip():
        return None

    q = query.strip()
    direct = players[players["player_key"].astype(str) == q]
    if not direct.empty:
        return direct.iloc[0]

    variants = _query_variants(q)
    exact_name = players[players["player_name"].fillna("").astype(str).str.lower().isin(variants)]
    if exact_name.empty:
        return None
    return exact_name.sort_values(
        ["is_current_local", "last_season"],
        ascending=[False, False],
        na_position="last",
    ).iloc[0]


def find_preview_player(query: str):
    """Fuzzy search the additive 2026 preview player index."""
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty or not query or not query.strip():
        return None

    q = query.strip()
    direct = preview[preview["player_key"].astype(str) == q]
    if not direct.empty:
        return direct.iloc[0]

    q_lower = q.lower()
    exact = preview[preview["player_name"].fillna("").astype(str).str.lower() == q_lower]
    if not exact.empty:
        return exact.sort_values(
            ["has_depth_chart_2026", "is_current_rookie", "is_current_local", "last_season"],
            ascending=[False, False, False, False],
            na_position="last",
        ).iloc[0]

    search = preview["search_text"].fillna("").astype(str)
    contains = preview[search.str.contains(q_lower, case=False, regex=False)]
    if not contains.empty:
        return contains.sort_values(
            ["has_depth_chart_2026", "is_current_rookie", "is_current_local", "last_season", "player_name"],
            ascending=[False, False, False, False, True],
            na_position="last",
        ).iloc[0]

    matches = process.extract(q_lower, search.tolist(), scorer=fuzz.token_sort_ratio, limit=1, score_cutoff=55)
    if not matches:
        return None
    _, _, idx = matches[0]
    return preview.iloc[idx]


def find_preview_player_exact(query: str):
    """Exact preview player lookup by key or normalized name. No contains/fuzzy fallback."""
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty or not query or not query.strip():
        return None

    q = query.strip()
    direct = preview[preview["player_key"].astype(str) == q]
    if not direct.empty:
        return direct.iloc[0]

    q_norm = normalize_person_name(q)
    if not q_norm:
        return None
    if "player_name_norm" in preview.columns:
        exact = preview[preview["player_name_norm"].fillna("").astype(str) == q_norm]
    else:
        exact = preview[preview["player_name"].map(normalize_person_name) == q_norm]
    if exact.empty:
        return None
    return exact.sort_values(
        ["has_depth_chart_2026", "is_current_rookie", "is_current_local", "last_season"],
        ascending=[False, False, False, False],
        na_position="last",
    ).iloc[0]


def find_draft_prospect(query: str):
    prospects = _DATA.get("draft_class_2026")
    if prospects is None or prospects.empty or not query or not query.strip():
        return None

    q = query.strip()
    direct = prospects[prospects.apply(lambda row: _prospect_key(row) == q, axis=1)]
    if not direct.empty:
        return direct.iloc[0]

    q_lower = q.lower()
    exact = prospects[prospects["player_name"].fillna("").astype(str).str.lower() == q_lower]
    if not exact.empty:
        return exact.sort_values(["round", "pick"], na_position="last").iloc[0]

    search = (
        prospects["player_name"].fillna("").astype(str) + " "
        + prospects["position"].fillna("").astype(str) + " "
        + prospects["category"].fillna("").astype(str) + " "
        + prospects["college"].fillna("").astype(str)
    ).str.lower()
    contains = prospects[search.str.contains(q_lower, case=False, regex=False)]
    if not contains.empty:
        return contains.sort_values(["round", "pick", "player_name"], na_position="last").iloc[0]

    matches = process.extract(q_lower, search.tolist(), scorer=fuzz.token_sort_ratio, limit=1, score_cutoff=55)
    if not matches:
        return None
    _, _, idx = matches[0]
    return prospects.iloc[idx]


def find_draft_prospect_exact(query: str):
    """Exact draft-prospect lookup by key or normalized name. No contains/fuzzy fallback."""
    prospects = _DATA.get("draft_class_2026")
    if prospects is None or prospects.empty or not query or not query.strip():
        return None

    q = query.strip()
    direct = prospects[prospects.apply(lambda row: _prospect_key(row) == q, axis=1)]
    if not direct.empty:
        return direct.iloc[0]

    q_norm = normalize_person_name(q)
    exact = prospects[prospects["player_name"].map(normalize_person_name) == q_norm]
    if exact.empty:
        return None
    return exact.sort_values(["round", "pick"], na_position="last").iloc[0]


def _prospect_details(row) -> dict:
    return {
        "version": "2026-draft-class",
        "draft_year": nan_to_none(row.get("season") or 2026),
        "draft_team": canonical_team_code(row.get("team")),
        "draft_round": nan_to_none(row.get("round")),
        "draft_pick": nan_to_none(row.get("pick")),
        "position": nan_to_none(row.get("position")),
        "position_group": nan_to_none(row.get("category")),
        "college": nan_to_none(row.get("college")),
        "height": nan_to_none(row.get("ht")),
        "weight": nan_to_none(row.get("wt")),
        "forty": nan_to_none(row.get("forty")),
        "bench": nan_to_none(row.get("bench")),
        "vertical": nan_to_none(row.get("vertical")),
        "broad_jump": nan_to_none(row.get("broad_jump")),
        "cone": nan_to_none(row.get("cone")),
        "shuttle": nan_to_none(row.get("shuttle")),
        "source": "rookies_candidate_2026_draft_preview.csv",
        "warning": "From nflverse. NFL stats for this class are not loaded.",
    }


def _preview_details(row) -> dict:
    return {
        "version": "2026-preview",
        "preview_status": nan_to_none(row.get("preview_status")),
        "preview_confidence": nan_to_none(row.get("preview_confidence")),
        "position": nan_to_none(row.get("position")),
        "preview_team": nan_to_none(row.get("preview_team") or row.get("team")),
        "latest_local_team": nan_to_none(row.get("latest_local_team")),
        "is_in_players_master": truthy(row.get("is_in_players_master")),
        "is_current_rookie": truthy(row.get("is_current_rookie")),
        "has_depth_chart_2026": truthy(row.get("has_depth_chart_2026")),
        "has_roster_movement_2026": truthy(row.get("has_roster_movement_2026")),
        "team_conflict_2026": truthy(row.get("team_conflict_2026")),
        "needs_validation": truthy(row.get("needs_validation")),
        "team_override_applied_2026": truthy(row.get("team_override_applied_2026")),
        "team_override_reason_2026": nan_to_none(row.get("team_override_reason_2026")),
        "team_override_sources_2026": nan_to_none(row.get("team_override_sources_2026")),
        "identity_override_applied_2026": truthy(row.get("identity_override_applied_2026")),
        "identity_override_reason_2026": nan_to_none(row.get("identity_override_reason_2026")),
        "identity_override_sources_2026": nan_to_none(row.get("identity_override_sources_2026")),
        "preview_roster_status": nan_to_none(row.get("preview_roster_status")),
        "preview_sources": nan_to_none(row.get("preview_sources")),
        "draft_year": nan_to_none(row.get("draft_year")),
        "draft_round": nan_to_none(row.get("draft_round")),
        "draft_pick": nan_to_none(row.get("draft_pick")),
        "college": nan_to_none(row.get("college")),
        "warning": "Preview/current-context row. Not merged into trusted player index.",
    }


def _preview_details_for_player(player_key: str | None = None, player_name: str | None = None) -> dict | None:
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty:
        return None
    rows = pd.DataFrame()
    if player_key and "player_key" in preview.columns:
        rows = preview[preview["player_key"].astype(str) == str(player_key)]
    if rows.empty and player_key and "matched_player_key" in preview.columns:
        rows = preview[preview["matched_player_key"].astype(str) == str(player_key)]
    if rows.empty and player_name:
        rows = preview[preview["player_name"].fillna("").astype(str).str.lower() == player_name.lower()]
    if rows.empty:
        return None
    row = rows.iloc[0]
    status = str(row.get("preview_status") or "")
    if status == "known_local" and not any(
        truthy(row.get(flag))
        for flag in [
            "is_current_rookie", "has_depth_chart_2026", "has_roster_movement_2026",
            "team_conflict_2026", "identity_override_applied_2026", "team_override_applied_2026",
        ]
    ):
        return None
    return _preview_details(row)


def _player_seasons(player_key: str) -> list[dict]:
    seasons = _DATA.get("seasons")
    if seasons is None or seasons.empty:
        return []
    rows = seasons[seasons["player_key"].astype(str) == str(player_key)].sort_values("season")
    cols = [
        "season", "team", "position", "age", "years_exp", "games", "status",
        "passing_yards", "passing_epa", "rushing_yards", "rushing_epa",
        "receiving_yards", "receiving_epa", "has_roster", "has_player_stats",
    ]
    return [
        {c: nan_to_none(r.get(c)) for c in cols if c in rows.columns}
        for _, r in rows.iterrows()
    ]


CAREER_STAT_COLS = [
    "completions", "attempts", "passing_yards", "passing_tds", "interceptions",
    "sacks", "carries", "rushing_yards", "rushing_tds", "receptions", "targets",
    "receiving_yards", "receiving_tds", "fantasy_points", "fantasy_points_ppr",
    "special_teams_tds",
]


def _gsis_from_player_key(player_key: str | None) -> str | None:
    if not player_key:
        return None
    text = str(player_key)
    return text.replace("gsis:", "", 1) if text.startswith("gsis:") else None


def _career_stats(gsis_id: str | None) -> dict:
    """Aggregate local nflverse weekly rows into regular/postseason career tables."""
    weekly = _DATA.get("stats_weekly")
    if weekly is None or weekly.empty or not gsis_id or "player_id" not in weekly.columns:
        return {"source": None, "regular_season": [], "postseason": [], "totals": {}}

    rows = weekly[weekly["player_id"].astype(str) == str(gsis_id)].copy()
    if rows.empty:
        return {"source": "data/nflverse/player_stats_weekly.csv", "regular_season": [], "postseason": [], "totals": {}}

    def teams(series):
        vals = [str(v) for v in series.dropna().unique() if str(v)]
        return "/".join(vals) if vals else None

    agg_spec = {
        "team": ("recent_team", teams),
        "games": ("week", "count"),
    }
    for col in CAREER_STAT_COLS:
        if col in rows.columns:
            agg_spec[col] = (col, "sum")

    grouped = (
        rows.groupby(["season", "season_type"], dropna=False)
        .agg(**agg_spec)
        .reset_index()
        .sort_values(["season", "season_type"])
    )
    _add_career_rates(grouped)

    def clean_record(record):
        return {k: nan_to_none(v) for k, v in record.items()}

    regular = [
        clean_record(r)
        for r in grouped[grouped["season_type"] == "REG"].to_dict(orient="records")
    ]
    postseason = [
        clean_record(r)
        for r in grouped[grouped["season_type"] == "POST"].to_dict(orient="records")
    ]

    totals = {}
    for split, label in [("REG", "regular_season"), ("POST", "postseason")]:
        split_rows = grouped[grouped["season_type"] == split]
        totals[label] = {
            "seasons": int(split_rows["season"].nunique()) if not split_rows.empty else 0,
            "games": int(split_rows["games"].sum()) if not split_rows.empty else 0,
        }
        for col in CAREER_STAT_COLS:
            if col in split_rows.columns:
                totals[label][col] = nan_to_none(split_rows[col].sum())
        _add_total_rates(totals[label])

    return {
        "source": "data/nflverse/player_stats_weekly.csv",
        "regular_season": regular,
        "postseason": postseason,
        "totals": totals,
        "coverage_note": "Aggregated from local nflverse weekly player stats. Playoff rows appear when season_type is POST. This local file includes special teams TDs, but not kick/punt return attempts or return yards.",
    }


def _add_career_rates(df: pd.DataFrame) -> None:
    def rate(num_col, den_col, out_col, multiplier=1.0):
        if num_col not in df.columns or den_col not in df.columns:
            return
        den = pd.to_numeric(df[den_col], errors="coerce")
        num = pd.to_numeric(df[num_col], errors="coerce")
        df[out_col] = (num / den * multiplier).where(den > 0)

    rate("completions", "attempts", "completion_pct", 100.0)
    rate("passing_yards", "attempts", "passing_yards_per_attempt")
    rate("rushing_yards", "carries", "rushing_yards_per_carry")
    rate("receiving_yards", "receptions", "receiving_yards_per_reception")
    rate("receptions", "targets", "catch_pct", 100.0)


def _add_total_rates(total: dict) -> None:
    def rate(num_col, den_col, out_col, multiplier=1.0):
        den = total.get(den_col)
        num = total.get(num_col)
        if den in (None, 0) or num is None:
            return
        total[out_col] = round(float(num) / float(den) * multiplier, 2)

    rate("completions", "attempts", "completion_pct", 100.0)
    rate("passing_yards", "attempts", "passing_yards_per_attempt")
    rate("rushing_yards", "carries", "rushing_yards_per_carry")
    rate("receiving_yards", "receptions", "receiving_yards_per_reception")
    rate("receptions", "targets", "catch_pct", 100.0)


def _return_stats(gsis_id: str | None = None, player_name: str | None = None) -> dict | None:
    returns = _DATA.get("return_summary")
    if returns is None or returns.empty:
        return None

    rows = pd.DataFrame()
    if gsis_id and "gsis_id" in returns.columns:
        rows = returns[returns["gsis_id"].astype(str) == str(gsis_id)].copy()
    if rows.empty and player_name and "player_name" in returns.columns:
        rows = returns[returns["player_name"].fillna("").astype(str).str.lower() == player_name.lower()].copy()
    if rows.empty:
        return None

    row = rows.iloc[0]
    return {
        "source": nan_to_none(row.get("source_name")),
        "source_url": nan_to_none(row.get("source_url")),
        "source_checked_date": nan_to_none(row.get("source_checked_date")),
        "source_note": nan_to_none(row.get("source_note")),
        "scope": nan_to_none(row.get("scope")),
        "games": nan_to_none(row.get("games")),
        "kick_returns": nan_to_none(row.get("kick_returns")),
        "kick_return_yards": nan_to_none(row.get("kick_return_yards")),
        "kick_return_avg": nan_to_none(row.get("kick_return_avg")),
        "kick_return_tds": nan_to_none(row.get("kick_return_tds")),
        "punt_returns": nan_to_none(row.get("punt_returns")),
        "punt_return_yards": nan_to_none(row.get("punt_return_yards")),
        "punt_return_avg": nan_to_none(row.get("punt_return_avg")),
        "punt_return_tds": nan_to_none(row.get("punt_return_tds")),
        "total_return_yards": nan_to_none(row.get("total_return_yards")),
        "total_kick_punt_return_tds": nan_to_none(row.get("total_kick_punt_return_tds")),
    }


COLLEGE_STAT_MAP = {
    ("passing", "ATT"): "passing_attempts",
    ("passing", "COMPLETIONS"): "passing_completions",
    ("passing", "PCT"): "passing_completion_pct",
    ("passing", "YDS"): "passing_yards",
    ("passing", "TD"): "passing_tds",
    ("passing", "INT"): "passing_interceptions",
    ("passing", "YPA"): "passing_yards_per_attempt",
    ("rushing", "CAR"): "rushing_carries",
    ("rushing", "YDS"): "rushing_yards",
    ("rushing", "TD"): "rushing_tds",
    ("rushing", "YPC"): "rushing_yards_per_carry",
    ("rushing", "LONG"): "rushing_long",
    ("receiving", "REC"): "receiving_receptions",
    ("receiving", "YDS"): "receiving_yards",
    ("receiving", "TD"): "receiving_tds",
    ("receiving", "YPR"): "receiving_yards_per_reception",
    ("receiving", "LONG"): "receiving_long",
    ("kickreturns", "NO"): "kick_returns",
    ("kickreturns", "YDS"): "kick_return_yards",
    ("kickreturns", "AVG"): "kick_return_avg",
    ("kickreturns", "TD"): "kick_return_tds",
    ("kickreturns", "LONG"): "kick_return_long",
    ("puntreturns", "NO"): "punt_returns",
    ("puntreturns", "YDS"): "punt_return_yards",
    ("puntreturns", "AVG"): "punt_return_avg",
    ("puntreturns", "TD"): "punt_return_tds",
    ("puntreturns", "LONG"): "punt_return_long",
    ("defensive", "TOT"): "def_tackles",
    ("defensive", "SOLO"): "def_solo_tackles",
    ("defensive", "SACKS"): "def_sacks",
    ("defensive", "TFL"): "def_tfl",
    ("defensive", "INT"): "def_interceptions",
    ("defensive", "PD"): "def_passes_defended",
    ("defensive", "QB_HUR"): "def_qb_hurries",
    ("fumbles", "FUM"): "fumbles",
    ("fumbles", "LOST"): "fumbles_lost",
    ("fumbles", "REC"): "fumbles_recovered",
}


def _college_rows(df_key: str, player_name: str | None) -> pd.DataFrame:
    df = _DATA.get(df_key)
    if df is None or df.empty or not player_name:
        return pd.DataFrame()
    name_norm = normalize_person_name(player_name)
    if not name_norm:
        return pd.DataFrame()
    if "_name_norm" in df.columns:
        rows = df[df["_name_norm"] == name_norm].copy()
        if not rows.empty:
            return rows
        # Handles searches such as "Rueben Bain" when source has "Rueben Bain Jr."
        return df[df["_name_norm"].str.startswith(name_norm + " ", na=False)].copy()
    name_col = COLLEGE_NAME_COLUMNS.get(df_key)
    if not name_col or name_col not in df.columns:
        return pd.DataFrame()
    return df[df[name_col].map(normalize_person_name) == name_norm].copy()


def _college_cfbd_stats(player_name: str | None) -> list[dict]:
    rows = _college_rows("college_player_stats", player_name)
    if rows.empty:
        return []

    out = []
    group_cols = ["season", "team", "conference", "position"]
    for keys, group in rows.groupby(group_cols, dropna=False):
        season, team, conference, position = keys
        record = {
            "season": nan_to_none(season),
            "team": nan_to_none(team),
            "conference": nan_to_none(conference),
            "position": nan_to_none(position),
        }
        for _, r in group.iterrows():
            category = str(r.get("category") or "").lower()
            stat_type = str(r.get("statType") or "").upper().replace(" ", "_")
            out_key = COLLEGE_STAT_MAP.get((category, stat_type))
            if out_key:
                record[out_key] = nan_to_none(r.get("stat"))
        out.append(record)

    return sorted(out, key=lambda item: item.get("season") or 0)


def _college_table(df_key: str, player_name: str | None, cols: list[str]) -> list[dict]:
    rows = _college_rows(df_key, player_name)
    if rows.empty:
        return []
    rows = rows.sort_values(["season", "team" if "team" in rows.columns else "team_name"], na_position="last")
    return [
        {c: nan_to_none(r.get(c)) for c in cols if c in rows.columns}
        for _, r in rows.iterrows()
    ]


def _college_stats(player_name: str | None, college_name: str | None = None) -> dict | None:
    if not player_name:
        return None

    cfbd = _college_cfbd_stats(player_name)
    ppa = _college_table("college_ppa_season", player_name, [
        "season", "team", "conference", "position",
        "avg_ppa_all", "avg_ppa_pass", "avg_ppa_rush",
        "total_ppa_all", "total_ppa_pass", "total_ppa_rush",
    ])
    if not cfbd and not ppa:
        return None

    return {
        "source": "local college datasets",
        "sources": [
            "data/external/college/player_season_stats.csv",
            "data/external/college/player_ppa_season.csv",
        ],
        "coverage_note": "Local college coverage is strongest for recent players: CFBD player season stats 2004-2025 and college PPA 2013-2025. Older players or missing-source players may not have rows.",
        "player_name": player_name,
        "college": nan_to_none(college_name),
        "cfbd_seasons": cfbd,
        "ppa": ppa,
    }


def _parse_contract_years(value) -> list[dict]:
    if value is None:
        return []
    try:
        if pd.isna(value):
            return []
    except (TypeError, ValueError):
        pass
    years = []
    for match in re.findall(r"\{[^}]+\}", str(value), flags=re.S):
        try:
            parsed = ast.literal_eval(match)
        except (SyntaxError, ValueError):
            continue
        if isinstance(parsed, dict):
            years.append({k: nan_to_none(v) for k, v in parsed.items()})
    return years


def _current_contract(gsis_id: str | None = None, player_name: str | None = None) -> dict | None:
    contracts = _DATA.get("contracts_current")
    if contracts is None or contracts.empty:
        return None

    rows = pd.DataFrame()
    if gsis_id and "gsis_id" in contracts.columns:
        rows = contracts[contracts["gsis_id"].astype(str) == str(gsis_id)].copy()
    if rows.empty and player_name and "player" in contracts.columns:
        rows = contracts[contracts["player"].fillna("").astype(str).str.lower() == player_name.lower()].copy()
    if rows.empty:
        return None

    rows["_active_sort"] = rows["is_active"].apply(truthy) if "is_active" in rows.columns else False
    rows = rows.sort_values(["_active_sort", "year_signed", "value"], ascending=[False, False, False], na_position="last")
    row = rows.iloc[0]
    def contract_year(item) -> int:
        try:
            return int(item.get("year") or 0)
        except (TypeError, ValueError):
            return 9999

    yearly = _parse_contract_years(row.get("cols"))
    yearly = sorted(yearly, key=contract_year)
    active_year = next((y for y in yearly if contract_year(y) == 2026), None)
    if active_year is None:
        future = [y for y in yearly if 2026 <= contract_year(y) < 9999]
        active_year = future[0] if future else (yearly[-1] if yearly else None)

    return {
        "source": "data/nflverse/contracts.csv",
        "player": nan_to_none(row.get("player")),
        "team": nan_to_none(row.get("team")),
        "position": nan_to_none(row.get("position")),
        "is_active": truthy(row.get("is_active")),
        "year_signed": nan_to_none(row.get("year_signed")),
        "years": nan_to_none(row.get("years")),
        "value_m": nan_to_none(row.get("value")),
        "apy_m": nan_to_none(row.get("apy")),
        "guaranteed_m": nan_to_none(row.get("guaranteed")),
        "gsis_id": nan_to_none(row.get("gsis_id")),
        "has_2026_contract": any(contract_year(y) == 2026 for y in yearly),
        "active_year": active_year,
        "yearly": yearly,
    }


def _data_coverage(player_row) -> dict:
    keys = [
        "has_rosters", "has_rosters_weekly", "has_draft_picks",
    ]
    return {k: bool(player_row.get(k)) for k in keys if k in player_row.index}


def _find_generated_row(df_key: str, player_key: str | None = None, player_name: str | None = None):
    df = _DATA.get(df_key)
    if df is None or df.empty:
        return None

    rows = pd.DataFrame()
    if player_key and "player_key" in df.columns:
        rows = df[df["player_key"].astype(str) == str(player_key)]
    if rows.empty and player_name and "player_name" in df.columns:
        rows = df[df["player_name"].fillna("").astype(str).str.lower() == player_name.lower()]
    if rows.empty:
        return None
    return rows.iloc[0]


def _availability_risk(player_key: str | None = None, player_name: str | None = None) -> dict | None:
    row = _find_generated_row("availability_risk", player_key, player_name)
    if row is None:
        return None
    return row_to_dict(row, [
        "availability_risk_v0", "availability_score_v0", "avg_games_last3",
        "availability_confidence_v0", "latest_availability_season",
    ])


# ── Player lookup ─────────────────────────────────────────────────────────────


def resolve_team(team_input: str) -> Optional[str]:
    if not team_input or not team_input.strip():
        return None
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty or "preview_team" not in preview.columns:
        return None
    t = canonical_team_code(team_input)
    valid = set(preview["preview_team"].dropna().map(canonical_team_code))
    if t in valid:
        return t
    alias = TEAM_ALIASES.get(team_input.lower().strip())
    if alias and alias.upper() in valid:
        return alias.upper()
    match = process.extractOne(t, list(valid), scorer=fuzz.ratio, score_cutoff=60)
    return match[0] if match else None


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {
        "status": "ok" if not _LOAD_ERRORS else "degraded",
        "files_loaded": len(_DATA),
        "load_errors": _LOAD_ERRORS,
    }


@app.get("/players/search")
def player_search(
    q: str = Query("", description="Player name or alias"),
    limit: int = Query(8, ge=1, le=25),
):
    """Autocomplete/search across the local all-player index."""
    preview = _DATA.get("players_preview_2026")
    prospects = _DATA.get("draft_class_2026")
    players = preview if preview is not None and not preview.empty else _DATA.get("players")
    if (players is None or players.empty) and (prospects is None or prospects.empty):
        return {"query": q, "count": 0, "players": []}

    query = q.strip().lower()
    query_variants = _query_variants(query)
    result = []
    if not query:
        pool = players.sort_values(["is_current_local", "last_season"], ascending=[False, False])
        rows = pool.head(limit)
        result = [_preview_identity(row) if "preview_status" in players.columns else _player_identity(row) for _, row in rows.iterrows()]
    else:
        search = players["search_text"].fillna("").astype(str)
        contains_mask = pd.Series(False, index=players.index)
        for variant in query_variants:
            contains_mask = contains_mask | search.str.contains(variant, case=False, regex=False)
        contains = players[contains_mask]
        if contains.empty:
            choices = search.tolist()
            all_matches = []
            for variant in query_variants:
                all_matches.extend(process.extract(variant, choices, scorer=fuzz.token_sort_ratio, limit=limit))
            idxs = [idx for _, score, idx in all_matches if score >= 45]
            idxs = list(dict.fromkeys(idxs))[:limit]
            rows = players.iloc[idxs] if idxs else players.iloc[[]]
        else:
            rows = contains.sort_values(
                ["is_current_local", "last_season", "player_name"],
                ascending=[False, False, True],
                na_position="last",
            ).head(limit)

        if "preview_status" in players.columns:
            result.extend(_preview_identity(row) for _, row in rows.head(limit).iterrows())
        else:
            result.extend(_player_identity(row) for _, row in rows.head(limit).iterrows())

        if prospects is not None and not prospects.empty:
            prospect_search = (
                prospects["player_name"].fillna("").astype(str) + " "
                + prospects["position"].fillna("").astype(str) + " "
                + prospects["category"].fillna("").astype(str) + " "
                + prospects["college"].fillna("").astype(str)
            ).str.lower()
            prospect_contains = prospects[prospect_search.str.contains(query, case=False, regex=False)]
            if prospect_contains.empty:
                matches = process.extract(query, prospect_search.tolist(), scorer=fuzz.token_sort_ratio, limit=limit, score_cutoff=55)
                idxs = [idx for _, score, idx in matches]
                prospect_rows = prospects.iloc[idxs] if idxs else prospects.iloc[[]]
            else:
                prospect_rows = prospect_contains.sort_values(["round", "pick", "player_name"], na_position="last").head(limit)
            result.extend(_prospect_identity(row) for _, row in prospect_rows.head(limit).iterrows())

        priority = {"draft_prospect": 0, "nfl_player": 1, "preview_player": 2}
        query_norm = normalize_person_name(q)
        result = sorted(
            {item["player_key"]: item for item in result}.values(),
            key=lambda item: (
                0 if normalize_person_name(item.get("player_name")) == query_norm else 1,
                priority.get(item.get("result_type"), 3),
                item.get("draft_round") if item.get("draft_round") is not None else 99,
                item.get("draft_pick") if item.get("draft_pick") is not None else 999,
                item.get("player_name") or "",
            ),
        )[:limit]
    return {"query": q, "count": len(result), "players": result}


@app.get("/preview/players")
def preview_players(
    bucket: str = Query("watchlist", description="watchlist, needs_validation, preview_only, no_team, free_agent, unassigned, retired, or all"),
    position: Optional[str] = Query(None),
    team: Optional[str] = Query(None),
    limit: int = Query(250, ge=1, le=1000),
):
    """Report-only 2026 preview player watchlist. Does not mutate trusted player data."""
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty:
        return {"source": "players_preview_2026", "count": 0, "players": [], "warning": "2026 preview index not loaded"}

    df = preview.copy()
    df["_is_preview_only"] = ~df["is_in_players_master"].fillna(False)
    df["_needs_validation"] = df["needs_validation"].fillna(False)
    df["_missing_team"] = df["preview_team"].isna() | (df["preview_team"].fillna("").astype(str).str.strip() == "")
    df["_roster_status"] = df["preview_roster_status"].fillna("").astype(str)

    bucket_key = bucket.strip().lower()
    if bucket_key == "watchlist":
        df = df[df["_needs_validation"] | df["_is_preview_only"] | df["_missing_team"] | (df["_roster_status"] != "")]
    elif bucket_key == "needs_validation":
        df = df[df["_needs_validation"]]
    elif bucket_key == "preview_only":
        df = df[df["_is_preview_only"]]
    elif bucket_key == "no_team":
        df = df[df["_missing_team"]]
    elif bucket_key == "free_agent":
        df = df[df["_roster_status"] == "free_agent"]
    elif bucket_key == "unassigned":
        df = df[df["_roster_status"] == "unassigned_rookie_preview"]
    elif bucket_key == "retired":
        df = df[df["_roster_status"] == "retired_before_nfl_roster"]
    elif bucket_key != "all":
        raise HTTPException(status_code=400, detail="Unknown preview bucket")

    if position:
        df = df[df["position"].fillna("").astype(str).str.upper() == position.upper()]
    if team:
        df = df[df["preview_team"].map(canonical_team_code) == canonical_team_code(team)]

    summary = {
        "rows": int(len(preview)),
        "watchlist": int((preview["needs_validation"].fillna(False) | ~preview["is_in_players_master"].fillna(False)).sum()),
        "needs_validation": int(preview["needs_validation"].fillna(False).sum()),
        "preview_only": int((~preview["is_in_players_master"].fillna(False)).sum()),
        "missing_team": int((preview["preview_team"].isna() | (preview["preview_team"].fillna("").astype(str).str.strip() == "")).sum()),
        "free_agent": int((preview["preview_roster_status"].fillna("").astype(str) == "free_agent").sum()),
        "unassigned": int((preview["preview_roster_status"].fillna("").astype(str) == "unassigned_rookie_preview").sum()),
        "retired": int((preview["preview_roster_status"].fillna("").astype(str) == "retired_before_nfl_roster").sum()),
    }

    status_order = {"free_agent": 0, "unassigned_rookie_preview": 1, "retired_before_nfl_roster": 2}
    df["_status_sort"] = df["_roster_status"].map(status_order).fillna(9)
    df = df.sort_values(
        ["_missing_team", "_needs_validation", "_status_sort", "preview_team", "position", "player_name"],
        ascending=[False, False, True, True, True, True],
        na_position="last",
    )
    cols = [
        "player_key", "player_name", "position", "preview_team", "latest_local_team",
        "preview_status", "preview_confidence", "preview_roster_status", "needs_validation",
        "is_current_rookie", "is_in_players_master", "has_depth_chart_2026",
        "has_roster_movement_2026", "draft_year", "draft_round", "draft_pick", "college",
        "identity_override_reason_2026", "preview_sources",
    ]
    total_count = int(len(df))
    players = [{c: nan_to_none(row.get(c)) for c in cols if c in df.columns} for _, row in df.head(limit).iterrows()]
    return {
        "source": "players_preview_2026",
        "bucket": bucket_key,
        "count": total_count,
        "shown_count": len(players),
        "summary": summary,
        "players": players,
        "warning": "2026 preview watchlist. Use this to audit current-context gaps; do not treat unvalidated rows as trusted roster truth.",
    }


@app.get("/players/{player_key}")
def player_profile(player_key: str):
    """Canonical player profile from the local index."""
    prospect = find_draft_prospect_exact(player_key)
    if prospect is not None:
        return {
            **_prospect_identity(prospect),
            "source": "draft_prospect",
            "season": 2026,
            "data_coverage": {},
            "seasons": [],
            "prospect_details": _prospect_details(prospect),
            "college_stats": _college_stats(prospect.get("player_name"), prospect.get("college")),
        }

    row = find_player_index_exact(player_key)
    if row is None:
        preview = find_preview_player_exact(player_key)
        if preview is None:
            raise HTTPException(status_code=404, detail=f"Player not found: '{player_key}'")
        return {
            **_preview_identity(preview),
            "data_coverage": {},
            "seasons": [],
            "preview_details": _preview_details(preview),
            "college_stats": _college_stats(preview.get("player_name"), preview.get("college")),
        }
    key = row["player_key"]
    gsis_id = _gsis_from_player_key(key)
    return {
        **_player_identity(row),
        "aliases": nan_to_none(row.get("aliases")),
        "data_coverage": _data_coverage(row),
        "seasons": _player_seasons(key),
        "career_stats": _career_stats(gsis_id),
        "return_stats": _return_stats(gsis_id, row.get("player_name")),
        "college_stats": _college_stats(row.get("player_name"), row.get("college")),
        "current_contract": _current_contract(gsis_id, row.get("player_name")),
        "preview_details": _preview_details_for_player(key, row.get("player_name")),
    }


@app.get("/players/{player_key}/seasons")
def player_profile_seasons(player_key: str):
    row = find_player_index(player_key)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Player not found: '{player_key}'")
    seasons = _player_seasons(row["player_key"])
    return {"player": _player_identity(row), "count": len(seasons), "seasons": seasons}


def _latest_row(df_key: str, gsis_id: str | None):
    """Most recent row for a player in a per-player or per-season feature file."""
    df = _DATA.get(df_key)
    if df is None or df.empty or not gsis_id:
        return None
    rows = df[df["gsis_id"].astype(str) == str(gsis_id)]
    if rows.empty:
        return None
    if "season" in rows.columns:
        rows = rows.sort_values("season")
    return rows.iloc[-1]


def _feature(df_key: str, gsis_id: str | None, cols: list[str]) -> dict:
    row = _latest_row(df_key, gsis_id)
    if row is None:
        return {}
    out = row_to_dict(row, cols)
    if all(out.get(c) is None for c in cols if c not in {"season", "draft_year", "recruit_year"}):
        return {}
    return out


# Next Gen Stats: volume column, then {field shown: source column}
NGS_FIELDS = {
    "passing": ("ngs_pass_attempts", {
        "ngs_cpae": "ngs_pass_completion_percentage_above_expectation",
        "ngs_aggressiveness": "ngs_pass_aggressiveness",
        "ngs_avg_air_yards": "ngs_pass_avg_intended_air_yards",
    }),
    "receiving": ("ngs_recv_targets", {
        "ngs_avg_separation": "ngs_recv_avg_separation",
        "ngs_yac_above_exp": "ngs_recv_avg_yac_above_expectation",
    }),
    "rushing": ("ngs_rush_rush_attempts", {
        "ngs_ryoe_per_att": "ngs_rush_rush_yards_over_expected_per_att",
        "ngs_efficiency": "ngs_rush_efficiency",
    }),
}


def _ngs_tracking(gsis_id: str | None) -> dict:
    """Latest season of Next Gen Stats, using whichever role the player had the most volume in."""
    df = _DATA.get("ngs")
    if df is None or df.empty or not gsis_id:
        return {}
    rows = df[df["player_gsis_id"].astype(str) == str(gsis_id)]
    if rows.empty:
        return {}
    season = rows["season"].max()
    best = None
    for _, row in rows[rows["season"] == season].iterrows():
        for source, (volume_col, fields) in NGS_FIELDS.items():
            volume = row.get(volume_col)
            if pd.notna(volume) and (best is None or volume > best[0]):
                best = (volume, source, {k: nan_to_none(row.get(c)) for k, c in fields.items()})
    if best is None:
        return {}
    return {"source": best[1], "season": nan_to_none(season), **best[2]}


def _player_features(gsis_id: str | None) -> dict:
    """Open-data feature blocks shown on the player report. Empty when a player has no rows."""
    return {
        "ngs_tracking": _ngs_tracking(gsis_id),
        "recruiting": _feature("rec", gsis_id, [
            "recruiting_stars", "recruiting_rating", "recruiting_ranking", "recruit_year",
        ]),
        "college": _feature("college", gsis_id, [
            "preDraftGrade", "college_ppa_avg", "college_ppa_best", "draft_year",
        ]),
    }


def _indexed_player_report(indexed: pd.Series) -> dict:
    key = indexed.get("player_key")
    name = indexed.get("player_name")
    gsis_id = _gsis_from_player_key(key)
    preview_details = _preview_details_for_player(key, name)
    first_season = nan_to_none(indexed.get("first_season"))
    last_season = nan_to_none(indexed.get("last_season"))
    years_exp = None
    if first_season is not None and last_season is not None:
        years_exp = int(last_season) - int(first_season) + 1
    return {
        "player_key": nan_to_none(key),
        "player_name": nan_to_none(name),
        "team": nan_to_none(indexed.get("latest_team")),
        "position": nan_to_none(indexed.get("position")) or (preview_details or {}).get("position"),
        "source": "player_index",
        "season": last_season,
        "years_exp": years_exp,
        "availability_risk": _availability_risk(player_key=key),
        **_player_features(gsis_id),
        "current_contract": _current_contract(gsis_id, name),
        "data_coverage": _data_coverage(indexed),
        "seasons": _player_seasons(key),
        "career_stats": _career_stats(gsis_id),
        "return_stats": _return_stats(gsis_id, name),
        "college_stats": _college_stats(name, indexed.get("college")),
        "preview_details": preview_details,
    }


def _prospect_report(row) -> dict:
    return {
        "player_key": _prospect_key(row),
        "player_name": nan_to_none(row.get("player_name")),
        "team": canonical_team_code(row.get("team")),
        "position": nan_to_none(row.get("position")),
        "source": "draft_prospect",
        "season": 2026,
        "data_coverage": {},
        "seasons": [],
        "prospect_details": _prospect_details(row),
        "college_stats": _college_stats(row.get("player_name"), row.get("college")),
    }


def _preview_report(row) -> dict:
    return {
        "player_key": nan_to_none(row.get("player_key")),
        "player_name": nan_to_none(row.get("player_name")),
        "team": nan_to_none(row.get("preview_team") or row.get("team")),
        "position": nan_to_none(row.get("position")),
        "source": "preview_2026",
        "season": 2026,
        "data_coverage": {},
        "seasons": [],
        "preview_details": _preview_details(row),
        "college_stats": _college_stats(row.get("player_name"), row.get("college")),
    }


@app.get("/player/{name}")
def player_report(name: str):
    """
    Full player report. Exact key and name matches win; fuzzy matching is only a fallback.
    """
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail="Player name cannot be empty")

    lookups = [
        (find_player_index_exact, _indexed_player_report),
        (find_draft_prospect_exact, _prospect_report),
        (find_preview_player_exact, _preview_report),
        (find_player_index, _indexed_player_report),
        (find_preview_player, _preview_report),
        (find_draft_prospect, _prospect_report),
    ]
    for find, build in lookups:
        row = find(name)
        if row is not None:
            return build(row)
    raise HTTPException(
        status_code=404,
        detail=f"Player not found: '{name}'. Try a partial name or check spelling.",
    )


@app.get("/team/{team_abbr}")
def team_detail(team_abbr: str):
    """
    2026 roster preview and schedule context for one team.
    Accepts abbreviation, city name, or nickname (fuzzy matched).
    """
    if not team_abbr or not team_abbr.strip():
        raise HTTPException(status_code=400, detail="Team name cannot be empty")

    team = resolve_team(team_abbr)
    if not team:
        raise HTTPException(
            status_code=404,
            detail=f"Team not found: '{team_abbr}'. Try abbreviation (PHI, KC) or city/nickname.",
        )
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty:
        raise HTTPException(status_code=503, detail="2026 preview data not loaded")
    all_preview = preview.copy()
    all_preview["_preview_team_canon"] = all_preview["preview_team"].map(canonical_team_code)
    df = all_preview[all_preview["_preview_team_canon"] == team].copy()
    evidence = (
        df["has_depth_chart_2026"].fillna(False)
        | df["is_current_rookie"].fillna(False)
        | df["has_roster_movement_2026"].fillna(False)
    )
    df = df[evidence].copy()
    if df.empty:
        raise HTTPException(status_code=404, detail=f"No 2026 preview data for team: {team}")

    df["is_preview_only_bool"] = ~df["is_in_players_master"].fillna(False)
    df["is_rookie_bool"] = df["is_current_rookie"].fillna(False)
    df["needs_validation_bool"] = df["needs_validation"].fillna(False)
    df["high_conf_bool"] = df["preview_confidence"].fillna("") == "high"
    df["medium_conf_bool"] = df["preview_confidence"].fillna("") == "medium"
    score = round(
        float(df["high_conf_bool"].sum() + df["medium_conf_bool"].sum() * 0.35 + df["is_rookie_bool"].sum() * 0.25 - df["needs_validation_bool"].sum() * 0.15),
        1,
    )
    schedule_context = _DATA.get("team_schedule_context_2026")
    schedule_row = pd.DataFrame()
    if schedule_context is not None and not schedule_context.empty:
        schedule_row = schedule_context[schedule_context["team"].astype(str).str.upper() == team]

    def preview_player_rows(frame, limit=40):
        out = []
        cols = [
            "player_key", "player_name", "position", "preview_team", "latest_local_team",
            "preview_status", "preview_confidence", "preview_roster_status", "is_current_rookie",
            "has_depth_chart_2026", "has_roster_movement_2026", "needs_validation",
            "identity_override_applied_2026", "identity_override_reason_2026",
            "draft_year", "draft_round", "draft_pick", "college",
        ]
        for _, r in frame.head(limit).iterrows():
            out.append({c: nan_to_none(r.get(c)) for c in cols if c in frame.columns})
        return out

    confidence_order = {"high": 0, "medium": 1, "low": 2}
    df["_confidence_sort"] = df["preview_confidence"].map(confidence_order).fillna(3)
    sorted_df = df.sort_values(
        ["_confidence_sort", "position", "player_name"],
        ascending=[True, True, True],
        na_position="last",
    )
    rookies = df[df["is_current_rookie"].fillna(False)].sort_values(
        ["draft_round", "draft_pick", "player_name"],
        na_position="last",
    )
    validation = df[df["needs_validation"].fillna(False)].sort_values(["position", "player_name"])
    return {
        "team": team,
        "season": 2026,
        "source": "players_preview_2026",
        "warning": "2026 preview roster, depth and rookie context. The coverage score measures data coverage, not team quality.",
        "preview_coverage_score": score,
        "schedule_context": row_to_dict(schedule_row.iloc[0], [
            "schedule_context_rank_2026", "schedule_context_2026_v1",
            "projected_market_wins_2026", "moneyline_games_2026",
            "missing_moneyline_games_2026", "avg_implied_win_prob_2026",
            "avg_spread_team_2026", "home_games_2026", "away_games_2026",
            "neutral_games_2026", "division_games_2026", "avg_rest_days_2026",
            "min_rest_days_2026", "net_rest_days_2026", "short_rest_games_2026",
            "extended_rest_games_2026", "rest_advantage_games_2026",
            "rest_disadvantage_games_2026", "road_travel_miles_approx_2026",
        ]) if not schedule_row.empty else {},
        "counts": {
            "players": int(len(df)),
            "high_confidence": int(df["high_conf_bool"].sum()),
            "medium_confidence": int(df["medium_conf_bool"].sum()),
            "preview_only": int(df["is_preview_only_bool"].sum()),
            "rookies": int(df["is_rookie_bool"].sum()),
            "needs_validation": int(df["needs_validation_bool"].sum()),
        },
        "roster_preview": preview_player_rows(sorted_df, 80),
        "rookies": preview_player_rows(rookies, 30),
        "needs_validation": preview_player_rows(validation, 30),
    }


@app.get("/rookies")
def rookies(
    position:   Optional[str] = Query(None, description="Filter by position"),
    draft_year: Optional[int] = Query(2026, description="Filter by draft year"),
    limit:      int           = Query(500, le=500, ge=1),
):
    """Draft class / rookie view. 2026 is the newest class; 2025 is last season's rookies."""
    selected_year = 2026 if draft_year is None else int(draft_year)
    if selected_year not in (2025, 2026):
        raise HTTPException(status_code=400, detail="Only the 2025 and 2026 draft classes are available")
    if selected_year == 2026:
        candidates = _DATA.get("draft_class_2026", pd.DataFrame())
        if candidates.empty:
            return {"count": 0, "source": "draft_class_2026", "players": []}
        df = candidates.copy()
        if position:
            pos = position.upper()
            df = df[
                (df["position"].fillna("").astype(str).str.upper() == pos)
                | (df["category"].fillna("").astype(str).str.upper() == pos)
            ]
        df = df.sort_values(["round", "pick", "player_name"], ascending=[True, True, True], na_position="last").head(limit)
        players = []
        for _, r in df.iterrows():
            players.append({
                "player_key": _prospect_key(r),
                "player_name": nan_to_none(r.get("player_name")),
                "position": nan_to_none(r.get("position")),
                "team": canonical_team_code(r.get("team")),
                "draft_year": 2026,
                "draft_round": nan_to_none(r.get("round")),
                "draft_pick": nan_to_none(r.get("pick")),
                "college": nan_to_none(r.get("college")),
                "preview_status": "draft_class_2026",
                "preview_confidence": "high" if pd.notna(r.get("pick")) else "medium",
                "needs_validation": bool(pd.isna(r.get("pick"))),
                "forty": nan_to_none(r.get("forty")),
                "height": nan_to_none(r.get("ht")),
                "weight": nan_to_none(r.get("wt")),
            })
        return {
            "count": len(players),
            "source": "draft_class_2026",
            "warning": "2026 draft class: 257 drafted players plus undrafted combine participants from nflverse. NFL stats for this class are not loaded.",
            "players": players,
        }

    preview = _DATA.get("players_preview_2026", pd.DataFrame())
    if preview.empty:
        return {"count": 0, "source": "players_preview_2026", "players": []}
    df = preview[preview["is_current_rookie"].fillna(False)].copy()
    if position:
        df = df[df["position"].fillna("").astype(str).str.upper() == position.upper()]
    if draft_year:
        df = df[df["draft_year"].fillna(2025).astype(float).astype(int) == int(draft_year)]
    conf_order = {"high": 0, "medium": 1, "low": 2}
    df["_confidence_rank"] = df["preview_confidence"].fillna("low").map(conf_order).fillna(2)
    df = df.sort_values(
        ["_confidence_rank", "draft_round", "draft_pick", "player_name"],
        ascending=[True, True, True, True],
        na_position="last",
    ).head(limit)
    players = []
    for _, r in df.iterrows():
        players.append({
            "player_key": nan_to_none(r.get("player_key")),
            "player_name": nan_to_none(r.get("player_name")),
            "position": nan_to_none(r.get("position")),
            "team": nan_to_none(r.get("preview_team") or r.get("team")),
            "draft_year": nan_to_none(r.get("draft_year")),
            "draft_round": nan_to_none(r.get("draft_round")),
            "draft_pick": nan_to_none(r.get("draft_pick")),
            "college": nan_to_none(r.get("college")),
            "preview_status": nan_to_none(r.get("preview_status")),
            "preview_confidence": nan_to_none(r.get("preview_confidence")),
            "needs_validation": truthy(r.get("needs_validation")),
        })
    return {
        "count": len(players),
        "source": "players_preview_2026",
        "warning": "2025 draft class in 2026 season roster context. Some rows are preview-only.",
        "players": players,
    }


@app.get("/teams")
def list_teams():
    """All teams with 2026 roster coverage and schedule context."""
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty:
        return {"teams": [], "warning": "2026 preview index not loaded"}
    df = preview[preview["preview_team"].notna()].copy()
    df["preview_team"] = df["preview_team"].map(canonical_team_code)
    has_2026_evidence = (
        df["has_depth_chart_2026"].fillna(False)
        | df["is_current_rookie"].fillna(False)
        | df["has_roster_movement_2026"].fillna(False)
    )
    df = df[has_2026_evidence].copy()
    df["is_preview_only_bool"] = ~df["is_in_players_master"].fillna(False)
    df["is_rookie_bool"] = df["is_current_rookie"].fillna(False)
    df["is_depth_bool"] = df["has_depth_chart_2026"].fillna(False)
    df["is_movement_bool"] = df["has_roster_movement_2026"].fillna(False)
    df["needs_validation_bool"] = df["needs_validation"].fillna(False)
    df["high_conf_bool"] = df["preview_confidence"].fillna("") == "high"
    df["medium_conf_bool"] = df["preview_confidence"].fillna("") == "medium"
    grouped = df.groupby("preview_team").agg(
        players=("player_key", "count"),
        high_confidence=("high_conf_bool", "sum"),
        medium_confidence=("medium_conf_bool", "sum"),
        preview_only=("is_preview_only_bool", "sum"),
        rookies=("is_rookie_bool", "sum"),
        depth_chart_players=("is_depth_bool", "sum"),
        movement_players=("is_movement_bool", "sum"),
        needs_validation=("needs_validation_bool", "sum"),
    ).reset_index().rename(columns={"preview_team": "team"})
    grouped["preview_coverage_score"] = (
        grouped["high_confidence"] * 1.0
        + grouped["medium_confidence"] * 0.35
        + grouped["rookies"] * 0.25
        - grouped["needs_validation"] * 0.15
    ).round(1)
    schedule_context = _DATA.get("team_schedule_context_2026")
    if schedule_context is not None and not schedule_context.empty:
        schedule_cols = [
            "team", "schedule_context_rank_2026", "schedule_context_2026_v1",
            "projected_market_wins_2026", "moneyline_games_2026",
            "missing_moneyline_games_2026", "net_rest_days_2026",
            "short_rest_games_2026", "road_travel_miles_approx_2026",
        ]
        grouped = grouped.merge(
            schedule_context[[c for c in schedule_cols if c in schedule_context.columns]],
            on="team",
            how="left",
        )
    grouped = grouped.sort_values("team").reset_index(drop=True)
    return {
        "season": 2026,
        "source": "players_preview_2026",
        "warning": "Coverage shows how much 2026 roster data is loaded for a team. It is not a team-quality ranking.",
        "teams": [
            {k: nan_to_none(v) for k, v in row.items()}
            for row in grouped.to_dict(orient="records")
        ],
    }
