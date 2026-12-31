"""
Build all-position rookie/draft projection model v1.

This is additive. It does not overwrite the older Model 4 files in models/.

Outputs:
- data/derived/rookie_model_v1_training.csv
- data/derived/rookie_model_v1_backtest.csv
- data/derived/rookie_model_v1_2026_projections.csv
- data/reports/rookie_model_v1.md
- data/reports/rookie_model_v1.json
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DERIVED = DATA / "derived"
REPORTS = DATA / "reports"
MODELS = ROOT / "models"

NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}

POSITION_GROUPS = {
    "QB": {"QB"},
    "RB": {"RB", "FB"},
    "WR_TE": {"WR", "TE"},
    "OL": {"C", "G", "T", "OT", "OG", "OL"},
    "DL_EDGE": {"DL", "DE", "DT", "NT", "EDGE", "IDL"},
    "LB": {"LB", "ILB", "OLB", "MLB", "WLB"},
    "DB": {"DB", "CB", "S", "FS", "SS", "NB"},
    "ST": {"K", "P", "LS"},
}

PFF_FILES = {
    "pass": DATA / "pff" / "ncaa_passing_summary.csv",
    "rush": DATA / "pff" / "ncaa_rushing_summary.csv",
    "rec": DATA / "pff" / "ncaa_receiving_summary.csv",
    "def": DATA / "pff" / "ncaa_defense_summary.csv",
    "prush": DATA / "pff" / "ncaa_defense_pass_rush.csv",
    "cov": DATA / "pff" / "ncaa_defense_coverage.csv",
    "block": DATA / "pff" / "ncaa_offense_blocking.csv",
}

CFBD_STATS = {
    ("passing", "YDS"): "cfbd_pass_yards_best",
    ("passing", "TD"): "cfbd_pass_td_best",
    ("passing", "INT"): "cfbd_pass_int_best",
    ("passing", "PCT"): "cfbd_pass_pct_best",
    ("passing", "YPA"): "cfbd_pass_ypa_best",
    ("rushing", "YDS"): "cfbd_rush_yards_best",
    ("rushing", "TD"): "cfbd_rush_td_best",
    ("rushing", "YPC"): "cfbd_rush_ypc_best",
    ("receiving", "YDS"): "cfbd_rec_yards_best",
    ("receiving", "REC"): "cfbd_receptions_best",
    ("receiving", "TD"): "cfbd_rec_td_best",
    ("receiving", "YPR"): "cfbd_ypr_best",
    ("interceptions", "INT"): "cfbd_def_int_best",
    ("interceptions", "YDS"): "cfbd_def_int_yards_best",
    ("kickReturns", "YDS"): "cfbd_kick_return_yards_best",
    ("kickReturns", "TD"): "cfbd_kick_return_td_best",
    ("puntReturns", "YDS"): "cfbd_punt_return_yards_best",
    ("puntReturns", "TD"): "cfbd_punt_return_td_best",
    ("kicking", "FGM"): "cfbd_fgm_best",
    ("punting", "YPP"): "cfbd_punt_ypp_best",
}


def read_csv(path: Path, **kwargs) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, low_memory=False, **kwargs)


def num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def normalize_name(value) -> str:
    text = "" if value is None else str(value).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    parts = [part for part in text.split() if part and part not in NAME_SUFFIXES]
    return " ".join(parts)


def position_group(pos) -> str:
    p = "" if pd.isna(pos) else str(pos).upper()
    for group, values in POSITION_GROUPS.items():
        if p in values:
            return group
    return "OTHER"


def height_to_inches(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    match = re.match(r"^(\d+)-(\d+)$", text)
    if match:
        return float(int(match.group(1)) * 12 + int(match.group(2)))
    try:
        value_float = float(text)
    except ValueError:
        return None
    if value_float > 100:
        return round(value_float / 2.54, 1)
    return value_float


def clean_gsis(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    return text


def draft_capital_prior(pick, round_) -> float:
    pick_num = pd.to_numeric(pick, errors="coerce")
    round_num = pd.to_numeric(round_, errors="coerce")
    if pd.notna(pick_num):
        return round(float(np.clip(79 - (pick_num / 9), 48, 78)), 1)
    if pd.notna(round_num):
        return round(float(np.clip(76 - ((round_num - 1) * 4.2), 48, 76)), 1)
    return 55.0


def add_identity_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["player_name_norm"] = out["player_name"].map(normalize_name)
    out["position_group_v1"] = out["position"].map(position_group)
    out["draft_round"] = num(out["draft_round"])
    out["draft_pick"] = num(out["draft_pick"])
    out["draft_year"] = num(out["draft_year"])
    out["age"] = num(out.get("age", pd.Series(np.nan, index=out.index)))
    out["is_top_32_pick"] = (out["draft_pick"] <= 32).astype(float)
    out["is_top_100_pick"] = (out["draft_pick"] <= 100).astype(float)
    return out


def aggregate_pff_file(path: Path, prefix: str, mapping: dict[str, str]) -> pd.DataFrame:
    df = read_csv(path)
    if df.empty or "player" not in df.columns:
        return pd.DataFrame()
    keep = ["player", "season", "player_game_count", "position", *mapping.keys()]
    keep = [col for col in keep if col in df.columns]
    df = df[keep].copy()
    df["player_name_norm"] = df["player"].map(normalize_name)
    for col in mapping:
        if col in df.columns:
            df[col] = num(df[col])
    rows = []
    for name, group in df.groupby("player_name_norm"):
        row = {"player_name_norm": name}
        row[f"{prefix}_seasons"] = int(num(group.get("season", pd.Series())).nunique())
        if "player_game_count" in group.columns:
            row[f"{prefix}_games_total"] = float(num(group["player_game_count"]).sum())
        for source, dest in mapping.items():
            if source not in group.columns:
                continue
            values = num(group[source]).dropna()
            if values.empty:
                continue
            row[dest] = float(values.max())
            row[f"{dest}_avg"] = float(values.mean())
        rows.append(row)
    return pd.DataFrame(rows)


def build_pff_features() -> pd.DataFrame:
    maps = {
        "pass": {
            "grades_offense": "pff_pass_offense_grade_best",
            "grades_pass": "pff_pass_grade_best",
            "attempts": "pff_pass_attempts_best",
            "yards": "pff_pass_yards_best",
            "touchdowns": "pff_pass_td_best",
            "interceptions": "pff_pass_int_best",
            "completion_percent": "pff_pass_completion_best",
            "ypa": "pff_pass_ypa_best",
            "btt_rate": "pff_btt_rate_best",
            "twp_rate": "pff_twp_rate_best",
        },
        "rush": {
            "attempts": "pff_rush_attempts_best",
            "yards": "pff_rush_yards_best",
            "touchdowns": "pff_rush_td_best",
            "ypa": "pff_rush_ypa_best",
            "fumbles": "pff_rush_fumbles_best",
        },
        "rec": {
            "receptions": "pff_receptions_best",
            "targets": "pff_targets_best",
            "yards": "pff_rec_yards_best",
            "touchdowns": "pff_rec_td_best",
            "caught_percent": "pff_catch_pct_best",
            "yards_per_reception": "pff_ypr_best",
        },
        "def": {
            "tackles": "pff_tackles_best",
            "assists": "pff_assists_best",
            "sacks": "pff_def_sacks_best",
            "hits": "pff_hits_best",
            "interceptions": "pff_def_int_best",
            "pass_break_ups": "pff_pbu_best",
            "forced_fumbles": "pff_forced_fumbles_best",
        },
        "prush": {
            "sacks": "pff_prush_sacks_best",
            "hits": "pff_prush_hits_best",
        },
        "cov": {
            "interceptions": "pff_cov_int_best",
            "touchdowns": "pff_cov_td_allowed_best",
        },
        "block": {},
    }
    features = pd.DataFrame()
    for prefix, path in PFF_FILES.items():
        part = aggregate_pff_file(path, f"pff_{prefix}", maps[prefix])
        if part.empty:
            continue
        features = part if features.empty else features.merge(part, on="player_name_norm", how="outer")
    return features


def build_cfbd_features() -> pd.DataFrame:
    path = DATA / "external" / "college" / "player_season_stats.csv"
    usecols = ["player", "category", "statType", "stat"]
    df = read_csv(path, usecols=usecols)
    if df.empty:
        return pd.DataFrame()
    df["feature"] = [
        CFBD_STATS.get((cat, stat))
        for cat, stat in zip(df["category"].astype(str), df["statType"].astype(str))
    ]
    df = df[df["feature"].notna()].copy()
    if df.empty:
        return pd.DataFrame()
    df["player_name_norm"] = df["player"].map(normalize_name)
    df["stat"] = num(df["stat"])
    pivot = (
        df.groupby(["player_name_norm", "feature"])["stat"]
        .max()
        .unstack("feature")
        .reset_index()
    )
    counts = df.groupby("player_name_norm")["feature"].nunique().rename("cfbd_feature_count").reset_index()
    return pivot.merge(counts, on="player_name_norm", how="left")


def build_recruiting_name_features() -> pd.DataFrame:
    path = DATA / "external" / "college" / "recruiting_players.csv"
    df = read_csv(path)
    if df.empty or "name" not in df.columns:
        return pd.DataFrame()
    df = df.copy()
    df["player_name_norm"] = df["name"].map(normalize_name)
    for col in ["year", "recruit_year", "ranking", "stars", "rating", "height", "weight"]:
        if col in df.columns:
            df[col] = num(df[col])
    sort_cols = [col for col in ["rating", "stars", "ranking"] if col in df.columns]
    ascending = [False if col != "ranking" else True for col in sort_cols]
    if sort_cols:
        df = df.sort_values(sort_cols, ascending=ascending, na_position="last")
    df = df.drop_duplicates("player_name_norm")
    rename = {
        "year": "recruiting_year_name",
        "recruit_year": "recruit_year_name",
        "ranking": "recruiting_ranking_name",
        "stars": "recruiting_stars_name",
        "rating": "recruiting_rating_name",
        "height": "recruiting_height_inches",
        "weight": "recruiting_weight",
        "committedTo": "recruiting_committed_to",
        "school": "recruiting_high_school",
        "position": "recruiting_position",
        "stateProvince": "recruiting_state",
    }
    keep = ["player_name_norm", *[col for col in rename if col in df.columns]]
    return df[keep].rename(columns=rename)


def fill_recruiting_from_name(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for target, source in [
        ("recruiting_stars", "recruiting_stars_name"),
        ("recruiting_rating", "recruiting_rating_name"),
        ("recruiting_ranking", "recruiting_ranking_name"),
        ("recruit_year", "recruit_year_name"),
    ]:
        if source not in out.columns:
            continue
        if target not in out.columns:
            out[target] = np.nan
        out[target] = out[target].combine_first(out[source])
    return out


def build_training_table() -> tuple[pd.DataFrame, dict]:
    draft = read_csv(DATA / "nflverse" / "nfl_draft_picks.csv")
    grades = read_csv(DERIVED / "internal_player_grades_v1.csv")
    combine = read_csv(MODELS / "combine_features.csv")
    recruiting = read_csv(MODELS / "recruiting_features.csv")
    ppa = read_csv(MODELS / "college_ppa_features.csv")
    pff = build_pff_features()
    cfbd = build_cfbd_features()
    recruiting_names = build_recruiting_name_features()

    required = [draft, grades]
    if any(df.empty for df in required):
        raise FileNotFoundError("Missing required draft or internal grade data.")

    df = draft.copy()
    df["gsis_id"] = df["gsis_id"].map(clean_gsis)
    df = df[df["gsis_id"].notna()].copy()
    df["player_name"] = df["pfr_player_name"].fillna(df.get("player_name"))
    df = df.rename(columns={"season": "draft_year", "round": "draft_round", "pick": "draft_pick"})
    df = add_identity_features(df)
    df["player_key"] = "gsis:" + df["gsis_id"].astype(str)

    grade_cols = [
        "player_key", "internal_grade_v1", "grade_bucket_v1",
        "grade_confidence_v1", "latest_graded_season_v1",
    ]
    df = df.merge(grades[[c for c in grade_cols if c in grades.columns]], on="player_key", how="inner")

    for feature_df in [combine, recruiting, ppa]:
        if feature_df.empty or "gsis_id" not in feature_df.columns:
            continue
        df = df.merge(feature_df, on="gsis_id", how="left", suffixes=("", "_feature"))

    for feature_df in [pff, cfbd]:
        if not feature_df.empty:
            df = df.merge(feature_df, on="player_name_norm", how="left")
    if not recruiting_names.empty:
        df = df.merge(recruiting_names, on="player_name_norm", how="left")
        df = fill_recruiting_from_name(df)

    if "ht" in df.columns:
        df["height_inches"] = df["ht"].map(height_to_inches)
    if "college" not in df.columns:
        df["college"] = None

    df["has_combine"] = df[["forty", "vertical", "broad_jump", "cone", "shuttle", "wt"]].notna().any(axis=1).astype(float)
    df["has_college_pff"] = df.filter(regex=r"^pff_").notna().any(axis=1).astype(float)
    df["has_cfbd"] = df.filter(regex=r"^cfbd_").notna().any(axis=1).astype(float)
    df["has_recruiting"] = df.get("recruiting_stars", pd.Series(np.nan, index=df.index)).notna().astype(float)
    df["target_internal_grade_v1"] = num(df["internal_grade_v1"])

    report = {
        "draft_rows_with_gsis": int(len(draft[draft["gsis_id"].notna()])),
        "training_rows_with_target": int(df["target_internal_grade_v1"].notna().sum()),
        "pff_feature_players": int(len(pff)),
        "cfbd_feature_players": int(len(cfbd)),
        "recruiting_name_feature_players": int(len(recruiting_names)),
        "combine_matches": int(df["has_combine"].sum()),
        "college_pff_matches": int(df["has_college_pff"].sum()),
        "cfbd_matches": int(df["has_cfbd"].sum()),
        "recruiting_matches": int(df["has_recruiting"].sum()),
    }
    return df, report


def feature_columns(df: pd.DataFrame) -> tuple[list[str], list[str]]:
    excluded = {
        "gsis_id", "pfr_player_id", "cfb_id", "pfr_id", "player_key",
        "player_name", "pfr_player_name", "player_name_norm", "team",
        "draft_team", "college", "combine_school", "target_internal_grade_v1",
        "internal_grade_v1", "grade_bucket_v1", "grade_confidence_v1",
        "latest_graded_season_v1", "ht", "sources", "source",
    }
    numeric = []
    categorical = ["position", "position_group_v1", "category", "side"]
    for col in df.columns:
        if col in excluded or col in categorical:
            continue
        if pd.api.types.is_numeric_dtype(df[col]) or col.startswith(("pff_", "cfbd_")):
            numeric.append(col)
    categorical = [col for col in categorical if col in df.columns]
    return sorted(set(numeric)), categorical


def prepare_matrix(
    df: pd.DataFrame,
    numeric_cols: list[str],
    categorical_cols: list[str],
    medians: pd.Series | None = None,
    columns: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    x_num = df.reindex(columns=numeric_cols).apply(pd.to_numeric, errors="coerce")
    if medians is None:
        medians = x_num.median(numeric_only=True).fillna(0)
    x_num = x_num.fillna(medians).fillna(0)
    x_cat = df.reindex(columns=categorical_cols).fillna("UNKNOWN").astype(str)
    x = pd.concat([x_num, pd.get_dummies(x_cat, prefix=categorical_cols)], axis=1)
    if columns is not None:
        x = x.reindex(columns=columns, fill_value=0)
    return x, medians, list(x.columns)


def fit_model(train_df: pd.DataFrame) -> tuple[RandomForestRegressor, list[str], list[str], pd.Series, list[str]]:
    numeric_cols, categorical_cols = feature_columns(train_df)
    x, medians, columns = prepare_matrix(train_df, numeric_cols, categorical_cols)
    y = train_df["target_internal_grade_v1"]
    model = RandomForestRegressor(
        n_estimators=350,
        max_depth=12,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(x, y)
    return model, numeric_cols, categorical_cols, medians, columns


def backtest(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    valid = df.dropna(subset=["target_internal_grade_v1", "draft_year"]).copy()
    train = valid[valid["draft_year"] <= 2020].copy()
    test = valid[valid["draft_year"] >= 2021].copy()
    if train.empty or test.empty:
        return pd.DataFrame(), {"error": "insufficient train/test rows"}

    model, numeric_cols, categorical_cols, medians, columns = fit_model(train)
    x_test, _, _ = prepare_matrix(test, numeric_cols, categorical_cols, medians=medians, columns=columns)
    test["projected_internal_grade_v1"] = model.predict(x_test).round(1)
    test["projection_error"] = (test["projected_internal_grade_v1"] - test["target_internal_grade_v1"]).round(1)

    baseline = train.groupby("draft_round")["target_internal_grade_v1"].median()
    global_median = float(train["target_internal_grade_v1"].median())
    test["draft_capital_baseline"] = test["draft_round"].map(baseline).fillna(global_median).round(1)
    test["baseline_error"] = (test["draft_capital_baseline"] - test["target_internal_grade_v1"]).round(1)

    y_true = test["target_internal_grade_v1"]
    y_pred = test["projected_internal_grade_v1"]
    baseline_pred = test["draft_capital_baseline"]
    actual_top = y_true >= y_true.quantile(0.8)
    pred_top = y_pred >= y_pred.quantile(0.8)
    baseline_top = baseline_pred >= baseline_pred.quantile(0.8)
    metrics = {
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "holdout_years": sorted(num(test["draft_year"]).dropna().astype(int).unique().tolist()),
        "model_mae": round(float(mean_absolute_error(y_true, y_pred)), 3),
        "baseline_mae": round(float(mean_absolute_error(y_true, baseline_pred)), 3),
        "model_r2": round(float(r2_score(y_true, y_pred)), 3),
        "baseline_r2": round(float(r2_score(y_true, baseline_pred)), 3),
        "model_spearman": round(float(y_true.corr(y_pred, method="spearman")), 3),
        "baseline_spearman": round(float(y_true.corr(baseline_pred, method="spearman")), 3),
        "model_top_quintile_hit_rate": round(float((actual_top & pred_top).sum() / max(pred_top.sum(), 1)), 3),
        "baseline_top_quintile_hit_rate": round(float((actual_top & baseline_top).sum() / max(baseline_top.sum(), 1)), 3),
    }
    keep = [
        "player_name", "position", "position_group_v1", "draft_year",
        "draft_round", "draft_pick", "college", "target_internal_grade_v1",
        "projected_internal_grade_v1", "projection_error",
        "draft_capital_baseline", "baseline_error", "has_combine",
        "has_college_pff", "has_cfbd", "has_recruiting",
    ]
    return test[[c for c in keep if c in test.columns]].sort_values("draft_pick"), metrics


def build_2026_projection_source() -> pd.DataFrame:
    path = DERIVED / "2026_preview" / "20260523_233358" / "rookies_candidate_2026_draft_preview.csv"
    candidates = read_csv(path)
    if candidates.empty:
        return pd.DataFrame()
    df = candidates.copy()
    # The preview file keeps both mock/candidate fields and nflverse-style
    # draft fields. Use the explicit candidate order for this projection.
    if "round" in df.columns:
        df["draft_round"] = df["round"]
    if "pick" in df.columns:
        df["draft_pick"] = df["pick"]
    df["draft_year"] = 2026
    df = add_identity_features(df)
    if "ht" in df.columns:
        df["height_inches"] = df["ht"].map(height_to_inches)

    pff = build_pff_features()
    cfbd = build_cfbd_features()
    recruiting_names = build_recruiting_name_features()
    for feature_df in [pff, cfbd]:
        if not feature_df.empty:
            df = df.merge(feature_df, on="player_name_norm", how="left")
    if not recruiting_names.empty:
        df = df.merge(recruiting_names, on="player_name_norm", how="left")
        df = fill_recruiting_from_name(df)

    df["has_combine"] = df[["forty", "vertical", "broad_jump", "cone", "shuttle", "wt"]].notna().any(axis=1).astype(float)
    df["has_college_pff"] = df.filter(regex=r"^pff_").notna().any(axis=1).astype(float)
    df["has_cfbd"] = df.filter(regex=r"^cfbd_").notna().any(axis=1).astype(float)
    df["has_recruiting"] = df.get("recruiting_stars", pd.Series(np.nan, index=df.index)).notna().astype(float)
    return df


def project_2026(train_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    source = build_2026_projection_source()
    if source.empty:
        return pd.DataFrame(), {"error": "missing 2026 candidate draft preview"}

    train_valid = train_df.dropna(subset=["target_internal_grade_v1"]).copy()
    model, numeric_cols, categorical_cols, medians, columns = fit_model(train_valid)
    x_proj, _, _ = prepare_matrix(source, numeric_cols, categorical_cols, medians=medians, columns=columns)
    source["raw_model_internal_grade_v1"] = model.predict(x_proj).round(1)
    source["draft_capital_prior_v1"] = source.apply(
        lambda row: draft_capital_prior(row.get("draft_pick"), row.get("draft_round")),
        axis=1,
    )

    group_stats = train_valid.groupby("position_group_v1")["target_internal_grade_v1"].agg(["count", "median"])
    unreliable_groups = group_stats[(group_stats["count"] < 100) | (group_stats["median"] < 25)].index.tolist()
    source["projection_basis_v1"] = "model_plus_draft_capital"
    source["projected_internal_grade_v1"] = (
        source["raw_model_internal_grade_v1"] * 0.75
        + source["draft_capital_prior_v1"] * 0.25
    ).round(1)
    unreliable_mask = source["position_group_v1"].isin(unreliable_groups)
    source.loc[unreliable_mask, "projected_internal_grade_v1"] = source.loc[unreliable_mask, "draft_capital_prior_v1"]
    source.loc[unreliable_mask, "projection_basis_v1"] = "draft_capital_prior_unreliable_position_target"

    coverage_cols = ["has_combine", "has_college_pff", "has_cfbd", "has_recruiting"]
    source["available_feature_families_v1"] = source[coverage_cols].sum(axis=1).astype(int)
    source["projection_confidence_v1"] = np.select(
        [
            (source["available_feature_families_v1"] >= 3) & (source["draft_pick"] <= 100),
            source["available_feature_families_v1"] >= 2,
            source["available_feature_families_v1"] >= 1,
        ],
        ["medium", "medium", "low"],
        default="low",
    )
    source.loc[unreliable_mask, "projection_confidence_v1"] = "low"
    source["missing_feature_families_v1"] = source.apply(
        lambda row: "|".join(col.replace("has_", "") for col in coverage_cols if not bool(row.get(col))),
        axis=1,
    )
    source["model_version"] = "rookie_model_v1"
    source["warning"] = (
        "2026 prospect projection from local preview/mock draft context. "
        "This is not final NFL roster truth."
    )
    source.loc[unreliable_mask, "warning"] = (
        "2026 prospect projection from local preview/mock draft context. "
        "Position target coverage is unreliable, so v1 uses draft-capital prior."
    )
    report = {
        "projection_rows": int(len(source)),
        "with_college_pff_features": int(source["has_college_pff"].sum()),
        "with_cfbd_features": int(source["has_cfbd"].sum()),
        "with_combine_features": int(source["has_combine"].sum()),
        "with_recruiting_features": int(source["has_recruiting"].sum()),
        "medium_confidence_rows": int((source["projection_confidence_v1"] == "medium").sum()),
        "unreliable_position_target_groups": unreliable_groups,
        "rows_using_draft_capital_prior": int(unreliable_mask.sum()),
    }
    keep = [
        "player_name", "position", "position_group_v1", "team", "draft_year",
        "draft_round", "draft_pick", "college", "projected_internal_grade_v1",
        "raw_model_internal_grade_v1", "draft_capital_prior_v1",
        "projection_basis_v1", "projection_confidence_v1", "available_feature_families_v1",
        "missing_feature_families_v1", "has_combine", "has_college_pff",
        "has_cfbd", "has_recruiting", "recruiting_stars", "recruiting_rating",
        "recruiting_ranking", "forty", "vertical", "broad_jump", "cone", "shuttle",
        "wt", "height_inches", "model_version", "warning",
    ]
    return source[[c for c in keep if c in source.columns]].sort_values(
        ["projected_internal_grade_v1", "draft_pick"],
        ascending=[False, True],
    ), report


def write_report(training_report: dict, backtest_metrics: dict, projection_report: dict) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "model_version": "rookie_model_v1",
        "training": training_report,
        "backtest": backtest_metrics,
        "projection_2026": projection_report,
        "notes": [
            "All outputs are additive and do not replace Model 4.",
            "Target is Internal Grade v1, so the model learns this project's current player-value definition.",
            "Historical draft-pick rows are official/local through 2024.",
            "2026 rows are candidate/prospect preview context, not final NFL truth.",
            "Features intentionally avoid NFL career outcomes from nfl_draft_picks to prevent leakage.",
        ],
    }
    (REPORTS / "rookie_model_v1.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Rookie/Draft Model v1",
        "",
        "All-position rookie projection model trained against Internal Grade v1.",
        "",
        "## Training Coverage",
        "",
    ]
    for key, value in training_report.items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Backtest", ""])
    for key, value in backtest_metrics.items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## 2026 Projection Coverage", ""])
    for key, value in projection_report.items():
        lines.append(f"- {key}: {value}")
    lines.extend([
        "",
        "## Honesty Notes",
        "",
        "- This is v1 signal, not a finished scouting department.",
        "- The 2026 class uses preview/mock context and must stay labeled that way.",
        "- Output confidence is capped because current public prospect data is incomplete.",
        "- The model avoids NFL career outcome columns from draft data so it does not leak the answer.",
    ])
    (REPORTS / "rookie_model_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    DERIVED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    training, training_report = build_training_table()
    backtest_df, backtest_metrics = backtest(training)
    projection_df, projection_report = project_2026(training)

    training_out_cols = [
        "player_key", "player_name", "position", "position_group_v1",
        "draft_year", "draft_round", "draft_pick", "college",
        "target_internal_grade_v1", "grade_bucket_v1", "grade_confidence_v1",
        "has_combine", "has_college_pff", "has_cfbd", "has_recruiting",
    ]
    training[[c for c in training_out_cols if c in training.columns]].to_csv(
        DERIVED / "rookie_model_v1_training.csv",
        index=False,
    )
    backtest_df.to_csv(DERIVED / "rookie_model_v1_backtest.csv", index=False)
    projection_df.to_csv(DERIVED / "rookie_model_v1_2026_projections.csv", index=False)
    write_report(training_report, backtest_metrics, projection_report)

    print("rookie_model_v1 complete")
    print(json.dumps({
        "training_rows": training_report.get("training_rows_with_target"),
        "backtest_rows": backtest_metrics.get("test_rows"),
        "model_mae": backtest_metrics.get("model_mae"),
        "baseline_mae": backtest_metrics.get("baseline_mae"),
        "projection_rows": projection_report.get("projection_rows"),
    }, indent=2))


if __name__ == "__main__":
    main()
