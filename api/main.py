"""
NFL Player Intelligence API
Run: uvicorn api.main:app --reload  (from project root)

Endpoints:
  GET /player/{name}   full player intelligence report (fuzzy name match)
  GET /team/{abbr}     team roster audit vs championship template
  GET /rankings        ranked player list (filterable by position/team/side)
  GET /rookies         rookie projections (filterable)
  GET /teams           all 32 teams ranked by gap score
  GET /health          health check + data status
"""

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
    description="Surplus scoring, aging curves, scheme fit, rookie projection",
    version="2.0.0",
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
    "ncaa_passing": "player",
    "ncaa_rushing": "player",
    "ncaa_receiving": "player",
    "ncaa_defense": "player",
    "ncaa_pass_rush": "player",
    "ncaa_coverage": "player",
    "ncaa_blocking": "player",
}


@app.on_event("startup")
def load_data():
    """Load all model CSVs into memory at startup. Non-fatal if optional files missing."""
    _LOAD_ERRORS.clear()
    files = {
        "off":      "models/model1_surplus_rankings_2024.csv",
        "off_sf":   "models/model1_surplus_rankings_with_scheme_fit.csv",
        "def":      "models/model1b_defense_rankings_2024.csv",
        "def_sf":   "models/model1b_defense_rankings_with_scheme_fit.csv",
        "ol":       "models/model1c_ol_rankings_2024.csv",
        "gaps":     "models/roster_optimizer_team_gaps_2024.csv",
        "rec":      "models/recruiting_features.csv",
        "college":  "models/college_ppa_features.csv",
        "college_player_stats": "data/external/college/player_season_stats.csv",
        "college_ppa_season": "data/external/college/player_ppa_season.csv",
        "rookie":   "models/model4_rookie_projections.csv",
        "inj":      "models/injury_features.csv",
        "contract": "models/contract_features.csv",
        "contracts_current": "data/nflverse/contracts.csv",
        "stats_weekly": "data/nflverse/player_stats_weekly.csv",
        "return_summary": "api/seeds/return_stats_public_seed.csv",
        "ncaa_passing": "data/pff/ncaa_passing_summary.csv",
        "ncaa_rushing": "data/pff/ncaa_rushing_summary.csv",
        "ncaa_receiving": "data/pff/ncaa_receiving_summary.csv",
        "ncaa_defense": "data/pff/ncaa_defense_summary.csv",
        "ncaa_pass_rush": "data/pff/ncaa_defense_pass_rush.csv",
        "ncaa_coverage": "data/pff/ncaa_defense_coverage.csv",
        "ncaa_blocking": "data/pff/ncaa_offense_blocking.csv",
        "ngs":      "models/ngs_features.csv",
        "pressure": "models/pressure_features.csv",
        "recv_adv": "models/receiving_advanced_features.csv",
        "prush":    "models/pass_rush_features.csv",
        "players":  "data/derived/players_master.csv",
        "seasons":  "data/derived/player_seasons.csv",
        "coverage": "data/derived/data_coverage.csv",
        "internal_grades": "data/derived/internal_player_grades.csv",
        "internal_grades_v1": "data/derived/internal_player_grades_v1.csv",
        "availability_risk": "data/derived/availability_risk_v0.csv",
        "team_strength": "data/derived/team_strength_v0.csv",
        "team_strength_2026": "data/derived/team_strength_2026_v1.csv",
        "team_schedule_context_2026": "data/derived/team_schedule_context_2026_v1.csv",
        "rookie_model_v1_2026": "data/derived/rookie_model_v1_2026_projections.csv",
        "players_preview_2026": "data/derived/players_preview_2026.csv",
        "draft_class_2026": "data/derived/2026_preview/20260523_233358/rookies_candidate_2026_draft_preview.csv",
    }
    required = {"off", "def", "ol", "gaps"}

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
CHAMP_TEMPLATE = {
    "pff_off": None, "pff_pass": None, "pff_run": None,
    "pff_def": None, "pff_pass_rush": None, "pff_coverage": None,
    "pff_run_def": None, "pff_st": None,
}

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

OFFENSE_POSITIONS = {"QB", "WR", "RB", "TE"}
DEFENSE_POSITIONS = {"DL", "LB", "DB"}
OL_POSITIONS = {"G", "T", "C", "OT", "OG"}
VALID_POSITIONS = OFFENSE_POSITIONS | DEFENSE_POSITIONS | OL_POSITIONS
VALID_SIDES = {"offense", "defense", "ol"}
VALID_CONFIDENCE = {"high", "medium", "low"}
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


