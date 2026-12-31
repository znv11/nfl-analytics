"""
Model 4: Rookie / Young Player Projection
Predicts avg PFF grade in NFL years 1-3 using draft-time signals.
"""

import os
import pickle
import warnings

import matplotlib.pyplot as plt
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import cross_val_score

warnings.filterwarnings("ignore")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)


def p(path):
    return os.path.join(ROOT, path)


print("Loading data...")
master = pd.read_csv(p("data/master/NFL_Master_v4.csv"), low_memory=False)
master["season"] = pd.to_numeric(master["season"], errors="coerce")
master = master.dropna(subset=["season"])
master["season"] = master["season"].astype(int)

ndp = pd.read_csv(p("data/nflverse/nfl_draft_picks.csv"))
rec_feat = pd.read_csv(p("models/recruiting_features.csv"))
college_feat = pd.read_csv(p("models/college_ppa_features.csv"))
combine_feat = pd.read_csv(p("models/combine_features.csv"))
players_meta = pd.read_csv(
    p("data/nflverse/players_metadata.csv"),
    usecols=["gsis_id", "birth_date"],
)

# ── Target: avg PFF grade in NFL years 1-3 ──────────────────────────────────
# Normalize RB variants before filtering
master["position"] = master["position"].replace({"HB": "RB", "FB": "RB"})
SKILL_POS = ["QB", "WR", "RB", "TE"]

early = master[
    master["years_exp"].isin([1, 2, 3])
    & master["position"].isin(SKILL_POS)
    & master["pff_off_grades_offense"].notna()
].copy()

target = (
    early.groupby("player_id")
    .agg(
        avg_nfl_grade_yr1_3=("pff_off_grades_offense", "mean"),
        early_seasons=("season", "count"),
        pos_model=("position", "first"),
        player_name=("player_name", "first"),
        entry_season=("season", "min"),
    )
    .reset_index()
    .rename(columns={"player_id": "gsis_id"})
)
print(f"Players with early-career target: {len(target):,}")
print(target["pos_model"].value_counts().to_string())

# ── Draft-time features ───────────────────────────────────────────────────────
ndp_clean = ndp[["gsis_id", "season", "round", "pick", "position", "age"]].copy()
ndp_clean = ndp_clean.rename(columns={
    "season": "draft_year",
    "round": "draft_round",
    "pick": "draft_pick",
    "age": "age_at_draft",
})
ndp_clean["draft_pick"] = pd.to_numeric(ndp_clean["draft_pick"], errors="coerce")
ndp_clean["age_at_draft"] = pd.to_numeric(ndp_clean["age_at_draft"], errors="coerce")

# Supplement age from metadata DOB
players_meta["birth_date"] = pd.to_datetime(players_meta["birth_date"], errors="coerce")
ndp_clean = ndp_clean.merge(players_meta, on="gsis_id", how="left")
ndp_clean["age_computed"] = (
    pd.to_datetime(ndp_clean["draft_year"].astype(str) + "-09-01")
    - ndp_clean["birth_date"]
).dt.days / 365.25
ndp_clean["age_at_draft"] = ndp_clean["age_at_draft"].fillna(ndp_clean["age_computed"])

df = target.merge(
    ndp_clean[["gsis_id", "draft_year", "draft_round", "draft_pick", "age_at_draft"]],
    on="gsis_id",
    how="left",
)
df = df.merge(
    rec_feat[["gsis_id", "recruiting_stars", "recruiting_rating", "recruiting_ranking"]],
    on="gsis_id",
    how="left",
)
df = df.merge(
    college_feat[[
        "gsis_id", "preDraftGrade", "college_ppa_avg", "college_ppa_best",
        "college_ppa_pass_avg", "college_ppa_rush_avg",
    ]],
    on="gsis_id",
    how="left",
)
df = df.merge(
    combine_feat[["gsis_id", "forty", "vertical", "broad_jump"]],
    on="gsis_id",
    how="left",
)

pos_map = {"QB": 0, "RB": 1, "WR": 2, "TE": 3}
df["pos_encoded"] = df["pos_model"].map(pos_map).fillna(2).astype(int)
df = df[df["draft_round"].notna()].copy()

