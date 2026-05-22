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
        "rookie":   "models/model4_rookie_projections.csv",
        "inj":      "models/injury_features.csv",
        "contract": "models/contract_features.csv",
        "ngs":      "models/ngs_features.csv",
        "pressure": "models/pressure_features.csv",
        "recv_adv": "models/receiving_advanced_features.csv",
        "prush":    "models/pass_rush_features.csv",
    }
    required = {"off", "def", "ol", "gaps"}

    for key, rel_path in files.items():
        full = p(rel_path)
        try:
            _DATA[key] = pd.read_csv(full)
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
    all_names = off_names + def_names + ol_names
    sources   = (
        ["offense"] * len(off_names)
        + ["defense"] * len(def_names)
        + ["ol"] * len(ol_names)
    )

    match = process.extractOne(
        name_query.lower().strip(),
        all_names,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=60,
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


@app.get("/player/{name}")
def player_report(name: str):
    """
    Full player intelligence report. Fuzzy name match — partial names work.
    Covers offense, defense, and OL. Returns all available model outputs.
    """
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail="Player name cannot be empty")

    row, source = find_player(name)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Player not found: '{name}'. Try a partial name or check spelling.",
        )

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
        "player_name": player_name,
        "team":        team,
        "position":    pos,
        "source":      source,
        "season":      2024,
        "contract_value": {
            "cap_hit_m":      cap_hit,
            "predicted_cap_m": predicted,
            "surplus_m":      surplus,
            "confidence_tier": cred_tier,
            "snap_cred":      snap_cred,
            "total_snaps":    total_snaps,
            "years_exp":      years_exp,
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
        "rookie_projection": rookie_projection,
    }


@app.get("/team/{team_abbr}")
def team_audit(team_abbr: str):
    """
    Team roster audit vs championship template.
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


@app.get("/rookies")
def rookies(
    position:   Optional[str] = Query(None, description="QB, WR, RB, TE"),
    draft_year: Optional[int] = Query(None, description="Filter by draft year"),
    limit:      int           = Query(50, le=200, ge=1),
):
    """Rookie / young player projections from Model 4."""
    rk = _DATA.get("rookie", pd.DataFrame())
    if rk.empty:
        return {"count": 0, "players": []}

    if position:
        pos_upper = position.upper()
        if pos_upper not in OFFENSE_POSITIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid position '{position}'. Rookie data covers: {sorted(OFFENSE_POSITIONS)}",
            )
        rk = rk[rk["pos_model"] == pos_upper]
    if draft_year:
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
    return {"count": len(players), "players": players}


@app.get("/teams")
def list_teams():
    """List all 32 teams ranked by gap score (closest to championship template = #1)."""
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
        "teams": [
            {
                "team":           r["team_abbr"],
                "rank":           int(r["rank"]),
                "total_gap_score": nan_to_none(r["total_deficit"]),
            }
            for _, r in ranked.iterrows()
        ]
    }