def _lookup_advanced(df_key, gsis_id, season=2024):
    """Return first matching row from a feature df for (gsis_id, season)."""
    df = _DATA.get(df_key)
    if df is None or gsis_id is None:
        return None
    rows = df[(df["gsis_id"] == gsis_id) & (df["season"] == season)]
    return rows.iloc[0] if not rows.empty else None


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
        "team": nan_to_none(row.get("team")),
        "first_season": None,
        "last_season": None,
        "is_current": False,
        "sources": "draft_class_2026",
        "preview_status": "draft_class_2026",
        "preview_confidence": "medium",
        "needs_validation": True,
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
        "candidate_team": nan_to_none(row.get("team")),
        "candidate_round": nan_to_none(row.get("round")),
        "candidate_pick": nan_to_none(row.get("pick")),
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
        "preview_confidence": "medium",
        "needs_validation": True,
        "source": "rookies_candidate_2026_draft_preview.csv",
        "warning": "2026 draft prospect/candidate context. Candidate team and pick are not final NFL roster truth.",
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
        "receiving_yards", "receiving_epa", "pff_off_grades_offense",
        "pff_def_grades_defense", "pff_blk_grades_pass_block", "cap_hit_m",
        "has_master_v5", "has_roster", "has_player_stats",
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
    blocking = _college_table("ncaa_blocking", player_name, [
        "season", "team_name", "position", "player_game_count",
    ])
    blocking = [
        row for row in blocking
        if str(row.get("position") or "").upper() in {"T", "G", "C", "OT", "OG"}
    ]
    pff = {
        "passing": _college_table("ncaa_passing", player_name, [
            "season", "team_name", "position", "player_game_count",
            "attempts", "completions", "completion_percent", "yards",
            "touchdowns", "interceptions", "ypa", "qb_rating",
            "grades_pass", "grades_offense", "btt_rate", "twp_rate",
        ]),
        "rushing": _college_table("ncaa_rushing", player_name, [
            "season", "team_name", "position", "player_game_count",
            "attempts", "yards", "touchdowns", "ypa", "fumbles",
        ]),
        "receiving": _college_table("ncaa_receiving", player_name, [
            "season", "team_name", "position", "player_game_count",
            "receptions", "targets", "caught_percent", "yards",
            "touchdowns", "yards_per_reception", "fumbles",
        ]),
        "defense": _college_table("ncaa_defense", player_name, [
            "season", "team_name", "position", "player_game_count",
            "tackles", "assists", "sacks", "hits", "forced_fumbles",
            "interceptions", "pass_break_ups",
        ]),
        "pass_rush": _college_table("ncaa_pass_rush", player_name, [
            "season", "team_name", "position", "player_game_count",
            "sacks", "hits",
        ]),
        "coverage": _college_table("ncaa_coverage", player_name, [
            "season", "team_name", "position", "player_game_count",
            "interceptions", "touchdowns",
        ]),
        "blocking": blocking,
    }
    pff = {key: value for key, value in pff.items() if value}

    if not cfbd and not ppa and not pff:
        return None

    return {
        "source": "local college datasets",
        "sources": [
            "data/external/college/player_season_stats.csv",
            "data/external/college/player_ppa_season.csv",
            "data/pff/ncaa_*_summary.csv",
        ],
        "coverage_note": "Local college coverage is strongest for recent players: CFBD player season stats 2004-2024, college PPA 2013-2024, and PFF NCAA summaries 2010-2024. Older players or missing-source players may not have rows.",
        "player_name": player_name,
        "college": nan_to_none(college_name),
        "cfbd_seasons": cfbd,
        "ppa": ppa,
        "pff": pff,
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
        "has_rosters", "has_rosters_weekly", "has_master_v5", "has_draft_picks",
        "has_rookie_projection", "has_offense_model_2024",
        "has_defense_model_2024", "has_ol_model_2024",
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


def _internal_grade(player_key: str | None = None, player_name: str | None = None) -> dict | None:
    row = _find_generated_row("internal_grades_v1", player_key, player_name)
    if row is not None:
        return {
            "version": "v1",
            "internal_grade": nan_to_none(row.get("internal_grade_v1")),
            "grade_bucket": nan_to_none(row.get("grade_bucket_v1")),
            "grade_confidence": nan_to_none(row.get("grade_confidence_v1")),
            "latest_graded_season": nan_to_none(row.get("latest_graded_season_v1")),
            "graded_seasons": nan_to_none(row.get("graded_seasons_v1")),
            "latest_season_grade": nan_to_none(row.get("latest_season_grade_v1")),
            "position_group": nan_to_none(row.get("position_group_v1")),
            "missing_inputs": nan_to_none(row.get("missing_grade_inputs_v1")),
        }

    grades = _DATA.get("internal_grades")
    if grades is None or grades.empty:
        return None

    row = _find_generated_row("internal_grades", player_key, player_name)
    if row is None:
        return None

    grade = row_to_dict(row, [
        "internal_grade", "grade_bucket", "grade_confidence",
        "latest_graded_season", "graded_seasons", "latest_season_grade",
        "latest_position_group",
    ])
    grade["version"] = "v0"
    grade["position_group"] = grade.pop("latest_position_group", None)
    return grade


def _availability_risk(player_key: str | None = None, player_name: str | None = None) -> dict | None:
    row = _find_generated_row("availability_risk", player_key, player_name)
    if row is None:
        return None
    return row_to_dict(row, [
        "availability_risk_v0", "availability_score_v0", "avg_games_last3",
        "availability_confidence_v0", "latest_availability_season",
    ])


# ── Player lookup ─────────────────────────────────────────────────────────────
def find_player(name_query: str):
    """
    Fuzzy name search across offense, defense, and OL 2024 rankings.
    Returns (row, source) or (None, None).
    """
    if not name_query or not name_query.strip():
        return None, None

    off = _DATA.get("off")
    dfd = _DATA.get("def")
    ol  = _DATA.get("ol")
    if off is None or dfd is None or ol is None:
        return None, None

    off_names = off["player_name"].fillna("").str.lower().tolist()
    def_names = dfd["player"].fillna("").str.lower().tolist()
    ol_names  = ol["player_name"].fillna("").str.lower().tolist()
    q = name_query.lower().strip()

    exact_off = off[off["player_name"].fillna("").str.lower() == q]
    if not exact_off.empty:
        return exact_off.iloc[0], "offense"
    exact_def = dfd[dfd["player"].fillna("").str.lower() == q]
    if not exact_def.empty:
        return exact_def.iloc[0], "defense"
    exact_ol = ol[ol["player_name"].fillna("").str.lower() == q]
    if not exact_ol.empty:
        return exact_ol.iloc[0], "ol"

    all_names = off_names + def_names + ol_names
    sources   = (
        ["offense"] * len(off_names)
        + ["defense"] * len(def_names)
        + ["ol"] * len(ol_names)
    )

    match = process.extractOne(
        q,
        all_names,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=85,
    )
    if not match:
        return None, None

    matched_name, score, idx = match
    source = sources[idx]

    if source == "offense":
        rows = off[off["player_name"].str.lower() == matched_name]
    elif source == "defense":
        rows = dfd[dfd["player"].str.lower() == matched_name]
    else:
        rows = ol[ol["player_name"].str.lower() == matched_name]

    if rows.empty:
        return None, None
    return rows.iloc[0], source


def find_player_model_exact(query: str):
    """Exact lookup across 2024 model tables by stable key, gsis id, or player name."""
    if not query or not query.strip():
        return None, None
    q = query.strip()
    q_gsis = _gsis_from_player_key(q) or q
    variants = _query_variants(q)

    off = _DATA.get("off")
    if off is not None and not off.empty:
        if "player_id" in off.columns:
            rows = off[off["player_id"].astype(str) == str(q_gsis)]
            if not rows.empty:
                return rows.iloc[0], "offense"
        rows = off[off["player_name"].fillna("").astype(str).str.lower().isin(variants)]
        if not rows.empty:
            return rows.iloc[0], "offense"

    dfd = _DATA.get("def")
    if dfd is not None and not dfd.empty:
        if "gsis_id" in dfd.columns:
            rows = dfd[dfd["gsis_id"].astype(str) == str(q_gsis)]
            if not rows.empty:
                return rows.iloc[0], "defense"
        rows = dfd[dfd["player"].fillna("").astype(str).str.lower().isin(variants)]
        if not rows.empty:
            return rows.iloc[0], "defense"

    ol = _DATA.get("ol")
    if ol is not None and not ol.empty:
        if "gsis_id" in ol.columns:
            rows = ol[ol["gsis_id"].astype(str) == str(q_gsis)]
            if not rows.empty:
                return rows.iloc[0], "ol"
        rows = ol[ol["player_name"].fillna("").astype(str).str.lower().isin(variants)]
        if not rows.empty:
            return rows.iloc[0], "ol"

    return None, None


def resolve_team(team_input: str) -> Optional[str]:
    """Resolve any team name/abbr/nickname to a canonical abbreviation."""
    if not team_input or not team_input.strip():
        return None
    gaps = _DATA.get("gaps")
    if gaps is None:
        return None
    t = team_input.strip().upper()
    valid = set(gaps["team_abbr"].str.upper())
    if t in valid:
        return t
    alias = TEAM_ALIASES.get(team_input.lower().strip())
    if alias and alias.upper() in valid:
        return alias.upper()
    match = process.extractOne(t, list(valid), scorer=fuzz.ratio, score_cutoff=60)
    return match[0] if match else None


def _resolve_preview_team(team_input: str) -> Optional[str]:
    preview = _DATA.get("players_preview_2026")
    if preview is None or preview.empty or "preview_team" not in preview.columns:
        return resolve_team(team_input)
    t = team_input.strip().upper()
    valid = set(preview["preview_team"].dropna().astype(str).str.upper())
    if t in valid:
        return t
    alias = TEAM_ALIASES.get(team_input.lower().strip())
    if alias and alias.upper() in valid:
        return alias.upper()
    match = process.extractOne(t, list(valid), scorer=fuzz.ratio, score_cutoff=60)
    return match[0] if match else resolve_team(team_input)


# ── PFF advanced data builders ────────────────────────────────────────────────
def _build_pff_advanced(gsis_id, pos: str, source: str) -> dict:
    """Build position-specific PFF advanced metrics dict."""
    result = {}

    if source == "offense" and pos == "QB":
        r = _lookup_advanced("pressure", gsis_id)
        if r is not None:
            result["pressure_grades_pass"] = nan_to_none(r.get("pressure_grades_pass"))
            result["no_pressure_grades_pass"] = nan_to_none(r.get("no_pressure_grades_pass"))
            result["blitz_grades_pass"] = nan_to_none(r.get("blitz_grades_pass"))
            result["pressure_completion_pct"] = nan_to_none(r.get("pressure_completion_percent"))
            result["no_pressure_completion_pct"] = nan_to_none(r.get("no_pressure_completion_percent"))
            result["pressure_btt_rate"] = nan_to_none(r.get("pressure_btt_rate"))
            result["pressure_twp_rate"] = nan_to_none(r.get("pressure_twp_rate"))
            result["pressure_dropbacks"] = nan_to_none(r.get("pressure_dropbacks"))
            result["no_pressure_dropbacks"] = nan_to_none(r.get("no_pressure_dropbacks"))

    elif source == "offense" and pos in {"WR", "TE", "RB"}:
        r = _lookup_advanced("recv_adv", gsis_id)
        if r is not None:
            result["yprr"] = nan_to_none(r.get("yprr"))
            result["grades_pass_route"] = nan_to_none(r.get("grades_pass_route"))
            result["yards_after_catch_per_reception"] = nan_to_none(r.get("yards_after_catch_per_reception"))
            result["contested_catch_rate"] = nan_to_none(r.get("contested_catch_rate"))
            result["targeted_qb_rating"] = nan_to_none(r.get("targeted_qb_rating"))
            result["targets"] = nan_to_none(r.get("targets"))
            result["routes"] = nan_to_none(r.get("routes"))
            result["avg_depth_of_target"] = nan_to_none(r.get("avg_depth_of_target"))
            result["drop_rate"] = nan_to_none(r.get("drop_rate"))

    elif source == "defense" and pos in {"DL", "LB", "DB"}:
        r = _lookup_advanced("prush", gsis_id)
        if r is not None:
            result["pass_rush_win_rate"] = nan_to_none(r.get("pass_rush_win_rate"))
            result["true_pass_set_win_rate"] = nan_to_none(r.get("true_pass_set_pass_rush_win_rate"))
            result["prp"] = nan_to_none(r.get("prp"))
            result["sacks"] = nan_to_none(r.get("sacks"))
            result["total_pressures"] = nan_to_none(r.get("total_pressures"))
            result["hurries"] = nan_to_none(r.get("hurries"))
            result["hits"] = nan_to_none(r.get("hits"))
            result["snap_counts_pass_rush"] = nan_to_none(r.get("snap_counts_pass_rush"))
            result["grades_pass_rush_defense"] = nan_to_none(r.get("grades_pass_rush_defense"))

    return result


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


def _indexed_player_report(indexed: pd.Series) -> dict:
    seasons = _player_seasons(indexed["player_key"])
    gsis_id = _gsis_from_player_key(indexed.get("player_key"))
    preview_details = _preview_details_for_player(indexed.get("player_key"), indexed.get("player_name"))
    years_exp = None
    first_season = nan_to_none(indexed.get("first_season"))
    last_season = nan_to_none(indexed.get("last_season"))
    if first_season is not None and last_season is not None:
        years_exp = int(last_season) - int(first_season) + 1
    return {
        "player_key":   nan_to_none(indexed.get("player_key")),
        "player_name":  nan_to_none(indexed.get("player_name")),
        "team":         nan_to_none(indexed.get("latest_team")),
        "position":     nan_to_none(indexed.get("position")) or (preview_details or {}).get("position"),
        "source":       "player_index",
        "season":       last_season,
        "internal_grade": _internal_grade(
            player_key=indexed.get("player_key"),
            player_name=indexed.get("player_name"),
        ),
        "availability_risk": _availability_risk(
            player_key=indexed.get("player_key"),
            player_name=indexed.get("player_name"),
        ),
        "contract_value": {
            "cap_hit_m":       None,
            "predicted_cap_m": None,
            "surplus_m":       None,
            "confidence_tier": "Historical / index only",
            "snap_cred":       None,
            "total_snaps":     None,
            "years_exp":       years_exp,
        },
        "performance":         {},
        "pff_advanced":        {},
        "ngs_tracking":        {},
        "ol_blocking":         {},
        "scheme_fit":          {},
        "recruiting":          {},
        "college":             {},
        "injury_risk":         {},
        "contract_structure":  {},
        "current_contract":     _current_contract(gsis_id, indexed.get("player_name")),
        "rookie_projection":   None,
        "data_coverage":       _data_coverage(indexed),
        "seasons":             seasons,
        "career_stats":         _career_stats(gsis_id),
        "return_stats":         _return_stats(gsis_id, indexed.get("player_name")),
        "college_stats":        _college_stats(indexed.get("player_name"), indexed.get("college")),
        "preview_details":      preview_details,
    }


@app.get("/player/{name}")
def player_report(name: str):
    """
    Full player intelligence report. Fuzzy name match — partial names work.
    Covers offense, defense, and OL. Returns all available model outputs.
    """
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail="Player name cannot be empty")

    row, source = find_player_model_exact(name)
    if row is None:
        indexed_exact = find_player_index_exact(name)
        if indexed_exact is not None:
            return _indexed_player_report(indexed_exact)
        prospect_exact = find_draft_prospect_exact(name)
        if prospect_exact is not None:
            prospect_key = _prospect_key(prospect_exact)
            if name.strip() != prospect_key:
                return player_report(prospect_key)
        preview_exact = find_preview_player_exact(name)
        if preview_exact is not None:
            preview_key = str(preview_exact.get("player_key"))
            if name.strip() != preview_key:
                return player_report(preview_key)
        row, source = find_player(name)
    if row is None:
        prospect = find_draft_prospect_exact(name)
        if prospect is not None:
            return {
                "player_key": _prospect_key(prospect),
                "player_name": nan_to_none(prospect.get("player_name")),
                "team": nan_to_none(prospect.get("team")),
                "position": nan_to_none(prospect.get("position")),
                "source": "draft_prospect",
                "season": 2026,
                "internal_grade": None,
                "availability_risk": None,
                "contract_value": {
                    "cap_hit_m": None,
                    "predicted_cap_m": None,
                    "surplus_m": None,
                    "confidence_tier": "Draft prospect",
                    "snap_cred": None,
                    "total_snaps": None,
                    "years_exp": None,
                },
                "performance": {},
                "pff_advanced": {},
                "ngs_tracking": {},
                "ol_blocking": {},
                "scheme_fit": {},
                "recruiting": {},
                "college": {"college": nan_to_none(prospect.get("college"))} if prospect.get("college") else {},
                "injury_risk": {},
                "contract_structure": {},
                "rookie_projection": None,
                "data_coverage": {},
                "seasons": [],
                "prospect_details": _prospect_details(prospect),
                "college_stats": _college_stats(prospect.get("player_name"), prospect.get("college")),
            }

        preview_exact = find_preview_player_exact(name)
        if preview_exact is not None:
            return {
                "player_key": nan_to_none(preview_exact.get("player_key")),
                "player_name": nan_to_none(preview_exact.get("player_name")),
                "team": nan_to_none(preview_exact.get("preview_team") or preview_exact.get("team")),
                "position": nan_to_none(preview_exact.get("position")),
                "source": "preview_2026",
                "season": 2026,
                "internal_grade": None,
                "availability_risk": None,
                "contract_value": {
                    "cap_hit_m": None,
                    "predicted_cap_m": None,
                    "surplus_m": None,
                    "confidence_tier": "Preview only",
                    "snap_cred": None,
                    "total_snaps": None,
                    "years_exp": None,
                },
                "performance": {},
                "pff_advanced": {},
                "ngs_tracking": {},
                "ol_blocking": {},
                "scheme_fit": {},
                "recruiting": {},
                "college": {"college": nan_to_none(preview_exact.get("college"))} if preview_exact.get("college") else {},
                "injury_risk": {},
                "contract_structure": {},
                "rookie_projection": None,
                "data_coverage": {},
                "seasons": [],
                "preview_details": _preview_details(preview_exact),
                "college_stats": _college_stats(preview_exact.get("player_name"), preview_exact.get("college")),
            }

        indexed = find_player_index(name)
        if indexed is None:
            preview = find_preview_player(name)
            if preview is None:
                prospect = find_draft_prospect(name)
                if prospect is None:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Player not found: '{name}'. Try a partial name or check spelling.",
                    )
                return {
                    "player_key": _prospect_key(prospect),
                    "player_name": nan_to_none(prospect.get("player_name")),
                    "team": nan_to_none(prospect.get("team")),
                    "position": nan_to_none(prospect.get("position")),
                    "source": "draft_prospect",
                    "season": 2026,
                    "internal_grade": None,
                    "availability_risk": None,
                    "contract_value": {
                        "cap_hit_m": None,
                        "predicted_cap_m": None,
                        "surplus_m": None,
                        "confidence_tier": "Draft prospect",
                        "snap_cred": None,
                        "total_snaps": None,
                        "years_exp": None,
                    },
                    "performance": {},
                    "pff_advanced": {},
                    "ngs_tracking": {},
                    "ol_blocking": {},
                    "scheme_fit": {},
                    "recruiting": {},
                    "college": {"college": nan_to_none(prospect.get("college"))} if prospect.get("college") else {},
                    "injury_risk": {},
                    "contract_structure": {},
                    "rookie_projection": None,
                    "data_coverage": {},
                    "seasons": [],
                    "prospect_details": _prospect_details(prospect),
                    "college_stats": _college_stats(prospect.get("player_name"), prospect.get("college")),
                }
            return {
                "player_key": nan_to_none(preview.get("player_key")),
                "player_name": nan_to_none(preview.get("player_name")),
                "team": nan_to_none(preview.get("preview_team") or preview.get("team")),
                "position": nan_to_none(preview.get("position")),
                "source": "preview_2026",
                "season": 2026,
                "internal_grade": None,
                "availability_risk": None,
                "contract_value": {
                    "cap_hit_m": None,
                    "predicted_cap_m": None,
                    "surplus_m": None,
                    "confidence_tier": "Preview only",
                    "snap_cred": None,
                    "total_snaps": None,
                    "years_exp": None,
                },
                "performance": {},
                "pff_advanced": {},
                "ngs_tracking": {},
                "ol_blocking": {},
                "scheme_fit": {},
                "recruiting": {},
                "college": {"college": nan_to_none(preview.get("college"))} if preview.get("college") else {},
                "injury_risk": {},
                "contract_structure": {},
                "rookie_projection": None,
                "data_coverage": {},
                "seasons": [],
                "preview_details": _preview_details(preview),
                "college_stats": _college_stats(preview.get("player_name"), preview.get("college")),
            }
        return _indexed_player_report(indexed)

    # Core fields by source
    if source == "offense":
        gsis_id      = row["player_id"]
        player_name  = row["player_name"]
        pos          = row["pos_model"]
        grade        = nan_to_none(row.get("pff_off_grades_offense"))
        surplus      = nan_to_none(row["surplus_m"])
        cap_hit      = nan_to_none(row["cap_hit_m"])
        predicted    = nan_to_none(row["predicted_cap_m"])
        cred_tier    = row["cred_tier"]
        years_exp    = nan_to_none(row.get("years_exp"))
        snap_cred    = nan_to_none(row.get("snap_cred"))
        total_snaps  = nan_to_none(row.get("total_snaps"))
        aging = {
            "projected_grade":       nan_to_none(row.get("projected_grade")),
            "years_from_peak":       nan_to_none(row.get("years_from_peak")),
            "is_decline_phase":      nan_to_none(row.get("is_decline_phase")),
            "expected_delta_next_yr": nan_to_none(row.get("expected_delta_next_yr")),
        }
    elif source == "ol":
        gsis_id      = row["gsis_id"]
        player_name  = row["player_name"]
        pos          = row["position"]
        grade        = nan_to_none(row.get("grades_pass_block"))
        surplus      = nan_to_none(row["surplus_m"])
        cap_hit      = nan_to_none(row["cap_hit_m"])
        predicted    = nan_to_none(row["predicted_cap_m"])
        cred_tier    = row["cred_tier"]
        years_exp    = None
        snap_cred    = nan_to_none(row.get("snap_cred"))
        total_snaps  = nan_to_none(row.get("total_snaps"))
        aging = {}
    else:  # defense
        gsis_id      = row["gsis_id"]
        player_name  = row["player"]
        pos          = row["pos_model"]
        grade        = nan_to_none(row.get("perf_grade"))
        surplus      = nan_to_none(row["surplus_m"])
        cap_hit      = nan_to_none(row["cap_hit_m"])
        predicted    = nan_to_none(row["predicted_cap_m"])
        cred_tier    = row["cred_tier"]
        years_exp    = nan_to_none(row.get("years_exp"))
        snap_cred    = nan_to_none(row.get("snap_cred"))
        total_snaps  = None
        aging = {"age": nan_to_none(row.get("age"))}

    team = nan_to_none(row.get("current_team"))

    # Scheme fit
    scheme_fit = {}
    if source == "offense":
        sf_df  = _DATA.get("off_sf")
        sf_row = sf_df[sf_df["player_id"] == gsis_id] if sf_df is not None else pd.DataFrame()
    elif source == "ol":
        sf_row = pd.DataFrame()
        sf_df  = None
    else:
        sf_df  = _DATA.get("def_sf")
        sf_id  = "gsis_id" if (sf_df is not None and "gsis_id" in sf_df.columns) else "player"
        sf_row = sf_df[sf_df[sf_id] == gsis_id] if sf_df is not None else pd.DataFrame()

    if sf_df is not None and not sf_row.empty:
        for c in [col for col in sf_df.columns if col.startswith("fit_")]:
            scheme_name = c.replace("fit_", "").replace("_", " ")
            scheme_fit[scheme_name] = nan_to_none(sf_row.iloc[0][c])

    # Recruiting
    rec_df  = _DATA.get("rec", pd.DataFrame())
    rec_row = rec_df[rec_df["gsis_id"] == gsis_id] if not rec_df.empty else pd.DataFrame()
    recruiting = row_to_dict(
        rec_row.iloc[0],
        ["recruiting_stars", "recruiting_rating", "recruiting_ranking", "recruit_year"],
    ) if not rec_row.empty else {}

    # College
    col_df  = _DATA.get("college", pd.DataFrame())
    col_row = col_df[col_df["gsis_id"] == gsis_id] if not col_df.empty else pd.DataFrame()
    college = row_to_dict(
        col_row.iloc[0],
        ["preDraftGrade", "college_ppa_avg", "college_ppa_best", "draft_year"],
    ) if not col_row.empty else {}

    # Injury
    inj_df  = _DATA.get("inj", pd.DataFrame())
    inj_row = inj_df[inj_df["gsis_id"] == gsis_id] if not inj_df.empty else pd.DataFrame()
    if not inj_row.empty:
        injury = row_to_dict(
            inj_row.iloc[-1], ["games_missed_avg", "inj_report_rate_prior"]
        )
    elif source == "defense":
        injury = {"games_missed_avg": nan_to_none(row.get("games_missed_avg"))}
    else:
        injury = {}

    # Contract structure
    cont_df  = _DATA.get("contract", pd.DataFrame())
    cont_row = (
        cont_df[(cont_df["gsis_id"] == gsis_id) & (cont_df["season"] == 2024)]
        if not cont_df.empty else pd.DataFrame()
    )
    if source == "defense":
        contract = {"guaranteed_pct": nan_to_none(row.get("guaranteed_pct"))}
    elif not cont_row.empty:
        contract = {"guaranteed_pct": nan_to_none(cont_row.iloc[0].get("guaranteed_pct"))}
    else:
        contract = {}

    # NGS tracking
    ngs_df  = _DATA.get("ngs", pd.DataFrame())
    ngs_row = (
        ngs_df[(ngs_df["gsis_id"] == gsis_id) & (ngs_df["season"] == 2024)]
        if not ngs_df.empty else pd.DataFrame()
    )
    ngs_data = {}
    if not ngs_row.empty:
        r   = ngs_row.iloc[0]
        src = safe_get(r, "ngs_source", "")
        if src == "passing":
            ngs_data = {
                "source":                  "passing",
                "attempts":                nan_to_none(r.get("ngs_attempts")),
                "cpae":                    nan_to_none(r.get("ngs_cpae")),
                "aggressiveness":          nan_to_none(r.get("ngs_aggressiveness")),
                "avg_intended_air_yards":  nan_to_none(r.get("ngs_avg_air_yards")),
            }
        elif src == "receiving":
            ngs_data = {
                "source":               "receiving",
                "targets":              nan_to_none(r.get("ngs_targets")),
                "avg_separation":       nan_to_none(r.get("ngs_avg_separation")),
                "yac_above_expectation": nan_to_none(r.get("ngs_yac_above_exp")),
                "catch_pct":            nan_to_none(r.get("ngs_catch_pct")),
            }
        elif src == "rushing":
            ngs_data = {
                "source":        "rushing",
                "rush_attempts": nan_to_none(r.get("ngs_rush_attempts")),
                "ryoe_per_att":  nan_to_none(r.get("ngs_ryoe_per_att")),
                "efficiency":    nan_to_none(r.get("ngs_efficiency")),
            }

    # OL blocking detail
    ol_blocking = {}
    if source == "ol":
        ol_blocking = row_to_dict(row, [
            "grades_pass_block", "grades_run_block", "pbe",
            "pressures_allowed", "sacks_allowed", "total_snaps",
        ])

    # PFF advanced (position-specific)
    pff_advanced = _build_pff_advanced(gsis_id, pos, source)
    indexed_player = find_player_index(f"gsis:{gsis_id}")
    if indexed_player is None:
        indexed_player = find_player_index(player_name)

    # Rookie projection
    rk_df   = _DATA.get("rookie", pd.DataFrame())
    rk_row  = rk_df[rk_df["gsis_id"] == gsis_id] if not rk_df.empty else pd.DataFrame()
    rookie_projection = None
    if not rk_row.empty:
        rk = rk_row.iloc[0]
        proj_grade = nan_to_none(rk.get("projected_yr1_3_grade"))
        pct = None
        if proj_grade is not None and not rk_df.empty:
            pos_proj = rk_df[rk_df["pos_model"] == pos]["projected_yr1_3_grade"].dropna()
            if not pos_proj.empty:
                pct = round(float((pos_proj < proj_grade).mean() * 100), 1)
        rookie_projection = {
            "projected_yr1_3_grade": proj_grade,
            "draft_round":           nan_to_none(rk.get("draft_round")),
            "draft_pick":            nan_to_none(rk.get("draft_pick")),
            "position_percentile":   pct,
        }

    return {
        "player_key":  nan_to_none(indexed_player.get("player_key")) if indexed_player is not None else None,
        "player_name": player_name,
        "team":        team,
        "position":    pos,
        "source":      source,
        "season":      2024,
        "internal_grade": _internal_grade(
            player_key=indexed_player.get("player_key") if indexed_player is not None else None,
            player_name=player_name,
        ),
        "availability_risk": _availability_risk(
            player_key=indexed_player.get("player_key") if indexed_player is not None else None,
            player_name=player_name,
        ),
        "contract_value": {
            "cap_hit_m":      cap_hit,
            "predicted_cap_m": predicted,
            "surplus_m":      surplus,
            "confidence_tier": cred_tier,
            "snap_cred":      snap_cred,
            "total_snaps":    total_snaps,
            "years_exp":      years_exp,
            "model_season":   2024,
            "note":           "Model value is based on the 2024 surplus model; current contract terms are shown separately when loaded.",
        },
        "performance": {
            "pff_grade": grade,
            **aging,
        },
        "pff_advanced":      pff_advanced,
        "ngs_tracking":      ngs_data,
        "ol_blocking":       ol_blocking,
        "scheme_fit":        scheme_fit,
        "recruiting":        recruiting,
        "college":           college,
        "injury_risk":       injury,
        "contract_structure": contract,
        "current_contract":   _current_contract(gsis_id, player_name),
        "seasons":            _player_seasons(indexed_player.get("player_key")) if indexed_player is not None else [],
        "career_stats":       _career_stats(gsis_id),
        "return_stats":       _return_stats(gsis_id, player_name),
        "college_stats":      _college_stats(
            player_name,
            indexed_player.get("college") if indexed_player is not None else None,
        ),
        "rookie_projection": rookie_projection,
        "preview_details": _preview_details_for_player(
            indexed_player.get("player_key") if indexed_player is not None else None,
            player_name,
        ),
    }