print(f"\nTraining rows: {len(df):,}")
print("Feature fill rates:")
FEATURES = [
    "draft_round", "draft_pick", "age_at_draft", "pos_encoded",
    "recruiting_stars", "recruiting_rating", "recruiting_ranking",
    "preDraftGrade", "college_ppa_avg", "college_ppa_best",
    "college_ppa_pass_avg", "college_ppa_rush_avg",
    "forty", "vertical", "broad_jump",
]
for c in FEATURES:
    fill = df[c].notna().mean()
    print(f"  {c}: {fill:.1%}")

# ── Impute ───────────────────────────────────────────────────────────────────
df_model = df[FEATURES + [
    "avg_nfl_grade_yr1_3", "gsis_id", "player_name", "pos_model", "entry_season"
]].copy()

sparse_feats = [
    "recruiting_stars", "recruiting_rating", "recruiting_ranking",
    "preDraftGrade", "college_ppa_avg", "college_ppa_best",
    "college_ppa_pass_avg", "college_ppa_rush_avg",
    "forty", "vertical", "broad_jump",
]
for col in sparse_feats:
    df_model[col] = df_model.groupby("pos_model")[col].transform(
        lambda x: x.fillna(x.median())
    )
for col in FEATURES:
    if df_model[col].isna().any():
        df_model[col] = df_model[col].fillna(df_model[col].median())

X = df_model[FEATURES]
y = df_model["avg_nfl_grade_yr1_3"]

# ── Train/test split: hold out 2022+ entry seasons ───────────────────────────
train_mask = df_model["entry_season"] < 2022
test_mask = ~train_mask
print(f"\nTrain: {train_mask.sum():,} | Test: {test_mask.sum():,}")

model = xgb.XGBRegressor(
    n_estimators=300,
    max_depth=4,
    learning_rate=0.05,
    subsample=0.8,
    colsample_bytree=0.8,
    min_child_weight=5,
    random_state=42,
    verbosity=0,
)
model.fit(X[train_mask], y[train_mask])

y_pred_test = model.predict(X[test_mask])
mae = mean_absolute_error(y[test_mask], y_pred_test)
r2 = r2_score(y[test_mask], y_pred_test)
print(f"\nTest MAE: {mae:.2f} PFF grade points")
print(f"Test R2: {r2:.3f}")

cv_scores = cross_val_score(
    model, X[train_mask], y[train_mask], cv=5, scoring="neg_mean_absolute_error"
)
print(f"5-fold CV MAE: {-cv_scores.mean():.2f} +/- {cv_scores.std():.2f}")

# ── Feature importance ────────────────────────────────────────────────────────
importances = pd.Series(model.feature_importances_, index=FEATURES)
importances_sorted = importances.sort_values(ascending=True)

fig, ax = plt.subplots(figsize=(8, 6))
importances_sorted.plot(kind="barh", ax=ax, color="steelblue")
ax.set_title("Model 4: Rookie Projection — Feature Importance")
ax.set_xlabel("Importance")
plt.tight_layout()
plt.savefig(p("models/model4_feature_importance.png"), dpi=120)
plt.close()

print("\nFeature importance (top to bottom):")
for feat, imp in importances.sort_values(ascending=False).items():
    print(f"  {feat}: {imp:.4f} ({imp*100:.1f}%)")

# ── Projections for all drafted skill-pos players ────────────────────────────
pos_remap = {
    "QB": "QB", "WR": "WR", "RB": "RB", "TE": "TE",
    "FB": "RB", "HB": "RB",
}
ndp_skill = ndp[ndp["position"].map(pos_remap).notna()].copy()
ndp_skill["pos_model"] = ndp_skill["position"].map(pos_remap)
ndp_skill = ndp_skill.rename(columns={
    "season": "draft_year", "round": "draft_round",
    "pick": "draft_pick", "age": "age_at_draft",
})
ndp_skill["draft_pick"] = pd.to_numeric(ndp_skill["draft_pick"], errors="coerce")
ndp_skill["age_at_draft"] = pd.to_numeric(ndp_skill["age_at_draft"], errors="coerce")

