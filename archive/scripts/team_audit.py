"""
Team Roster Audit CLI
Usage: python team_audit.py PHI
       python team_audit.py "Kansas City" --season 2024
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


# Championship template (avg SB winner PFF grades from Model 2)
CHAMP_TEMPLATE = {
    "pff_off":       None,
    "pff_pass":      None,
    "pff_run":       None,
    "pff_def":       None,
    "pff_pass_rush": None,
    "pff_coverage":  None,
    "pff_run_def":   None,
    "pff_st":        None,
}

UNIT_LABELS = {
    "pff_off":       "Offense (overall)",
    "pff_pass":      "Passing game",
    "pff_run":       "Run game",
    "pff_def":       "Defense (overall)",
    "pff_pass_rush": "Pass rush",
    "pff_coverage":  "Coverage",
    "pff_run_def":   "Run defense",
    "pff_st":        "Special teams",
}

TEAM_ALIASES = {
    "chiefs": "KC", "kansas city": "KC",
    "eagles": "PHI", "philadelphia": "PHI",
    "patriots": "NE", "new england": "NE",
    "cowboys": "DAL", "dallas": "DAL",
    "packers": "GB", "green bay": "GB",
    "49ers": "SF", "san francisco": "SF",
    "ravens": "BAL", "baltimore": "BAL",
    "bills": "BUF", "buffalo": "BUF",
    "bengals": "CIN", "cincinnati": "CIN",
    "browns": "CLE", "cleveland": "CLE",
    "steelers": "PIT", "pittsburgh": "PIT",
    "texans": "HOU", "houston": "HOU",
    "colts": "IND", "indianapolis": "IND",
    "jaguars": "JAX", "jacksonville": "JAX",
    "titans": "TEN", "tennessee": "TEN",
    "broncos": "DEN", "denver": "DEN",
    "raiders": "LV", "las vegas": "LV",
    "chargers": "LAC", "los angeles chargers": "LAC",
    "bears": "CHI", "chicago": "CHI",
    "lions": "DET", "detroit": "DET",
    "vikings": "MIN", "minnesota": "MIN",
    "buccaneers": "TB", "tampa bay": "TB",
    "falcons": "ATL", "atlanta": "ATL",
    "panthers": "CAR", "carolina": "CAR",
    "saints": "NO", "new orleans": "NO",
    "cardinals": "ARI", "arizona": "ARI",
    "rams": "LA", "los angeles rams": "LA",
    "seahawks": "SEA", "seattle": "SEA",
    "giants": "NYG", "new york giants": "NYG",
    "jets": "NYJ", "new york jets": "NYJ",
    "commanders": "WAS", "washington": "WAS",
    "dolphins": "MIA", "miami": "MIA",
}

_CACHE = {}


def load(key, filepath, **kwargs):
    if key not in _CACHE:
        try:
            _CACHE[key] = pd.read_csv(filepath, **kwargs)
        except FileNotFoundError:
            raise FileNotFoundError(f"Required data file not found: {filepath}")
    return _CACHE[key]


def load_all():
    load("gaps", p("models/roster_optimizer_team_gaps_2024.csv"))
    load("off",  p("models/model1_surplus_rankings_2024.csv"))
    load("dfd",  p("models/model1b_defense_rankings_2024.csv"))
    load("ol",   p("models/model1c_ol_rankings_2024.csv"))


def resolve_team(team_input):
    if not team_input or not team_input.strip():
        return None
    t = team_input.strip().upper()
    gaps = _CACHE["gaps"]
    valid = set(gaps["team_abbr"].str.upper())
    if t in valid:
        return t
    alias = TEAM_ALIASES.get(team_input.lower().strip())
    if alias and alias.upper() in valid:
        return alias.upper()
    match = process.extractOne(
        t, list(valid), scorer=fuzz.ratio, score_cutoff=60
    )
    if match:
        return match[0]
    return None


def safe_get(row, key, default=None):
    try:
        val = row.get(key, default)
        if val is None:
            return default
        if pd.isna(val):
            return default
        return val
    except (TypeError, ValueError):
        return default


def gap_label(gap):
    if gap is None or (isinstance(gap, float) and pd.isna(gap)):
        return "NO DATA   ?"
    if gap >= 3:
        return "STRENGTH  ▲"
    if gap >= -3:
        return "OK        →"
    if gap >= -7:
        return "BELOW AVG ▼"
    return "CRITICAL  ▼▼"


def bar(val, max_val=100, width=16):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "─" * width
    filled = int(round(max(0.0, min(float(val), max_val)) / max_val * width))
    return "█" * filled + "░" * (width - filled)


def section(title):
    print(f"\n  {'─' * 52}")
    print(f"  {title.upper()}")
    print(f"  {'─' * 52}")


def print_audit(team_input, season=2024):
    if not team_input or not team_input.strip():
        print("\n  Error: Team name cannot be empty.")
        return

    load_all()
    team = resolve_team(team_input)
    if not team:
        print(f"\n  Team not found: '{team_input}'")
        print("  Try a team abbreviation (PHI, KC, SF) or city/nickname.")
        return

    gaps_df = _CACHE["gaps"]
    row_df = gaps_df[gaps_df["team_abbr"] == team]
    if row_df.empty:
        print(f"\n  No data for team: {team}")
        return
    row = row_df.iloc[0]

    total = safe_get(row, "total_deficit")

    # ── Header ───────────────────────────────────────────────────────────────
    print()
    print("  " + "═" * 56)
    print("  NFL TEAM ROSTER AUDIT  |  2024 Season")
    print("  " + "═" * 56)
    print(f"  {team}  |  vs Championship Template")
    if total is not None:
        sign = "+" if total > 0 else ""
        above_below = "(above template)" if total > 0 else "(below template)"
        print(f"  Total gap score: {sign}{total:.1f}  {above_below}")
    else:
        print("  Total gap score: N/A")
    print("  " + "═" * 56)

    # ── Unit-by-unit gap breakdown ────────────────────────────────────────────
    section("Unit Performance vs Championship Template")
    print(f"  {'Unit':<22} {'Grade':>6}  {'SB Avg':>6}  {'Gap':>7}  Status")
    print(f"  {'─'*22}  {'─'*6}  {'─'*6}  {'─'*7}  {'─'*12}")

    gaps = {}
    for unit, label in UNIT_LABELS.items():
        grade = safe_get(row, unit)
        champ = CHAMP_TEMPLATE.get(unit)
        gap   = safe_get(row, f"gap_{unit}")
        if grade is None:
            print(f"  {label:<22}  {'N/A':>6}  {champ:>6.1f}  {'N/A':>7}  NO DATA")
            continue
        if gap is not None:
            gaps[unit] = gap
        status = gap_label(gap)
        gap_str = f"{gap:>+7.1f}" if gap is not None else "    N/A"
        print(f"  {label:<22}  {grade:>5.1f}  {champ:>6.1f}  {gap_str}  {status}")

    # ── Priority targets ──────────────────────────────────────────────────────
    section("Priority Areas (3 Biggest Gaps)")
    critical = sorted(
        [(u, g) for u, g in gaps.items() if g < -3],
        key=lambda x: x[1],
    )
    if critical:
        for unit, gap in critical[:3]:
            print(f"  ▼ {UNIT_LABELS[unit]:<22} gap = {gap:.1f}")
    else:
        print("  No critical gaps — team is near or above championship template")

    # ── Top surplus players on roster ─────────────────────────────────────────
    section("Top Surplus Players on Roster (2024)")
    off_df  = _CACHE["off"]
    dfd_df  = _CACHE["dfd"]
    ol_df   = _CACHE["ol"]

    team_off = off_df[off_df["current_team"] == team].copy()
    team_def = dfd_df[dfd_df["current_team"] == team].copy()
    team_ol  = ol_df[ol_df["current_team"] == team].copy()

    def print_player_row(name, pos, grade, surplus, tier, indent="    "):
        surplus_str = (
            f"+${surplus:.1f}M" if surplus >= 0 else f"-${abs(surplus):.1f}M"
        ) if surplus is not None else "N/A"
        grade_str = f"{grade:.0f}" if grade is not None else " ?"
        tier_short = tier.split("(")[0].strip() if tier else ""
        print(f"{indent}{str(name):<22} {str(pos):<4} "
              f"PFF {grade_str:>3}  Surplus {surplus_str}  {tier_short}")

    if not team_off.empty:
        print("  Offense:")
        for _, pr in team_off.nlargest(5, "surplus_m").iterrows():
            print_player_row(
                pr["player_name"], pr["pos_model"],
                safe_get(pr, "pff_off_grades_offense"),
                safe_get(pr, "surplus_m"),
                pr.get("cred_tier", ""),
            )
    else:
        print("  Offense: No data")

    if not team_def.empty:
        print("  Defense:")
        for _, pr in team_def.nlargest(5, "surplus_m").iterrows():
            name = pr.get("player", str(pr.get("gsis_id", "?")))
            print_player_row(
                name, pr["pos_model"],
                safe_get(pr, "perf_grade"),
                safe_get(pr, "surplus_m"),
                pr.get("cred_tier", ""),
            )
    else:
        print("  Defense: No data")

    if not team_ol.empty:
        print("  O-Line:")
        for _, pr in team_ol.nlargest(3, "surplus_m").iterrows():
            print_player_row(
                pr["player_name"], pr["position"],
                safe_get(pr, "grades_pass_block"),
                safe_get(pr, "surplus_m"),
                pr.get("cred_tier", ""),
            )

    # ── Cap-inefficient players ───────────────────────────────────────────────
    section("Cap-Inefficient Players (Biggest Negatives)")

    neg_off = (
        team_off[["player_name", "pos_model", "surplus_m",
                  "cap_hit_m", "pff_off_grades_offense"]]
        .rename(columns={"player_name": "name",
                         "pff_off_grades_offense": "grade"})
        .nsmallest(3, "surplus_m")
    ) if not team_off.empty else pd.DataFrame()

    neg_def = pd.DataFrame()
    if not team_def.empty:
        def_slice = team_def.copy()
        def_slice["name"] = def_slice.get(
            "player", def_slice.get("gsis_id", "?").astype(str)
        ) if "player" in def_slice.columns else def_slice["gsis_id"].astype(str)
        def_slice["grade"] = def_slice.get("perf_grade")
        neg_def = (
            def_slice[["name", "pos_model", "surplus_m", "cap_hit_m", "grade"]]
            .nsmallest(3, "surplus_m")
        )

    all_neg = pd.concat([neg_off, neg_def]).nsmallest(5, "surplus_m")

    if not all_neg.empty:
        printed = False
        for _, pr in all_neg.iterrows():
            surplus = safe_get(pr, "surplus_m")
            if surplus is None or surplus >= 0:
                continue
            cap = safe_get(pr, "cap_hit_m")
            grade = safe_get(pr, "grade")
            grade_str = f"{grade:.0f}" if grade is not None else " ?"
            cap_str = f"${cap:.1f}M cap" if cap is not None else "cap N/A"
            print(f"  ✗ {str(pr['name']):<22} {pr['pos_model']:<4} "
                  f"PFF {grade_str:>3}  {cap_str}  "
                  f"Surplus -${abs(surplus):.1f}M")
            printed = True
        if not printed:
            print("  No significantly overpaid players found")
    else:
        print("  No data available")

    # ── FA targets by biggest gap ─────────────────────────────────────────────
    section("Free Agent / Trade Targets by Biggest Need")
    unit_to_pos = {
        "pff_pass":      ["QB", "WR", "TE"],
        "pff_run":       ["RB"],
        "pff_off":       ["QB", "WR", "RB", "TE"],
        "pff_pass_rush": ["DL"],
        "pff_coverage":  ["DB"],
        "pff_run_def":   ["DL", "LB"],
        "pff_def":       ["DL", "LB", "DB"],
        "pff_st":        [],
    }

    printed_units = 0
    for unit, gap in critical[:2]:
        target_positions = unit_to_pos.get(unit, [])
        if not target_positions:
            print(f"  Need: {UNIT_LABELS[unit]} — no specific position targets")
            continue
        print(f"\n  Need: {UNIT_LABELS[unit]} (gap {gap:.1f})")
        print(f"  Top available at {', '.join(target_positions)}:")

        is_offense = any(pos in {"QB", "WR", "RB", "TE"} for pos in target_positions)
        if is_offense:
            candidates = off_df[
                off_df["pos_model"].isin(target_positions)
                & (off_df["current_team"] != team)
                & (off_df["surplus_m"].notna())
                & (off_df["surplus_m"] > 0)
                & (off_df["cred_tier"].str.startswith("High", na=False))
            ].nlargest(5, "surplus_m")
            for _, c in candidates.iterrows():
                grade = safe_get(c, "pff_off_grades_offense")
                surplus = safe_get(c, "surplus_m")
                print(
                    f"    {c['player_name']:<22} {c['pos_model']:<4} "
                    f"{str(c.get('current_team', '?')):<4} "
                    f"PFF {f'{grade:.0f}' if grade is not None else '?':>3}  "
                    f"Surplus +${surplus:.1f}M"
                )
            if candidates.empty:
                print("    No high-confidence targets available")
        else:
            candidates = dfd_df[
                dfd_df["pos_model"].isin(target_positions)
                & (dfd_df["current_team"] != team)
                & (dfd_df["surplus_m"].notna())
                & (dfd_df["surplus_m"] > 0)
                & (dfd_df["cred_tier"].str.startswith("High", na=False))
            ].nlargest(5, "surplus_m")
            for _, c in candidates.iterrows():
                name = c.get("player", str(c.get("gsis_id", "?")))
                grade = safe_get(c, "perf_grade")
                surplus = safe_get(c, "surplus_m")
                print(
                    f"    {str(name):<22} {c['pos_model']:<4} "
                    f"{str(c.get('current_team', '?')):<4} "
                    f"PFF {f'{grade:.0f}' if grade is not None else '?':>3}  "
                    f"Surplus +${surplus:.1f}M"
                )
            if candidates.empty:
                print("    No high-confidence targets available")
        printed_units += 1

    if not critical:
        print("  No critical gaps — team meets or exceeds championship template")

    # ── League context ────────────────────────────────────────────────────────
    section("League Context (2024 Total Gap Rankings)")
    season_df = gaps_df[gaps_df["season"] == season]
    if season_df.empty:
        season_df = gaps_df  # fall back to all seasons if requested season missing
        print(f"  Note: No data for season {season}, showing all available data")

    ranked = season_df.sort_values("total_deficit", ascending=False).reset_index(drop=True)
    ranked["rank"] = ranked.index + 1
    team_rank_rows = ranked[ranked["team_abbr"] == team]

    if not team_rank_rows.empty:
        rank = int(team_rank_rows["rank"].values[0])
        print(f"  {team} ranks #{rank} of {len(ranked)} teams "
              f"(closest to championship template = #1)")
        lo = max(0, rank - 3)
        hi = min(len(ranked), rank + 2)
        for _, r in ranked.iloc[lo:hi].iterrows():
            marker = " ◀ YOU" if r["team_abbr"] == team else ""
            total_val = safe_get(r, "total_deficit")
            if total_val is not None:
                sign = "+" if total_val > 0 else ""
                print(f"  #{int(r['rank']):>2}  {r['team_abbr']:<4}  "
                      f"{sign}{total_val:>7.1f}{marker}")
    else:
        print(f"  No ranking data available for {team}")

    # ── Footer ───────────────────────────────────────────────────────────────
    print()
    print("  " + "─" * 56)
    print("  Data: PFF 2024 | nflverse | OTC Contracts")
    print("  Championship template: avg SB winner grades (Model 2)")
    print("  " + "═" * 56)
    print()


def main():
    parser = argparse.ArgumentParser(description="NFL Team Roster Audit")
    parser.add_argument("team", help="Team abbr or city/nickname (PHI, KC, Eagles)")
    parser.add_argument("--season", type=int, default=2024)
    args = parser.parse_args()
    print_audit(args.team, season=args.season)


if __name__ == "__main__":
    main()