@app.get("/team/{team_abbr}")
def team_audit(team_abbr: str, season: int = Query(2026, description="2026 preview or 2024 model")):
    """
    Team roster audit vs championship template.
    Accepts abbreviation, city name, or nickname (fuzzy matched).
    """
    if not team_abbr or not team_abbr.strip():
        raise HTTPException(status_code=400, detail="Team name cannot be empty")

    if int(season) == 2026:
        team = _resolve_preview_team(team_abbr)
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
        model = _DATA.get("team_strength_2026")
        schedule_context = _DATA.get("team_schedule_context_2026")
        model_row = pd.DataFrame()
        if model is not None and not model.empty:
            model_row = model[model["team"].astype(str).str.upper() == team]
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
            "source": "team_strength_2026_v1" if not model_row.empty else "players_preview_2026",
            "warning": "2026 preview roster/depth/rookie context. Team strength v1 is a model score, not a win-total or Super Bowl probability.",
            "preview_strength_score": score,
            "team_strength_2026_v1": nan_to_none(model_row.iloc[0].get("team_strength_2026_v1")) if not model_row.empty else None,
            "league_rank": nan_to_none(model_row.iloc[0].get("rank")) if not model_row.empty else None,
            "league_total": int(len(model)) if model is not None and not model.empty else None,
            "model_components": row_to_dict(model_row.iloc[0], [
                "raw_strength_2026_v1", "qb_score", "skill_score", "ol_score",
                "dl_score", "lb_score", "db_score", "st_score",
                "top30_depth_score", "confidence_penalty", "validation_rate",
            ]) if not model_row.empty else {},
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

    team = resolve_team(team_abbr)
    if not team:
        raise HTTPException(
            status_code=404,
            detail=f"Team not found: '{team_abbr}'. Try abbreviation (PHI, KC) or city/nickname.",
        )

    gaps_df = _DATA.get("gaps")
    if gaps_df is None:
        raise HTTPException(status_code=503, detail="Team gap data not loaded")

    row_df = gaps_df[gaps_df["team_abbr"] == team]
    if row_df.empty:
        raise HTTPException(status_code=404, detail=f"No data for team: {team}")
    row = row_df.iloc[0]

    # Unit gaps vs championship template
    unit_gaps = {}
    for unit, champ_val in CHAMP_TEMPLATE.items():
        unit_gaps[unit] = {
            "grade":              nan_to_none(row.get(unit)),
            "championship_avg":   champ_val,
            "gap":                nan_to_none(row.get(f"gap_{unit}")),
        }

    # Top surplus players on roster
    off_df = _DATA.get("off", pd.DataFrame())
    dfd_df = _DATA.get("def", pd.DataFrame())
    team_off = off_df[off_df["current_team"] == team] if not off_df.empty else pd.DataFrame()
    team_def = dfd_df[dfd_df["current_team"] == team] if not dfd_df.empty else pd.DataFrame()

    top_offense = []
    if not team_off.empty:
        for _, r in team_off.nlargest(10, "surplus_m").iterrows():
            top_offense.append({
                "player_key": f"gsis:{r.get('player_id')}" if pd.notna(r.get("player_id")) else None,
                "player_name": r["player_name"],
                "position":    r["pos_model"],
                "pff_grade":   nan_to_none(r.get("pff_off_grades_offense")),
                "cap_hit_m":   nan_to_none(r["cap_hit_m"]),
                "surplus_m":   nan_to_none(r["surplus_m"]),
                "confidence":  r["cred_tier"],
            })

    top_defense = []
    if not team_def.empty:
        for _, r in team_def.nlargest(10, "surplus_m").iterrows():
            top_defense.append({
                "player_key": f"gsis:{r.get('gsis_id')}" if pd.notna(r.get("gsis_id")) else None,
                "player_name": r.get("player", str(r.get("gsis_id", "?"))),
                "position":    r["pos_model"],
                "pff_grade":   nan_to_none(r.get("perf_grade")),
                "cap_hit_m":   nan_to_none(r["cap_hit_m"]),
                "surplus_m":   nan_to_none(r["surplus_m"]),
                "confidence":  r["cred_tier"],
            })

    # League rank
    ranked    = gaps_df[gaps_df["season"] == 2024].sort_values(
        "total_deficit", ascending=False
    ).reset_index(drop=True)
    ranked["rank"] = ranked.index + 1
    team_rank_row  = ranked[ranked["team_abbr"] == team]
    league_rank    = int(team_rank_row["rank"].values[0]) if not team_rank_row.empty else None

    return {
        "team":           team,
        "season":         2024,
        "total_gap_score": nan_to_none(row["total_deficit"]),
        "league_rank":    league_rank,
        "league_total":   len(ranked),
        "unit_gaps":      unit_gaps,
        "top_surplus_players": {
            "offense": top_offense,
            "defense": top_defense,
        },
    }


