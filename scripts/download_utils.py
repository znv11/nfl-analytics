"""Shared helpers for the download scripts.

save_table() never makes a local file worse. Seasons that are missing from a new download, or come
back much smaller, are kept from the old file. A download that lost columns is rejected. finish()
exits with an error if anything failed, so the pipeline stops instead of reporting success.
"""

import io
import os
import sys
import time

import pandas as pd
import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
NFLVERSE = os.path.join(ROOT, "data", "nflverse")
EXTERNAL = os.path.join(ROOT, "data", "external")
NFLVERSE_URL = "https://github.com/nflverse/nflverse-data/releases/download/"

LAST_SEASON = 2025  # last completed NFL season to download
MIN_ROWS = 0.9      # reject a download with fewer than this share of the old rows

_failures = []


def fail(label, reason):
    _failures.append(label)
    print(f"  [ERROR] {label}: {str(reason)[:200]}")


def finish(name):
    if _failures:
        print(f"\n{name}: {len(_failures)} item(s) failed, old files kept: {', '.join(_failures)}")
        sys.exit(1)
    print(f"\n{name}: done")


def get(url, tries=3, **kwargs):
    """GET with retries for network errors, rate limits and server errors."""
    kwargs.setdefault("timeout", 120)
    for attempt in range(1, tries + 1):
        try:
            r = requests.get(url, **kwargs)
            retry = r.status_code == 429 or r.status_code >= 500
        except requests.RequestException:
            if attempt == tries:
                raise
            retry = True
        else:
            if not retry or attempt == tries:
                r.raise_for_status()
                return r
        time.sleep(3 * attempt)


def read_url(url, **kwargs):
    data = io.BytesIO(get(url).content)
    if url.endswith(".parquet"):
        return pd.read_parquet(data, **kwargs)
    if url.endswith(".gz"):
        kwargs["compression"] = "gzip"
    return pd.read_csv(data, low_memory=False, **kwargs)


def save_table(df, path, season_col="season", optional=()):
    """Merge a download into an existing CSV safely. Returns True if the file was written.

    Columns named in optional are left blank if the source did not send them.
    """
    name = os.path.basename(path)
    if df is None or df.empty:
        fail(name, "download was empty")
        return False
    if os.path.exists(path):
        old = pd.read_csv(path, low_memory=False)
        df = df.assign(**{c: None for c in optional if c in old.columns and c not in df.columns})
        lost = [c for c in old.columns if c not in df.columns]
        if lost:
            fail(name, f"download is missing columns {lost[:6]}")
            return False
        if season_col in old.columns:
            old_season = pd.to_numeric(old[season_col], errors="coerce")
            new_season = pd.to_numeric(df[season_col], errors="coerce")
            old_n, new_n = old_season.value_counts(), new_season.value_counts()
            short = [s for s in new_n.index if new_n[s] < MIN_ROWS * old_n.get(s, 0)]
            if short:
                message = f"too few rows for seasons {sorted(int(s) for s in short)}, kept the old ones"
                if len(short) == len(new_n):
                    fail(name, message)
                    return False
                print(f"  [NOTE] {name}: {message}")
            replaced = [s for s in new_n.index if s not in short]
            keep = old[~old_season.isin(replaced)]
            df = df[~new_season.isin(short)]
            if not keep.empty:
                df = pd.concat([keep, df], ignore_index=True)
            df = df.sort_values(season_col, kind="stable")
        elif len(df) < MIN_ROWS * len(old):
            fail(name, f"only {len(df):,} rows, the old file has {len(old):,}")
            return False
        df = df[list(old.columns) + [c for c in df.columns if c not in old.columns]]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)
    span = ""
    if season_col in df.columns:
        s = pd.to_numeric(df[season_col], errors="coerce")
        span = f"  [{int(s.min())}-{int(s.max())}]"
    print(f"  {name}: {len(df):,} rows x {df.shape[1]} cols{span}")
    return True