proj = ndp_skill[[
    "gsis_id", "pfr_player_name", "pos_model",
    "draft_year", "draft_round", "draft_pick", "age_at_draft",
]].rename(columns={"pfr_player_name": "player_name"})

proj = proj.merge(
    rec_feat[["gsis_id", "recruiting_stars", "recruiting_rating", "recruiting_ranking"]],
    on="gsis_id", how="left",
)
proj = proj.merge(
    college_feat[[
        "gsis_id", "preDraftGrade", "college_ppa_avg", "college_ppa_best",
        "college_ppa_pass_avg", "college_ppa_rush_avg",
    ]],
    on="gsis_id", how="left",
)
proj = proj.merge(
    combine_feat[["gsis_id", "forty", "vertical", "broad_jump"]],
    on="gsis_id", how="left",
)
proj["pos_encoded"] = proj["pos_model"].map(pos_map).fillna(2).astype(int)
proj = proj.dropna(subset=["draft_round"])

for col in sparse_feats:
    if col in proj.columns:
        proj[col] = proj.groupby("pos_model")[col].transform(
            lambda x: x.fillna(x.median())
        )
for col in FEATURES:
    if proj[col].isna().any():
        proj[col] = proj[col].fillna(proj[col].median())

proj["projected_yr1_3_grade"] = model.predict(proj[FEATURES])

print(f"\nProjections generated: {len(proj):,}")
print("\nTop 15 all-time projected rookies (skill pos):")
top = proj.nlargest(15, "projected_yr1_3_grade")[
    ["player_name", "pos_model", "draft_year", "draft_round",
     "recruiting_stars", "preDraftGrade", "projected_yr1_3_grade"]
]
print(top.to_string(index=False))

print("\n2022-2024 draft class top prospects:")
recent = proj[proj["draft_year"] >= 2022].sort_values(
    "projected_yr1_3_grade", ascending=False
)
for pos in ["QB", "WR", "RB", "TE"]:
    pos_df = recent[recent["pos_model"] == pos].head(5)
    print(f"\n--- Top {pos} ---")
    print(pos_df[[
        "player_name", "draft_year", "draft_round",
        "preDraftGrade", "projected_yr1_3_grade",
    ]].to_string(index=False))

# ── Save ─────────────────────────────────────────────────────────────────────
with open(p("models/model4_rookie_projection.pkl"), "wb") as f:
    pickle.dump(model, f)
model.save_model(p("models/model4_rookie_projection.ubj"))

out_cols = [
    "gsis_id", "player_name", "pos_model", "draft_year",
    "draft_round", "draft_pick", "age_at_draft",
    "recruiting_stars", "preDraftGrade", "college_ppa_avg",
    "projected_yr1_3_grade",
]
proj[[c for c in out_cols if c in proj.columns]].sort_values(
    "projected_yr1_3_grade", ascending=False
).to_csv(p("models/model4_rookie_projections.csv"), index=False)

df_model["predicted_yr1_3_grade"] = model.predict(X)
df_model[[
    "gsis_id", "player_name", "pos_model", "entry_season",
    "avg_nfl_grade_yr1_3", "predicted_yr1_3_grade",
]].to_csv(p("models/model4_actuals_vs_predicted.csv"), index=False)

# Save metadata for the notebook/API to load
import json
meta = {
    "features": FEATURES,
    "mae": round(float(mae), 3),
    "r2": round(float(r2), 3),
    "train_n": int(train_mask.sum()),
    "test_n": int(test_mask.sum()),
    "pos_map": pos_map,
}
with open(p("models/model4_metadata.json"), "w") as f:
    json.dump(meta, f, indent=2)

print("\nSaved:")
print("  models/model4_rookie_projection.pkl")
print("  models/model4_rookie_projection.ubj")
print("  models/model4_rookie_projections.csv")
print("  models/model4_actuals_vs_predicted.csv")
print("  models/model4_metadata.json")
print("  models/model4_feature_importance.png")
print(f"\nFinal: MAE={mae:.2f}, R2={r2:.3f}, "
      f"train={train_mask.sum()}, test={test_mask.sum()}")