@app.get("/rankings")
def rankings(
    position:       Optional[str] = Query(None, description="QB, WR, RB, TE, DL, LB, DB, G, T, C"),
    side:           Optional[str] = Query(None, description="offense, defense, or ol"),
    team:           Optional[str] = Query(None, description="Team abbreviation (e.g. SF, KC)"),
    min_confidence: Optional[str] = Query(None, description="high, medium, or low"),
    season:         int           = Query(2024),
    limit:          int           = Query(50, le=500, ge=1),
):
    """Ranked player list. Filterable by position, team, side, and confidence."""
    # Validate inputs
    pos_upper = position.upper() if position else None
    if pos_upper and pos_upper not in VALID_POSITIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid position '{position}'. Valid: {sorted(VALID_POSITIONS)}",
        )
    side_lower = side.lower() if side else None
    if side_lower and side_lower not in VALID_SIDES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid side '{side}'. Valid: offense, defense, ol",
        )
    conf_lower = min_confidence.lower() if min_confidence else None
    if conf_lower and conf_lower not in VALID_CONFIDENCE:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid confidence '{min_confidence}'. Valid: high, medium, low",
        )

    include_offense = (side_lower not in {"defense", "ol"}) and (
        pos_upper is None or pos_upper in OFFENSE_POSITIONS
    )
    include_defense = (side_lower not in {"offense", "ol"}) and (
        pos_upper is None or pos_upper in DEFENSE_POSITIONS
    )
    include_ol = (side_lower not in {"offense", "defense"}) and (
        pos_upper is None or pos_upper in OL_POSITIONS
    )

    def apply_filters(df, pos_col, team_col, cred_col):
        if pos_upper:
            df = df[df[pos_col] == pos_upper]
        if team:
            df = df[df[team_col] == team.upper()]
        if conf_lower == "high":
            df = df[df[cred_col].str.startswith("High", na=False)]
        elif conf_lower == "medium":
            df = df[df[cred_col].str.startswith("High", na=False) | df[cred_col].str.startswith("Med", na=False)]
        return df

    rows = []

    if include_offense:
        off = apply_filters(
            _DATA.get("off", pd.DataFrame()).copy(),
            "pos_model", "current_team", "cred_tier",
        )
        for _, r in off.iterrows():
            rows.append({
                "player_key": f"gsis:{r.get('player_id')}" if pd.notna(r.get("player_id")) else None,
                "player_name": r["player_name"],
                "position":    r["pos_model"],
                "team":        nan_to_none(r.get("current_team")),
                "side":        "offense",
                "pff_grade":   nan_to_none(r.get("pff_off_grades_offense")),
                "cap_hit_m":   nan_to_none(r["cap_hit_m"]),
                "surplus_m":   nan_to_none(r["surplus_m"]),
                "confidence":  r["cred_tier"],
                "years_exp":   nan_to_none(r.get("years_exp")),
            })

    if include_defense:
        dfd = apply_filters(
            _DATA.get("def", pd.DataFrame()).copy(),
            "pos_model", "current_team", "cred_tier",
        )
        for _, r in dfd.iterrows():
            rows.append({
                "player_key": f"gsis:{r.get('gsis_id')}" if pd.notna(r.get("gsis_id")) else None,
                "player_name": r.get("player", str(r.get("gsis_id", "?"))),
                "position":    r["pos_model"],
                "team":        nan_to_none(r.get("current_team")),
                "side":        "defense",
                "pff_grade":   nan_to_none(r.get("perf_grade")),
                "cap_hit_m":   nan_to_none(r["cap_hit_m"]),
                "surplus_m":   nan_to_none(r["surplus_m"]),
                "confidence":  r["cred_tier"],
                "years_exp":   nan_to_none(r.get("years_exp")),
            })

    if include_ol:
        ol = apply_filters(
            _DATA.get("ol", pd.DataFrame()).copy(),
            "position", "current_team", "cred_tier",
        )
        for _, r in ol.iterrows():
            rows.append({
                "player_key": f"gsis:{r.get('gsis_id')}" if pd.notna(r.get("gsis_id")) else None,
                "player_name": r["player_name"],
                "position":    r["position"],
                "team":        nan_to_none(r.get("current_team")),
                "side":        "ol",
                "pff_grade":   nan_to_none(r.get("grades_pass_block")),
                "cap_hit_m":   nan_to_none(r["cap_hit_m"]),
                "surplus_m":   nan_to_none(r["surplus_m"]),
                "confidence":  r["cred_tier"],
                "years_exp":   None,
            })

    rows.sort(key=lambda x: (x["surplus_m"] or -999), reverse=True)
    return {
        "count":   len(rows[:limit]),
        "filters": {
            "position": position, "side": side,
            "team": team, "min_confidence": min_confidence,
        },
        "players": rows[:limit],
    }


