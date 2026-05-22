"""
Player Intelligence Report CLI
Usage: python player_report.py "Brock Purdy"
       python player_report.py "Sauce Gardner" --scheme "West Coast"
"""

import argparse
import os
import warnings

import pandas as pd
from rapidfuzz import fuzz, process

warnings.filterwarnings("ignore")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)


def p(path):
    return os.path.join(ROOT, path)


# ── Data loading (lazy, cached) ───────────────────────────────────────────────
_CACHE = {}


def load(key, filepath, **kwargs):
    if key not in _CACHE:
        try:
            _CACHE[key] = pd.read_csv(filepath, **kwargs)
        except FileNotFoundError:
            raise FileNotFoundError(f"Required data file not found: {filepath}")
    return _CACHE[key]


def load_all():
    load("off",      p("models/model1_surplus_rankings_2024.csv"))
    load("off_sf",   p("models/model1_surplus_rankings_with_scheme_fit.csv"))
    load("def",      p("models/model1b_defense_rankings_2024.csv"))
    load("def_sf",   p("models/model1b_defense_rankings_with_scheme_fit.csv"))
    load("ol",       p("models/model1c_ol_rankings_2024.csv"))
    load("age",      p("models/player_age_features.csv"))
    load("rec",      p("models/recruiting_features.csv"))
    load("college",  p("models/college_ppa_features.csv"))
    load("rookie",   p("models/model4_rookie_projections.csv"))
    load("inj",      p("models/injury_features.csv"))
    load("contract", p("models/contract_features.csv"))
    load("ngs",      p("models/ngs_features.csv"))
    load("pressure", p("models/pressure_features.csv"))
    load("recv_adv", p("models/receiving_advanced_features.csv"))
    load("prush",    p("models/pass_rush_features.csv"))


# ── Fuzzy name lookup ─────────────────────────────────────────────────────────
def find_player(name_query):
    """
    Returns (row, source) where source is 'offense', 'defense', or 'ol'.
    Searches offense, defense, and OL 2024 rankings with fuzzy matching.
    """
    if not name_query or not name_query.strip():
        return None, None

    off = _CACHE["off"].copy()
    dfd = _CACHE["def"].copy()
    ol  = _CACHE["ol"].copy()

    off["_name"] = off["player_name"].fillna("").str.lower()
    dfd["_name"] = dfd["player"].fillna("").str.lower()
    ol["_name"]  = ol["player_name"].fillna("").str.lower()

    all_names = (
        list(zip(off["_name"], ["offense"] * len(off)))
        + list(zip(dfd["_name"], ["defense"] * len(dfd)))
        + list(zip(ol["_name"],  ["ol"] * len(ol)))
    )
    names_only = [n for n, _ in all_names]
    query = name_query.lower().strip()

    match = process.extractOne(
        query, names_only, scorer=fuzz.token_sort_ratio, score_cutoff=60
    )
    if not match:
        return None, None

    matched_name = match[0]
    off_rows = off[off["_name"] == matched_name]
    if not off_rows.empty:
        return off_rows.iloc[0], "offense"
    def_rows = dfd[dfd["_name"] == matched_name]
    if not def_rows.empty:
        return def_rows.iloc[0], "defense"
    ol_rows = ol[ol["_name"] == matched_name]
    if not ol_rows.empty:
        return ol_rows.iloc[0], "ol"
    return None, None


# ── Helper formatters ─────────────────────────────────────────────────────────
def safe_get(row, key, default=None):
    """Get a value from a row, returning default if missing or NaN."""
    try:
        val = row.get(key, default)
        if val is None:
            return default
        if pd.isna(val):
            return default
        return val
    except (TypeError, ValueError):
        return default


