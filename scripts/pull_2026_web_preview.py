"""
Pull a safe 2026 web-preview layer for roster movement context.

Non-destructive by design:
- writes only to data/derived/2026_preview/<run_id>_web/
- never writes to data/nflverse or main derived player indexes
- keeps source URL, source name, confidence, and needs_validation on rows
- saves parse failures in the report instead of pretending the source worked
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
PREVIEW_ROOT = ROOT / "data" / "derived" / "2026_preview"
REPORTS = ROOT / "data" / "reports"
YEAR = 2026

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"
    )
}

NFLCOM_TYPES = ["signings", "trades", "reserve-list", "waivers", "terminations", "other"]
NFLCOM_MONTHS = [3, 4, 5]

TEAM_NAMES = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF", "Carolina Panthers": "CAR", "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE", "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC", "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LA", "Miami Dolphins": "MIA", "Minnesota Vikings": "MIN",
    "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF", "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
}
TEAM_ALIASES = {
    **TEAM_NAMES,
    "Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF",
    "Panthers": "CAR", "Bears": "CHI", "Bengals": "CIN", "Browns": "CLE",
    "Cowboys": "DAL", "Broncos": "DEN", "Lions": "DET", "Packers": "GB",
    "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX", "Chiefs": "KC",
    "Raiders": "LV", "Chargers": "LAC", "Rams": "LA", "Dolphins": "MIA",
    "Vikings": "MIN", "Patriots": "NE", "Saints": "NO", "Giants": "NYG",
    "Jets": "NYJ", "Eagles": "PHI", "Steelers": "PIT", "49ers": "SF",
    "Seahawks": "SEA", "Buccaneers": "TB", "Titans": "TEN", "Commanders": "WAS",
    "Arizona": "ARI", "Atlanta": "ATL", "Baltimore": "BAL", "Buffalo": "BUF",
    "Carolina": "CAR", "Chicago": "CHI", "Cincinnati": "CIN", "Cleveland": "CLE",
    "Dallas": "DAL", "Denver": "DEN", "Detroit": "DET", "Green Bay": "GB",
    "Houston": "HOU", "Indianapolis": "IND", "Jacksonville": "JAX", "Kansas City": "KC",
    "Las Vegas": "LV", "LA Chargers": "LAC", "LA Rams": "LA", "Los Angeles": "LA",
    "Miami": "MIA", "Minnesota": "MIN", "New England": "NE", "New Orleans": "NO",
    "NY Giants": "NYG", "NY Jets": "NYJ", "New York": "NYJ", "Philadelphia": "PHI",
    "Pittsburgh": "PIT", "San Francisco": "SF", "Seattle": "SEA", "Tampa Bay": "TB",
    "Tennessee": "TEN", "Washington": "WAS",
}
FOOTBALLDB_TEAMS = {
    "ARI": 1, "ATL": 2, "BAL": 3, "BUF": 4, "CAR": 5, "CHI": 6, "CIN": 7,
    "CLE": 8, "DAL": 9, "DEN": 10, "DET": 11, "GB": 12, "HOU": 13, "IND": 14,
    "JAX": 15, "KC": 16, "MIA": 17, "MIN": 18, "NE": 19, "NO": 20, "NYG": 21,
    "NYJ": 22, "LV": 23, "PHI": 24, "PIT": 25, "LAC": 26, "SF": 27, "SEA": 28,
    "LA": 29, "TB": 30, "TEN": 31, "WAS": 32,
}
POSITION_PREFIXES = {
    "QB", "RB", "FB", "WR", "TE", "OT", "OG", "OL", "C", "G", "T",
    "DE", "DT", "DL", "EDGE", "LB", "OLB", "ILB", "CB", "DB", "S",
    "FS", "SS", "K", "P", "LS",
}


def run_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def fetch(url: str, timeout: int = 30) -> tuple[str | None, str | None]:
    try:
        res = requests.get(url, headers=HEADERS, timeout=timeout)
        res.raise_for_status()
        res.encoding = "utf-8"
        return res.text, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {str(exc)[:240]}"


def clean_text(value) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    if not text or text.lower() in {"nan", "none", "--"}:
        return None
    return text


def team_abbr(value) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    if text in TEAM_NAMES.values():
        return text
    for name, abbr in TEAM_ALIASES.items():
        if name.lower() == text.lower():
            return abbr
    return text


def parse_player_team_blob(text: str | None) -> tuple[str | None, str | None]:
    text = clean_text(text)
    if not text:
        return None, None
    match = re.match(r"(.+?)\s+([A-Z]{2,3})\b", text)
    if match:
        return clean_text(match.group(1)), match.group(2)
    return text, None


def split_position_prefix(text: str | None) -> tuple[str | None, str | None]:
    text = clean_text(text)
    if not text:
        return None, None
    parts = text.split(" ", 1)
    if len(parts) == 2 and parts[0].upper() in POSITION_PREFIXES:
        return parts[1], parts[0].upper()
    return text, None


def add_meta(rows: list[dict], source: str, url: str, confidence: str = "medium") -> list[dict]:
    out = []
    for row in rows:
        item = dict(row)
        item["source"] = source
        item["source_url"] = url
        item["confidence"] = confidence
        item["needs_validation"] = True
        item["scraped_at"] = datetime.now().isoformat(timespec="seconds")
        out.append(item)
    return out


def parse_nflcom_transactions() -> tuple[pd.DataFrame, list[dict]]:
    rows = []
    errors = []
    for typ in NFLCOM_TYPES:
        for month in NFLCOM_MONTHS:
            url = f"https://www.nfl.com/transactions/league/{typ}/{YEAR}/{month}"
            html, err = fetch(url)
            if err:
                errors.append({"source": "nfl.com", "url": url, "error": err})
                continue
            soup = BeautifulSoup(html, "html.parser")
            text = soup.get_text("\n")
            lines = [clean_text(line) for line in text.splitlines()]
            lines = [line for line in lines if line]
            try:
                start = lines.index("Transaction") + 1
            except ValueError:
                start = 0
            i = start
            while i + 5 < len(lines):
                chunk = lines[i:i + 6]
                if re.fullmatch(r"\d{2}/\d{2}", chunk[3]):
                    rows.append({
                        "date": f"{YEAR}/{chunk[3]}",
                        "player_name": clean_text(chunk[4]),
                        "movement_type": clean_text(chunk[5]),
                        "transaction_bucket": typ,
                        "old_team": team_abbr(chunk[0]),
                        "new_team": team_abbr(chunk[2]),
                        "team": team_abbr(chunk[2]),
                    })
                    i += 6
                    continue
                i += 1
            time.sleep(0.25)
    return pd.DataFrame(add_meta(rows, "nfl.com_transactions", "https://www.nfl.com/transactions/", "high")), errors


def parse_footballdb_free_agents() -> tuple[pd.DataFrame, list[dict]]:
    base_url = "https://www.footballdb.com"
    rows = []
    errors = []
    seen = set()
    for filter_team, team_id in FOOTBALLDB_TEAMS.items():
        url = f"{base_url}/transactions/free-agents.html?yr={YEAR}&tm={team_id}"
        html, err = fetch(url)
        if err:
            errors.append({"source": "footballdb", "url": url, "error": err})
            continue
        soup = BeautifulSoup(html, "html.parser")
        for table in soup.find_all("table"):
            header = [clean_text(th.get_text(" ")) for th in table.find_all("th")]
            header = [h for h in header if h]
            if not {"Player", "Position Pos"}.issubset(set(header)):
                continue
            for tr in table.find_all("tr")[1:]:
                cells = [clean_text(td.get_text(" ")) for td in tr.find_all("td")]
                if len(cells) < 6:
                    continue
                player_name, old_team = parse_player_team_blob(cells[0])
                status = clean_text(cells[3])
                row = {
                    "player_name": player_name,
                    "position": clean_text(cells[1]),
                    "old_team": old_team,
                    "new_team": team_abbr(cells[4]),
                    "team": team_abbr(cells[4]),
                    "filter_team": filter_team,
                    "fa_type": clean_text(cells[2]),
                    "status": status,
                    "date": clean_text(cells[5]),
                    "movement_type": "free_agent_signed" if status and "signed" in status.lower() else "free_agent_status",
                }
                key = tuple(row.get(k) for k in ["player_name", "old_team", "new_team", "status", "date"])
                if key not in seen:
                    seen.add(key)
                    rows.append(row)
        time.sleep(0.15)
    return pd.DataFrame(add_meta(rows, "footballdb_free_agents", f"{base_url}/transactions/free-agents.html?yr={YEAR}", "medium")), errors


def parse_si_udfa() -> tuple[pd.DataFrame, list[dict]]:
    url = "https://www.si.com/nfl/draft/2026-nfl-udfa-tracker-full-list-of-undrafted-free-agent-signings-for-all-32-teams"
    html, err = fetch(url)
    if err:
        return pd.DataFrame(), [{"source": "si_udfa", "url": url, "error": err}]
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    current_team = None
    for tag in soup.find_all(["h2", "h3", "li", "p"]):
        text = clean_text(tag.get_text(" "))
        if not text:
            continue
        for team_name, abbr in TEAM_NAMES.items():
            if text.lower() == team_name.lower():
                current_team = abbr
                break
        if not current_team or tag.name not in {"li", "p"}:
            continue
        # Common tracker shape: Player, POS, School or "Player, Position, College"
        if len(text) > 120 or "signing with" in text.lower():
            continue
        parts = [clean_text(p) for p in re.split(r"\s+[|–-]\s+|,", text)]
        parts = [p for p in parts if p]
        if not parts or len(parts[0].split()) < 2:
            continue
        player_name, position = split_position_prefix(parts[0])
        rows.append({
            "team": current_team,
            "player_name": player_name,
            "position": position or (parts[1] if len(parts) > 1 and len(parts[1]) <= 5 else None),
            "college": parts[2] if len(parts) > 2 else (parts[1] if len(parts) > 1 and position else None),
            "movement_type": "udfa_signing",
        })
    return pd.DataFrame(add_meta(rows, "si_udfa_tracker", url, "low")), []


def parse_ourlads_depth() -> tuple[pd.DataFrame, list[dict]]:
    url = "https://www.ourlads.com/NFLDEPTHCHARTS/"
    html, err = fetch(url)
    if err:
        return pd.DataFrame(), [{"source": "ourlads", "url": url, "error": err}]
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for link in soup.find_all("a", href=True):
        label = clean_text(link.get_text(" "))
        href = link["href"]
        if label not in {"Depth Chart", "Roster", "Free Agency"}:
            continue
        parent_text = clean_text(link.find_parent().get_text(" ")) if link.find_parent() else ""
        rows.append({
            "team_context": parent_text,
            "link_type": label,
            "url": urljoin(url, href),
            "movement_type": "depth_chart_source_link",
        })
    return pd.DataFrame(add_meta(rows, "ourlads_depth_index", url, "medium")), []


def parse_rotowire_depth_index() -> tuple[pd.DataFrame, list[dict]]:
    url = "https://www.rotowire.com/football/nfl-depth-charts/"
    html, err = fetch(url)
    if err:
        return pd.DataFrame(), [{"source": "rotowire", "url": url, "error": err}]
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for link in soup.find_all("a", href=True):
        text = clean_text(link.get_text(" "))
        if text in TEAM_NAMES or text in TEAM_NAMES.values():
            rows.append({
                "team": team_abbr(text),
                "url": urljoin(url, link["href"]),
                "movement_type": "depth_chart_source_link",
            })
    return pd.DataFrame(add_meta(rows, "rotowire_depth_index", url, "low")), []


def unified_movements(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    pieces = []
    wanted = [
        "player_name", "team", "new_team", "old_team", "position", "college",
        "movement_type", "date", "status", "fa_type", "source", "source_url",
        "confidence", "needs_validation", "scraped_at",
    ]
    for df in frames.values():
        if df.empty:
            continue
        tmp = df.copy()
        for col in wanted:
            if col not in tmp.columns:
                tmp[col] = None
        pieces.append(tmp[wanted])
    if not pieces:
        return pd.DataFrame(columns=wanted)
    out = pd.concat(pieces, ignore_index=True)
    out["player_name_norm"] = out["player_name"].fillna("").str.lower().str.replace(r"[^a-z0-9 ]+", "", regex=True).str.strip()
    return out.drop_duplicates()


def validate(unified: pd.DataFrame, players_master: pd.DataFrame) -> dict:
    report = {
        "rows": int(len(unified)),
        "rows_with_player": int(unified["player_name"].notna().sum()) if "player_name" in unified else 0,
        "source_counts": unified["source"].value_counts(dropna=False).to_dict() if "source" in unified else {},
        "movement_counts": unified["movement_type"].value_counts(dropna=False).to_dict() if "movement_type" in unified else {},
        "team_conflicts": [],
        "external_players_missing_from_index": [],
    }
    if unified.empty or players_master.empty:
        return report

    player_names = set(players_master["player_name"].fillna("").str.lower().str.strip())
    named = unified[unified["player_name"].notna()].copy()
    grouped = named.groupby("player_name_norm")
    for norm, group in grouped:
        teams = sorted(set(str(t) for t in group["team"].dropna() if str(t) != "nan"))
        if len(teams) > 1:
            report["team_conflicts"].append({
                "player_name": group["player_name"].iloc[0],
                "teams": teams,
                "sources": sorted(set(group["source"].dropna().astype(str))),
            })
    missing = []
    for _, row in named.iterrows():
        if str(row["player_name"]).lower().strip() not in player_names:
            missing.append({
                "player_name": row["player_name"],
                "team": row.get("team"),
                "position": row.get("position"),
                "source": row.get("source"),
                "movement_type": row.get("movement_type"),
            })
    report["external_players_missing_from_index"] = missing[:250]
    report["external_missing_count"] = len(missing)
    return report


def write_report(path: Path, manifest: dict, validation: dict, errors: list[dict]) -> None:
    lines = [
        "# 2026 Web Preview Import Report",
        "",
        f"- Run ID: `{manifest['run_id']}`",
        f"- Output directory: `{manifest['output_dir']}`",
        "- Raw project data overwritten: no",
        "",
        "## Files",
    ]
    for item in manifest["files"]:
        lines.append(f"- `{item['file']}`: {item['rows']:,} rows")
    lines.extend(["", "## Validation"])
    lines.append(f"- Unified movement rows: {validation['rows']:,}")
    lines.append(f"- Rows with player names: {validation['rows_with_player']:,}")
    lines.append(f"- External missing from player index: {validation.get('external_missing_count', 0):,}")
    lines.append(f"- Team conflicts found: {len(validation['team_conflicts']):,}")
    lines.extend(["", "## Source Counts"])
    for source, count in validation["source_counts"].items():
        lines.append(f"- {source}: {count:,}")
    if errors:
        lines.extend(["", "## Parse / Fetch Errors"])
        for err in errors:
            lines.append(f"- {err.get('source')}: {err.get('error')} ({err.get('url')})")
    lines.extend(["", "## Notes"])
    lines.append("- NFL.com transactions are treated as high-confidence source context, but player/team parsing still needs validation.")
    lines.append("- SI UDFA parsing is low confidence because article formatting can change.")
    lines.append("- Ourlads/RotoWire are captured as depth-chart source indexes in this pass, not full roster truth.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--run-id", default=run_id())
    args = parser.parse_args()

    REPORTS.mkdir(parents=True, exist_ok=True)
    out_dir = PREVIEW_ROOT / f"{args.run_id}_web"

    frames = {}
    errors = []
    for name, fn in [
        ("transactions_nflcom_2026", parse_nflcom_transactions),
        ("free_agents_footballdb_2026", parse_footballdb_free_agents),
        ("udfa_si_2026", parse_si_udfa),
        ("depth_sources_ourlads_2026", parse_ourlads_depth),
        ("depth_sources_rotowire_2026", parse_rotowire_depth_index),
    ]:
        df, errs = fn()
        frames[name] = df
        errors.extend(errs)
        time.sleep(0.5)

    unified = unified_movements(frames)
    players_path = ROOT / "data" / "derived" / "players_master.csv"
    players = pd.read_csv(players_path, low_memory=False) if players_path.exists() else pd.DataFrame()
    validation = validate(unified, players)

    files = []
    for name, df in {**frames, "roster_movement_preview_2026": unified}.items():
        files.append({"file": f"{name}.csv", "rows": int(len(df)), "columns": int(df.shape[1]) if not df.empty else 0})

    manifest = {
        "run_id": args.run_id,
        "output_dir": str(out_dir.relative_to(ROOT)),
        "dry_run": bool(args.dry_run),
        "files": files,
        "validation": validation,
        "errors": errors,
    }

    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=False)
        for name, df in frames.items():
            df.to_csv(out_dir / f"{name}.csv", index=False)
        unified.to_csv(out_dir / "roster_movement_preview_2026.csv", index=False)
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    suffix = "dry_run" if args.dry_run else args.run_id
    json_path = REPORTS / f"web_preview_2026_{suffix}.json"
    md_path = REPORTS / f"web_preview_2026_{suffix}.md"
    json_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_report(md_path, manifest, validation, errors)

    for item in files:
        print(f"{item['file']}: {item['rows']:,} rows x {item['columns']} cols")
    print(f"Unified rows: {validation['rows']:,}")
    print(f"Missing from player index: {validation.get('external_missing_count', 0):,}")
    print(f"Report: {md_path}")
    print("Dry run only: no preview CSVs written." if args.dry_run else f"Preview files written to {out_dir}")


if __name__ == "__main__":
    main()