@app.get("/internal-rankings")
def internal_rankings(
    position: Optional[str] = Query(None, description="QB, WR, RB, TE, DL, LB, DB, G, T, C"),
    team: Optional[str] = Query(None, description="Team abbreviation"),
    current_only: bool = Query(True),
    limit: int = Query(100, le=500, ge=1),
):
    """Internal position-aware player grades v1."""
    grades = _DATA.get("internal_grades_v1")
    if grades is None or grades.empty:
        return {"count": 0, "players": []}

    df = grades.copy()
    if current_only and "is_current_local" in df.columns:
        df = df[df["is_current_local"].fillna(False)]
    if position:
        df = df[df["position"].fillna("").astype(str).str.upper() == position.upper()]
    if team:
        df = df[df["latest_team"].fillna("").astype(str).str.upper() == team.upper()]

    df = df.sort_values("internal_grade_v1", ascending=False).head(limit)
    players = []
    for _, row in df.iterrows():
        players.append({
            "player_key": nan_to_none(row.get("player_key")),
            "player_name": nan_to_none(row.get("player_name")),
            "position": nan_to_none(row.get("position")),
            "team": nan_to_none(row.get("latest_team")),
            "internal_grade": nan_to_none(row.get("internal_grade_v1")),
            "grade_bucket": nan_to_none(row.get("grade_bucket_v1")),
            "grade_confidence": nan_to_none(row.get("grade_confidence_v1")),
            "position_group": nan_to_none(row.get("position_group_v1")),
            "latest_graded_season": nan_to_none(row.get("latest_graded_season_v1")),
        })
    return {"count": len(players), "players": players}