def fmt_money(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "N/A"
    sign = "+" if val > 0 else ""
    return f"{sign}${val:.1f}M"


def fmt_grade(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "N/A"
    return f"{val:.1f}"


def fmt_pct(val, decimals=1):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "N/A"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.{decimals}f}%"


def surplus_label(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    if val >= 10:
        return "SIGNIFICANTLY UNDERVALUED"
    if val >= 3:
        return "Undervalued"
    if val >= -3:
        return "Fair market value"
    if val >= -10:
        return "Overvalued"
    return "SIGNIFICANTLY OVERVALUED"


def arrow(delta):
    if delta is None or (isinstance(delta, float) and pd.isna(delta)):
        return ""
    if delta >= 2:
        return "▲▲"
    if delta >= 0.5:
        return "▲"
    if delta >= -0.5:
        return "→"
    if delta >= -2:
        return "▼"
    return "▼▼"


def injury_label(avg):
    if avg is None or (isinstance(avg, float) and pd.isna(avg)):
        return "No data"
    if avg < 1:
        return f"{avg:.1f} games/yr — Durable"
    if avg < 3:
        return f"{avg:.1f} games/yr — Moderate risk"
    return f"{avg:.1f} games/yr — HIGH injury risk"


def bar(val, max_val=100, width=20):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "[" + "─" * width + "]"
    filled = int(round(max(0.0, min(float(val), max_val)) / max_val * width))
    return "[" + "█" * filled + "░" * (width - filled) + "]"


def section(title):
    print(f"\n  {'─' * 50}")
    print(f"  {title.upper()}")
    print(f"  {'─' * 50}")


# ── Report sections ───────────────────────────────────────────────────────────
def print_report(name_query, target_scheme=None):
    load_all()
    row, source = find_player(name_query)

    if row is None:
        print(f"\n  Player not found: '{name_query}'")
        print("  Check spelling or try a partial name (e.g. 'Purdy', 'Hill').")
        return

    # ── Core identity ────────────────────────────────────────────────────────
    if source == "offense":
        player_name  = row["player_name"]
        pos          = row["pos_model"]
        gsis_id      = row["player_id"]
        grade        = safe_get(row, "pff_off_grades_offense")
        surplus      = row["surplus_m"]
        cap_hit      = row["cap_hit_m"]
        predicted    = row["predicted_cap_m"]
        cred_tier    = row["cred_tier"]
        years_exp    = safe_get(row, "years_exp")
        snap_cred    = safe_get(row, "snap_cred")
        total_snaps  = safe_get(row, "total_snaps")
    elif source == "ol":
        player_name  = row["player_name"]
        pos          = row["position"]
        gsis_id      = row["gsis_id"]
        grade        = safe_get(row, "grades_pass_block")
        surplus      = row["surplus_m"]
        cap_hit      = row["cap_hit_m"]
        predicted    = row["predicted_cap_m"]
        cred_tier    = row["cred_tier"]
        years_exp    = None
        snap_cred    = safe_get(row, "snap_cred")
        total_snaps  = safe_get(row, "total_snaps")
    else:  # defense
        player_name  = row["player"]
        pos          = row["pos_model"]
        gsis_id      = row["gsis_id"]
        grade        = safe_get(row, "perf_grade")
        surplus      = row["surplus_m"]
        cap_hit      = row["cap_hit_m"]
        predicted    = row["predicted_cap_m"]
        cred_tier    = row["cred_tier"]
        years_exp    = safe_get(row, "years_exp")
        snap_cred    = safe_get(row, "snap_cred")
        total_snaps  = None

    team   = safe_get(row, "current_team", "N/A") or "N/A"
    season = 2024
    exp_str = f"{int(years_exp)} yr exp" if years_exp is not None else "exp N/A"

    # ── Header ───────────────────────────────────────────────────────────────
    print()
    print("  " + "═" * 54)
    print("  NFL PLAYER INTELLIGENCE REPORT  |  2024 Season")
    print("  " + "═" * 54)
    print(f"  {player_name.upper()}")
    print(f"  {team}  |  {pos}  |  {exp_str}")
    print("  " + "═" * 54)

    # ── Contract Value ────────────────────────────────────────────────────────
    section("Contract Value")
    label = surplus_label(surplus)
    print(f"  Cap hit:       ${cap_hit:.1f}M")
    print(f"  Market value:  ${predicted:.1f}M")
    print(f"  Surplus:       {fmt_money(surplus)}  →  {label}")
    print(f"  Confidence:    {cred_tier}")
    if snap_cred is not None:
        snaps_str = f"  ({int(total_snaps):,} snaps)" if total_snaps is not None else ""
        print(f"  Snap cred:     {snap_cred:.2f}  {bar(snap_cred, 1.0)}{snaps_str}")

    # ── Performance ──────────────────────────────────────────────────────────
    section("Performance (2024)")
    if source == "ol":
        pb  = safe_get(row, "grades_pass_block")
        rb  = safe_get(row, "grades_run_block")
        pbe = safe_get(row, "pbe")
        pa  = safe_get(row, "pressures_allowed")
        sa  = safe_get(row, "sacks_allowed")
        print(f"  Pass block:    {fmt_grade(pb)} / 100  {bar(pb)}")
        print(f"  Run block:     {fmt_grade(rb)} / 100  {bar(rb)}")
        if pbe is not None:
            print(f"  PBE:           {pbe:.1f}%  (pass block efficiency)")
        if pa is not None:
            print(f"  Pressures:     {pa:.0f} allowed")
        if sa is not None:
            print(f"  Sacks:         {sa:.0f} allowed")
    else:
        print(f"  PFF Grade:     {fmt_grade(grade)} / 100  {bar(grade)}")
        if source == "offense":
            proj   = safe_get(row, "projected_grade")
            delta  = safe_get(row, "expected_delta_next_yr")
            yrs_pk = safe_get(row, "years_from_peak")
            decl   = safe_get(row, "is_decline_phase")
            print(f"  Projected '25: {fmt_grade(proj)}  {arrow(delta)}")
            if yrs_pk is not None:
                if yrs_pk < 0:
                    pk_str = f"{abs(yrs_pk):.1f} yrs from peak (ascending)"
                else:
                    pk_str = f"{yrs_pk:.1f} yrs past peak"
                decl_flag = " [DECLINE PHASE]" if decl else ""
                print(f"  Peak window:   {pk_str}{decl_flag}")
        else:
            age = safe_get(row, "age")
            if age is not None:
                print(f"  Age:           {age:.0f}")

    # ── PFF Advanced Metrics (position-specific) ──────────────────────────────
    _print_pff_advanced(gsis_id, pos, source)

    # ── NGS Tracking Metrics ──────────────────────────────────────────────────
    _print_ngs(gsis_id)

    # ── Injury Risk ───────────────────────────────────────────────────────────
    section("Injury Risk")
    inj_df  = _CACHE["inj"]
    inj_row = inj_df[inj_df["gsis_id"] == gsis_id]
    if not inj_row.empty:
        gm = safe_get(inj_row.iloc[-1], "games_missed_avg")
        rr = safe_get(inj_row.iloc[-1], "inj_report_rate_prior")
        print(f"  Games missed:  {injury_label(gm)}")
        if rr is not None:
            print(f"  Injury report: {rr*100:.0f}% of weeks on report")
    elif source == "defense":
        gm_d = safe_get(row, "games_missed_avg")
        print(f"  Games missed:  {injury_label(gm_d)}")
    else:
        print("  No injury data available")

    # ── Contract Structure ────────────────────────────────────────────────────
    section("Contract Structure")
    if source == "defense":
        guar = safe_get(row, "guaranteed_pct")
    else:
        cont_df  = _CACHE["contract"]
        cont_row = cont_df[
            (cont_df["gsis_id"] == gsis_id) & (cont_df["season"] == season)
        ]
        guar = safe_get(cont_row.iloc[0], "guaranteed_pct") if not cont_row.empty else None

    if guar is not None:
        guar_pct = guar * 100
        moveable = (
            "YES — easy cut" if guar_pct < 40
            else ("MODERATE" if guar_pct < 70 else "NO — heavily guaranteed")
        )
        print(f"  Guaranteed %:  {guar_pct:.0f}%  →  Moveable: {moveable}")
    else:
        print("  Contract structure: No data")

    # ── Scheme Fit ───────────────────────────────────────────────────────────
    section("Scheme Fit")
    if source == "ol":
        print("  Scheme fit not applicable for offensive linemen")
    else:
        if source == "offense":
            sf_df     = _CACHE["off_sf"]
            sf_row    = sf_df[sf_df["player_id"] == gsis_id]
        else:
            sf_df  = _CACHE["def_sf"]
            sf_col = "gsis_id" if "gsis_id" in sf_df.columns else "player"
            sf_row = sf_df[sf_df[sf_col] == gsis_id]

        scheme_cols = [c for c in sf_df.columns if c.startswith("fit_")]
        if not sf_row.empty and scheme_cols:
            sf_vals = sf_row.iloc[0][scheme_cols].dropna()
            sf_vals = sf_vals.sort_values(ascending=False)
            for col, val in sf_vals.items():
                scheme_name = col.replace("fit_", "").replace("_", " ")
                marker = (
                    " ◀ TARGET"
                    if target_scheme and target_scheme.lower() in scheme_name.lower()
                    else ""
                )
                print(f"  {scheme_name:<22} {val:.0f}/100  {bar(val)}{marker}")
        else:
            print("  Scheme fit data not available")

    # ── Player Background ─────────────────────────────────────────────────────
    section("Player Background")
    rec_df  = _CACHE["rec"]
    rec_row = rec_df[rec_df["gsis_id"] == gsis_id]
    col_df  = _CACHE["college"]
    col_row = col_df[col_df["gsis_id"] == gsis_id]

    if not rec_row.empty:
        stars  = safe_get(rec_row.iloc[0], "recruiting_stars")
        rating = safe_get(rec_row.iloc[0], "recruiting_rating")
        rank   = safe_get(rec_row.iloc[0], "recruiting_ranking")
        yr     = safe_get(rec_row.iloc[0], "recruit_year")
        star_str = ("★" * int(stars)) if stars is not None else "?"
        rank_str = f"#{int(rank)} national" if rank is not None else "unranked"
        yr_str   = f"class of {int(yr)}" if yr is not None else ""
        print(f"  Recruiting:    {star_str}  ({rank_str}{', ' + yr_str if yr_str else ''})")
        if rating is not None:
            print(f"  Rating:        {rating:.4f} / 1.0000")
    else:
        print("  Recruiting:    No recruiting record found")

    if not col_row.empty:
        predraft = safe_get(col_row.iloc[0], "preDraftGrade")
        ppa      = safe_get(col_row.iloc[0], "college_ppa_avg")
        draft_yr = safe_get(col_row.iloc[0], "draft_year")
        if predraft is not None:
            yr_str = f"  (class of {int(draft_yr)})" if draft_yr is not None else ""
            print(f"  PFF pre-draft: {predraft:.1f} / 100{yr_str}")
        if ppa is not None:
            print(f"  College PPA:   {ppa:.3f} avg per play")

    # ── Rookie Projection ────────────────────────────────────────────────────
    rk_df  = _CACHE["rookie"]
    rk_row = rk_df[rk_df["gsis_id"] == gsis_id]
    if source == "offense" and years_exp is not None and years_exp <= 3 and not rk_row.empty:
        section("Rookie Projection (Model 4)")
        proj_grade = safe_get(rk_row.iloc[0], "projected_yr1_3_grade")
        dr         = safe_get(rk_row.iloc[0], "draft_round")
        dp         = safe_get(rk_row.iloc[0], "draft_pick")
        if dr is not None and dp is not None:
            print(f"  Draft slot:    Round {int(dr)}, Pick {int(dp)}")
        else:
            print("  Draft slot:    N/A")
        if proj_grade is not None:
            print(f"  Projected yr1-3 grade: {proj_grade:.1f} / 100")
            pos_proj = rk_df[rk_df["pos_model"] == pos]["projected_yr1_3_grade"].dropna()
            if not pos_proj.empty:
                pct = (pos_proj < proj_grade).mean() * 100
                print(f"  Position percentile:   {pct:.0f}th (vs all drafted {pos}s)")

    # ── Footer ───────────────────────────────────────────────────────────────
    print()
    print("  " + "─" * 54)
    print("  Data: PFF 2024 | nflverse | OTC Contracts | NGS")
    print("  Models: Contract Surplus v3 | Aging | Rookie Projection")
    print("  " + "═" * 54)
    print()


def _print_pff_advanced(gsis_id, pos, source):
    """Print PFF advanced metrics section, position-aware."""
    if source == "ol":
        return  # OL advanced is already in the Performance section

    shown = False

    # ── QB: pressure / no-pressure / blitz splits ─────────────────────────
    if source == "offense" and pos == "QB":
        pf = _CACHE["pressure"]
        pr = pf[(pf["gsis_id"] == gsis_id) & (pf["season"] == 2024)]
        if not pr.empty:
            r = pr.iloc[0]
            p_grade   = safe_get(r, "pressure_grades_pass")
            np_grade  = safe_get(r, "no_pressure_grades_pass")
            bl_grade  = safe_get(r, "blitz_grades_pass")
            p_compl   = safe_get(r, "pressure_completion_percent")
            np_compl  = safe_get(r, "no_pressure_completion_percent")
            p_btt     = safe_get(r, "pressure_btt_rate")
            p_twp     = safe_get(r, "pressure_twp_rate")
            p_drops   = safe_get(r, "pressure_dropbacks")
            np_drops  = safe_get(r, "no_pressure_dropbacks")
            if any(v is not None for v in [p_grade, np_grade, bl_grade]):
                section("PFF Advanced — QB Pressure Splits (2024)")
                shown = True
                print(f"  {'Situation':<20} {'Grade':>6}  {'Compl%':>7}  Sample")
                print(f"  {'─'*20}  {'─'*6}  {'─'*7}  {'─'*10}")
                _row = lambda lbl, g, c, n: print(
                    f"  {lbl:<20}  {fmt_grade(g):>6}  "
                    f"{(f'{c:.1f}%' if c is not None else 'N/A'):>7}  "
                    f"{'N/A' if n is None else f'{int(n)} drops'}"
                )
                _row("Under pressure", p_grade, p_compl, p_drops)
                _row("Clean pocket",   np_grade, np_compl, np_drops)
                if bl_grade is not None:
                    print(f"  {'Vs. blitz':<20}  {fmt_grade(bl_grade):>6}")
                if p_btt is not None or p_twp is not None:
                    print(f"\n  Under pressure:")
                    if p_btt is not None:
                        print(f"    BTT rate:  {p_btt:.1f}%  (big time throws)")
                    if p_twp is not None:
                        print(f"    TWP rate:  {p_twp:.1f}%  (turnover worthy plays)")

    # ── WR / TE / RB: receiving advanced ─────────────────────────────────
    if source == "offense" and pos in {"WR", "TE", "RB"}:
        rf = _CACHE["recv_adv"]
        ra = rf[(rf["gsis_id"] == gsis_id) & (rf["season"] == 2024)]
        if not ra.empty:
            r       = ra.iloc[0]
            yprr    = safe_get(r, "yprr")
            rt_grd  = safe_get(r, "grades_pass_route")
            yac_rec = safe_get(r, "yards_after_catch_per_reception")
            cont_cr = safe_get(r, "contested_catch_rate")
            tgt_qbr = safe_get(r, "targeted_qb_rating")
            tgts    = safe_get(r, "targets")
            adot    = safe_get(r, "avg_depth_of_target")
            drop_rt = safe_get(r, "drop_rate")
            routes  = safe_get(r, "routes")
            if any(v is not None for v in [yprr, rt_grd, yac_rec]):
                section("PFF Advanced — Receiving (2024)")
                shown = True
                if yprr is not None:
                    routes_str = f"  ({int(routes)} routes)" if routes is not None else ""
                    print(f"  YPRR:          {yprr:.2f}  (yards per route run){routes_str}")
                if rt_grd is not None:
                    print(f"  Route grade:   {fmt_grade(rt_grd)} / 100  {bar(rt_grd)}")
                if yac_rec is not None:
                    print(f"  YAC/reception: {yac_rec:.1f} yds")
                if adot is not None:
                    print(f"  Avg depth:     {adot:.1f} yds  (intended)")
                if cont_cr is not None:
                    print(f"  Contested %:   {cont_cr:.1f}%  catch rate on contested balls")
                if tgt_qbr is not None:
                    print(f"  Targeted QBR:  {tgt_qbr:.1f}  (passer rating when targeted)")
                if tgts is not None:
                    print(f"  Targets:       {int(tgts)}")
                if drop_rt is not None:
                    print(f"  Drop rate:     {drop_rt:.1f}%")

    # ── Defense (DL / LB / DB): pass rush ────────────────────────────────
    if source == "defense" and pos in {"DL", "LB", "DB"}:
        dpr = _CACHE["prush"]
        pr  = dpr[(dpr["gsis_id"] == gsis_id) & (dpr["season"] == 2024)]
        if not pr.empty:
            r       = pr.iloc[0]
            prwr    = safe_get(r, "pass_rush_win_rate")
            prp     = safe_get(r, "prp")
            sacks   = safe_get(r, "sacks")
            tot_pr  = safe_get(r, "total_pressures")
            hurries = safe_get(r, "hurries")
            hits    = safe_get(r, "hits")
            snaps   = safe_get(r, "snap_counts_pass_rush")
            ts_prwr = safe_get(r, "true_pass_set_pass_rush_win_rate")
            prd_grd = safe_get(r, "grades_pass_rush_defense")
            if any(v is not None for v in [prwr, prp, sacks]):
                section("PFF Advanced — Pass Rush (2024)")
                shown = True
                if prwr is not None:
                    print(f"  Win rate:      {prwr:.1f}%  (beats blocker)  {bar(prwr)}")
                if ts_prwr is not None:
                    print(f"  True pass set: {ts_prwr:.1f}%  (pure pass rush snaps only)")
                if prp is not None:
                    print(f"  PRP:           {prp:.1f}  (pass rush productivity)")
                if prd_grd is not None:
                    print(f"  PFF grade:     {fmt_grade(prd_grd)} / 100")
                if tot_pr is not None:
                    hurries_str = f"  ({int(hurries)}h / {int(hits)}hit / {int(sacks)}s)" \
                                  if hurries is not None and hits is not None and sacks is not None \
                                  else ""
                    print(f"  Total pressures: {int(tot_pr)}{hurries_str}")
                elif sacks is not None:
                    print(f"  Sacks:         {sacks:.0f}")
                if snaps is not None:
                    print(f"  Pass rush snaps: {int(snaps)}")


def _print_ngs(gsis_id):
    """Print NGS tracking metrics section."""
    ngs_df  = _CACHE["ngs"]
    ngs_row = ngs_df[(ngs_df["gsis_id"] == gsis_id) & (ngs_df["season"] == 2024)]
    if ngs_row.empty:
        return

    section("Next Gen Stats / Tracking (2024)")
    r   = ngs_row.iloc[0]
    src = safe_get(r, "ngs_source", "")

    if src == "passing":
        cpae = safe_get(r, "ngs_cpae")
        agg  = safe_get(r, "ngs_aggressiveness")
        air  = safe_get(r, "ngs_avg_air_yards")
        att  = safe_get(r, "ngs_attempts")
        if cpae is not None:
            sign = "+" if cpae > 0 else ""
            print(f"  CPAE:          {sign}{cpae:.1f}%  (completion% above expectation)")
        if agg is not None:
            print(f"  Aggressiveness:{agg:.1f}%  (% of passes into tight windows)")
        if air is not None:
            print(f"  Avg air yards: {air:.1f}  (intended depth per attempt)")
        if att is not None:
            print(f"  Attempts:      {att:.0f}")
    elif src == "receiving":
        sep      = safe_get(r, "ngs_avg_separation")
        yac_ae   = safe_get(r, "ngs_yac_above_exp")
        catch_pt = safe_get(r, "ngs_catch_pct")
        tgt      = safe_get(r, "ngs_targets")
        if sep is not None:
            print(f"  Avg separation:{sep:.1f} yds  (at time of catch)")
        if yac_ae is not None:
            sign = "+" if yac_ae > 0 else ""
            print(f"  YAC above exp: {sign}{yac_ae:.2f} yds/rec")
        if catch_pt is not None:
            print(f"  Catch rate:    {catch_pt*100:.1f}%")
        if tgt is not None:
            print(f"  Targets:       {tgt:.0f}")
    elif src == "rushing":
        ryoe = safe_get(r, "ngs_ryoe_per_att")
        eff  = safe_get(r, "ngs_efficiency")
        att  = safe_get(r, "ngs_rush_attempts")
        if ryoe is not None:
            sign = "+" if ryoe > 0 else ""
            print(f"  RYOE/att:      {sign}{ryoe:.2f} yds  (rush yds over expected)")
        if eff is not None:
            print(f"  Efficiency:    {eff:.2f}  (NGS efficiency score)")
        if att is not None:
            print(f"  Attempts:      {att:.0f}")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="NFL Player Intelligence Report")
    parser.add_argument("player", help="Player name (fuzzy matched)")
    parser.add_argument(
        "--scheme", "-s",
        help="Target scheme to highlight (e.g. 'West Coast')",
        default=None,
    )
    args = parser.parse_args()
    print_report(args.player, target_scheme=args.scheme)


if __name__ == "__main__":
    main()