@app.get("/team-strength")
def team_strength(limit: int = Query(32, le=32, ge=1)):
    """Early team strength v0 from local internal grades."""
    teams = _DATA.get("team_strength")
    if teams is None or teams.empty:
        return {"count": 0, "teams": []}
    rows = teams.sort_values("rank").head(limit)
    cols = [
        "rank", "team", "team_strength_v0", "qb_grade", "offense_grade",
        "defense_grade", "ol_grade", "top30_depth_grade",
        "avg_availability_risk", "graded_players",
    ]
    return {
        "count": len(rows),
        "teams": [{c: nan_to_none(row.get(c)) for c in cols} for _, row in rows.iterrows()],
        "warning": "v0 local-only ranking. Does not yet include live injuries, true 2026 rosters, or coaching changes.",
    }


@app.get("/rookies")
def rookies(
    position:   Optional[str] = Query(None, description="Filter by position"),
    draft_year: Optional[int] = Query(2026, description="Filter by draft year"),
    mode:       Optional[str] = Query(None, description="Use mode=historical for all modeled historical draft classes"),
    limit:      int           = Query(500, le=500, ge=1),
):
    """Draft class / rookie view. 2026 is prospects; 2025 is current rookies."""
    rk = _DATA.get("rookie", pd.DataFrame())
    historical_years = []
    if not rk.empty and "draft_year" in rk.columns:
        historical_years = sorted(
            pd.to_numeric(rk["draft_year"], errors="coerce").dropna().astype(int).unique().tolist(),
            reverse=True,
        )

    use_historical_all = (mode or "").lower() == "historical" or draft_year == 0
    selected_year = 2026 if draft_year is None else int(draft_year)
    if selected_year == 2026 and not use_historical_all:
        candidates = _DATA.get("draft_class_2026", pd.DataFrame())
        if candidates.empty:
            return {"count": 0, "source": "draft_class_2026", "available_draft_years": historical_years, "players": []}
        df = candidates.copy()
        projections = _DATA.get("rookie_model_v1_2026", pd.DataFrame())
        if not projections.empty and "player_name" in projections.columns:
            proj = projections.copy()
            proj["_name_norm"] = proj["player_name"].map(normalize_person_name)
            proj["_has_pick"] = proj["draft_pick"].notna() if "draft_pick" in proj.columns else False
            proj["_projection_conf_rank"] = proj.get(
                "projection_confidence_v1",
                pd.Series("low", index=proj.index),
            ).fillna("low").map({"high": 0, "medium": 1, "low": 2}).fillna(2)
            proj = proj.sort_values(
                ["_has_pick", "_projection_conf_rank", "projected_internal_grade_v1"],
                ascending=[False, True, False],
                na_position="last",
            ).drop_duplicates("_name_norm")
            projection_cols = [
                "_name_norm", "projected_internal_grade_v1", "raw_model_internal_grade_v1",
                "draft_capital_prior_v1", "projection_basis_v1",
                "projection_confidence_v1", "available_feature_families_v1",
                "missing_feature_families_v1", "recruiting_stars",
                "recruiting_rating", "recruiting_ranking",
            ]
            df["_name_norm"] = df["player_name"].map(normalize_person_name)
            df = df.merge(
                proj[[c for c in projection_cols if c in proj.columns]],
                on="_name_norm",
                how="left",
            )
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
                "player_key": f"draft:2026:{str(r.get('player_name')).lower().replace(' ', '-')}",
                "player_name": nan_to_none(r.get("player_name")),
                "position": nan_to_none(r.get("position")),
                "team": nan_to_none(r.get("team")),
                "draft_year": 2026,
                "draft_round": nan_to_none(r.get("round")),
                "draft_pick": nan_to_none(r.get("pick")),
                "college": nan_to_none(r.get("college")),
                "preview_status": "draft_class_2026",
                "preview_confidence": "medium",
                "needs_validation": True,
                "pre_draft_grade": None,
                "projected_yr1_3_grade": nan_to_none(r.get("projected_internal_grade_v1")),
                "projected_internal_grade_v1": nan_to_none(r.get("projected_internal_grade_v1")),
                "projection_confidence_v1": nan_to_none(r.get("projection_confidence_v1")),
                "projection_basis_v1": nan_to_none(r.get("projection_basis_v1")),
                "available_feature_families_v1": nan_to_none(r.get("available_feature_families_v1")),
                "missing_feature_families_v1": nan_to_none(r.get("missing_feature_families_v1")),
                "recruiting_stars": nan_to_none(r.get("recruiting_stars")),
                "recruiting_rating": nan_to_none(r.get("recruiting_rating")),
                "recruiting_ranking": nan_to_none(r.get("recruiting_ranking")),
                "forty": nan_to_none(r.get("forty")),
                "height": nan_to_none(r.get("ht")),
                "weight": nan_to_none(r.get("wt")),
            })
        return {
            "count": len(players),
            "source": "draft_class_2026",
            "available_draft_years": historical_years,
            "warning": "2026 draft class/prospect board from local preview files. Team/pick order is candidate/mock context, not final NFL roster truth. Rookie Model v1 projections are shown where local college/combine coverage exists.",
            "players": players,
        }

    preview = _DATA.get("players_preview_2026", pd.DataFrame())
    use_preview = selected_year == 2025
    if use_preview and not preview.empty:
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
                "pre_draft_grade": None,
                "projected_yr1_3_grade": None,
                "recruiting_stars": None,
            })
        return {
            "count": len(players),
            "source": "players_preview_2026",
            "available_draft_years": historical_years,
            "warning": "2026 preview rookies. Projection model scores are not available for this full class yet.",
            "players": players,
        }

    if rk.empty:
        return {"count": 0, "source": "model4_rookie_projections", "available_draft_years": [], "players": []}

    if position:
        pos_upper = position.upper()
        if pos_upper not in OFFENSE_POSITIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid position '{position}'. Rookie data covers: {sorted(OFFENSE_POSITIONS)}",
            )
        rk = rk[rk["pos_model"] == pos_upper]
    if draft_year and not use_historical_all:
        rk = rk[rk["draft_year"] == draft_year]

    rk = rk.sort_values("projected_yr1_3_grade", ascending=False).head(limit)

    players = [
        {
            "player_name":          r.get("player_name"),
            "position":             r.get("pos_model"),
            "team":                 nan_to_none(r.get("current_team")),
            "draft_year":           nan_to_none(r.get("draft_year")),
            "draft_round":          nan_to_none(r.get("draft_round")),
            "draft_pick":           nan_to_none(r.get("draft_pick")),
            "recruiting_stars":     nan_to_none(r.get("recruiting_stars")),
            "pre_draft_grade":      nan_to_none(r.get("preDraftGrade")),
            "projected_yr1_3_grade": nan_to_none(r.get("projected_yr1_3_grade")),
        }
        for _, r in rk.iterrows()
    ]
    return {
        "count": len(players),
        "source": "model4_rookie_projections",
        "available_draft_years": historical_years,
        "warning": "Historical rookie model view. 2025 current rookies and 2026 prospects use separate preview views.",
        "players": players,
    }


@app.get("/teams")
def list_teams(season: int = Query(2026, description="2026 preview or 2024 model")):
    """List teams. 2026 uses preview roster coverage; 2024 uses model gap scores."""
    if int(season) == 2026:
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
        grouped["preview_strength_score"] = (
            grouped["high_confidence"] * 1.0
            + grouped["medium_confidence"] * 0.35
            + grouped["rookies"] * 0.25
            - grouped["needs_validation"] * 0.15
        ).round(1)
        model = _DATA.get("team_strength_2026")
        schedule_context = _DATA.get("team_schedule_context_2026")
        source = "players_preview_2026"
        warning = "Preview roster coverage score, not a win projection. Uses current preview/depth/rookie data only."
        if model is not None and not model.empty:
            model_cols = [
                "team", "rank", "team_strength_2026_v1", "raw_strength_2026_v1",
                "qb_score", "skill_score", "ol_score", "dl_score", "lb_score",
                "db_score", "st_score", "top30_depth_score", "confidence_penalty",
                "validation_rate", "graded_players",
            ]
            grouped = grouped.merge(
                model[[c for c in model_cols if c in model.columns]],
                on="team",
                how="left",
                suffixes=("", "_model"),
            )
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
            grouped = grouped.sort_values(
                ["team_strength_2026_v1", "preview_strength_score"],
                ascending=[False, False],
                na_position="last",
            ).reset_index(drop=True)
            grouped["rank"] = grouped.index + 1
            source = "team_strength_2026_v1"
            warning = "Team strength v1 uses 2026 preview roster/depth/rookie context plus internal grades where matched. It is not yet a win-total or Super Bowl probability model."
        else:
            grouped = grouped.sort_values("preview_strength_score", ascending=False).reset_index(drop=True)
            grouped["rank"] = grouped.index + 1
        return {
            "season": 2026,
            "source": source,
            "warning": warning,
            "teams": [
                {k: nan_to_none(v) for k, v in row.items()}
                for row in grouped.to_dict(orient="records")
            ],
        }

    gaps = _DATA.get("gaps")
    if gaps is None:
        raise HTTPException(status_code=503, detail="Team data not loaded")
    ranked = (
        gaps[gaps["season"] == 2024]
        .sort_values("total_deficit", ascending=False)
        .reset_index(drop=True)
        .assign(rank=lambda df: df.index + 1)
    )
    return {
        "season": 2024,
        "source": "roster_optimizer_team_gaps_2024",
        "teams": [
            {
                "team":           r["team_abbr"],
                "rank":           int(r["rank"]),
                "total_gap_score": nan_to_none(r["total_deficit"]),
            }
            for _, r in ranked.iterrows()
        ]
    }
