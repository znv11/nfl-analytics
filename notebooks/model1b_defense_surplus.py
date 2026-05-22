# Script to generate the model1b notebook
import json

cells = []

def md(text, id):
    return {"cell_type":"markdown","id":id,"metadata":{},"source":[text]}

def code(source_lines, id):
    return {"cell_type":"code","execution_count":None,"id":id,"metadata":{},"outputs":[],"source":source_lines}

cells.append(md("""# Model 1b: Defensive Player Surplus Value

Same methodology as Model 1 (offensive surplus), extended to DL / LB / DB.

**Position-specific grades (from PFF defense_summary.csv):**
- CB / S → `grades_coverage_defense`  
- LB → `grades_defense`
- DI (interior DL) → `grades_defense`
- ED (edge rusher) → `grades_pass_rush_defense`

**WCS for defense:** No EPA equivalent → `pff_grade_z × snap_share × snap_cred`

**Linkage:** PFF player_id → crossref → gsis_id → contracts (cap_hit_m)

**Note:** OL excluded — PFF blocking grades don't link cleanly to gsis_id (ID system gap). Will be fixed in a future v5 rebuild.""", "cell-0"))

cells.append(code([
    "import os, warnings\n",
    "import pandas as pd\n",
    "import numpy as np\n",
    "import matplotlib\n",
    "matplotlib.use('Agg')\n",
    "import matplotlib.pyplot as plt\n",
    "warnings.filterwarnings('ignore')\n",
    "os.makedirs('../models', exist_ok=True)\n",
    "\n",
    "# ── Load PFF defense summary ───────────────────────────────────────────────\n",
    "def_s = pd.read_csv('../data/pff/defense_summary.csv', low_memory=False)\n",
    "crossref = pd.read_csv('../data/nflverse/player_ids_crossref.csv',\n",
    "    usecols=['gsis_id','pff_id'])\n",
    "crossref['pff_id'] = pd.to_numeric(crossref['pff_id'], errors='coerce')\n",
    "cont = pd.read_csv('../data/contracts/contracts_detailed.csv')\n",
    "\n",
    "print(f'Defense summary: {def_s.shape}')\n",
    "print(f'PFF positions: {def_s[\"position\"].value_counts().head(8).to_dict()}')\n",
    "print(f'Crossref pff_id fill: {crossref[\"pff_id\"].notna().mean():.1%}')\n",
], "cell-1"))

cells.append(code([
    "# ── Position mapping + grade selection ────────────────────────────────────\n",
    "# PFF positions → our model buckets + appropriate grade\n",
    "PFF_TO_MODEL = {'CB':'DB','S':'DB','ED':'DL','DI':'DL','LB':'LB'}\n",
    "GRADE_MAP    = {'CB':'grades_coverage_defense','S':'grades_coverage_defense',\n",
    "                'ED':'grades_pass_rush_defense','DI':'grades_defense','LB':'grades_defense'}\n",
    "\n",
    "# Keep only modeled positions, 2012-2024\n",
    "def_s = def_s[def_s['position'].isin(PFF_TO_MODEL)].copy()\n",
    "def_s['season'] = pd.to_numeric(def_s['season'], errors='coerce')\n",
    "def_s = def_s[def_s['season'].between(2012, 2024)].copy()\n",
    "def_s['pos_model'] = def_s['position'].map(PFF_TO_MODEL)\n",
    "\n",
    "# Build unified grade column using position-appropriate grade\n",
    "def_s['perf_grade'] = def_s.apply(\n",
    "    lambda r: r[GRADE_MAP[r['position']]] if GRADE_MAP[r['position']] in r.index else np.nan, axis=1\n",
    ")\n",
    "\n",
    "print(f'Rows after position filter: {len(def_s)}')\n",
    "print(f'perf_grade fill: {def_s[\"perf_grade\"].notna().mean():.1%}')\n",
    "print(def_s['pos_model'].value_counts())\n",
], "cell-2"))

cells.append(code([
    "# ── Link to gsis_id → cap data ────────────────────────────────────────────\n",
    "def_s['player_id_pff'] = pd.to_numeric(def_s['player_id'], errors='coerce')\n",
    "def_s = def_s.merge(\n",
    "    crossref.rename(columns={'pff_id':'player_id_pff'}),\n",
    "    on='player_id_pff', how='left'\n",
    ")\n",
    "print(f'gsis_id fill after crossref join: {def_s[\"gsis_id\"].notna().mean():.1%}')\n",
    "\n",
    "# Cap data per season from contracts_detailed\n",
    "cap = cont[['gsis_id','year','cap_number']].dropna(subset=['gsis_id','year','cap_number']).copy()\n",
    "cap.columns = ['gsis_id','season','cap_number']\n",
    "cap['season'] = pd.to_numeric(cap['season'], errors='coerce').dropna()\n",
    "cap = cap.dropna(subset=['season'])\n",
    "cap['season'] = cap['season'].astype(int)\n",
    "cap['cap_hit_m'] = cap['cap_number'].clip(lower=0)\n",
    "cap = cap.groupby(['gsis_id','season'])['cap_hit_m'].max().reset_index()\n",
    "\n",
    "def_s['season'] = def_s['season'].astype(int)\n",
    "df = def_s.merge(cap, on=['gsis_id','season'], how='left')\n",
    "\n",
    "print(f'cap_hit_m fill: {df[\"cap_hit_m\"].notna().mean():.1%}')\n",
    "print(f'Rows with both grade + cap: {(df[\"perf_grade\"].notna() & df[\"cap_hit_m\"].notna()).sum()}')\n",
], "cell-3"))

cells.append(code([
    "# ── Snap credibility ──────────────────────────────────────────────────────\n",
    "FULL_CREDIT_SNAPS = 400\n",
    "\n",
    "# Defense snap count: snap_counts_defense column in defense_summary\n",
    "snap_col = 'snap_counts_defense' if 'snap_counts_defense' in df.columns else None\n",
    "if snap_col is None:\n",
    "    # Try alternate names\n",
    "    for c in df.columns:\n",
    "        if 'snap' in c.lower() and 'def' in c.lower() and 'count' in c.lower():\n",
    "            snap_col = c\n",
    "            break\n",
    "\n",
    "if snap_col:\n",
    "    df['total_snaps'] = pd.to_numeric(df[snap_col], errors='coerce').fillna(0)\n",
    "else:\n",
    "    # Estimate from player_game_count × avg snaps/game (~40 for defenders)\n",
    "    df['total_snaps'] = pd.to_numeric(df.get('player_game_count', pd.Series(0)), errors='coerce').fillna(0) * 40\n",
    "\n",
    "df['snap_cred'] = (df['total_snaps'] / FULL_CREDIT_SNAPS).clip(0, 1)\n",
    "\n",
    "# snap_share: fraction of team's defensive snaps (use total_snaps / season max)\n",
    "df['snap_share'] = df.groupby(['season','pos_model'])['total_snaps'].transform(\n",
    "    lambda x: x / x.quantile(0.95).clip(min=1)\n",
    ").clip(0, 1)\n",
    "\n",
    "print(f'Snap col used: {snap_col}')\n",
    "print(df['snap_cred'].describe().round(3))\n",
], "cell-4"))

cells.append(code([
    "# ── WCS for defense (PFF-grade only, no EPA equivalent) ───────────────────\n",
    "df['pff_z'] = df.groupby(['pos_model','season'])['perf_grade'].transform(\n",
    "    lambda x: (x - x.mean()) / (x.std() + 1e-9)\n",
    ")\n",
    "df['wcs'] = df['pff_z'] * df['snap_share'] * df['snap_cred']\n",
    "\n",
    "print('WCS distribution:')\n",
    "print(df['wcs'].describe().round(3))\n",
    "\n",
    "# Draft data from contracts\n",
    "draft_info = cont[['gsis_id','draft_year','draft_round','draft_overall']].dropna(subset=['gsis_id']).copy()\n",
    "draft_info = draft_info.drop_duplicates('gsis_id')\n",
    "df = df.merge(draft_info, on='gsis_id', how='left')\n",
    "\n",
    "# Years experience from draft year\n",
    "df['years_exp'] = df['season'] - pd.to_numeric(df['draft_year'], errors='coerce')\n",
    "df['years_exp'] = df['years_exp'].clip(0, 20)\n",
    "\n",
    "# Contract year flag: is this the last year of their deal?\n",
    "# Approximate: check if they have a new cap_hit next season\n",
    "df['is_contract_year'] = 0  # placeholder — enriched below if possible\n",
    "\n",
    "print(f'years_exp fill: {df[\"years_exp\"].notna().mean():.1%}')\n",
    "print(f'draft_round fill: {df[\"draft_overall\"].notna().mean():.1%}')\n",
], "cell-5"))

cells.append(code([
    "# ── Join injury + contract structure features ──────────────────────────────\n",
    "inj_feat = pd.read_csv('../models/injury_features.csv')\n",
    "inj_feat['season'] = inj_feat['season'].astype(int)\n",
    "df = df.merge(\n",
    "    inj_feat.rename(columns={'gsis_id':'gsis_id'}),\n",
    "    left_on=['gsis_id','season'], right_on=['gsis_id','season'], how='left'\n",
    ")\n",
    "df['games_missed_avg']      = df['games_missed_avg'].fillna(0)\n",
    "df['inj_report_rate_prior'] = df['inj_report_rate_prior'].fillna(0)\n",
    "\n",
    "cont_feat = pd.read_csv('../models/contract_features.csv')\n",
    "cont_feat['season'] = pd.to_numeric(cont_feat['season'], errors='coerce')\n",
    "cont_feat = cont_feat.dropna(subset=['season'])\n",
    "cont_feat['season'] = cont_feat['season'].astype(int)\n",
    "df = df.merge(\n",
    "    cont_feat[['gsis_id','season','guaranteed_pct']],\n",
    "    on=['gsis_id','season'], how='left'\n",
    ")\n",
    "df['guaranteed_pct'] = df['guaranteed_pct'].fillna(0)\n",
    "\n",
    "# Age from birth_date in crossref or metadata\n",
    "meta = pd.read_csv('../data/nflverse/players_metadata.csv', usecols=['gsis_id','birth_date'])\n",
    "meta['birth_date'] = pd.to_datetime(meta['birth_date'], errors='coerce')\n",
    "df = df.merge(meta, on='gsis_id', how='left')\n",
    "df['season_date'] = pd.to_datetime(df['season'].astype(str) + '-09-01', errors='coerce')\n",
    "df['age'] = (df['season_date'] - df['birth_date']).dt.days / 365.25\n",
    "\n",
    "print(f'age fill: {df[\"age\"].notna().mean():.1%}')\n",
    "print(f'guaranteed_pct fill: {df[\"guaranteed_pct\"].notna().mean():.1%}')\n",
    "print(f'games_missed_avg fill: {df[\"games_missed_avg\"].notna().mean():.1%}')\n",
], "cell-6"))

cells.append(code([
    "# ── Feature engineering ────────────────────────────────────────────────────\n",
    "from sklearn.preprocessing import LabelEncoder\n",
    "\n",
    "le = LabelEncoder()\n",
    "df['pos_encoded'] = le.fit_transform(df['pos_model'])\n",
    "\n",
    "# Median impute within position group\n",
    "for col in ['draft_round','draft_overall','years_exp','age']:\n",
    "    if col in df.columns:\n",
    "        df[col] = df.groupby('pos_model')[col].transform(lambda x: x.fillna(x.median()))\n",
    "\n",
    "FEATURES = [\n",
    "    'wcs',\n",
    "    'snap_cred',\n",
    "    'pos_encoded',\n",
    "    'snap_share',\n",
    "    'years_exp',\n",
    "    'draft_round',\n",
    "    'draft_overall',\n",
    "    'age',\n",
    "    'games_missed_avg',\n",
    "    'inj_report_rate_prior',\n",
    "    'guaranteed_pct',\n",
    "    'is_contract_year',\n",
    "]\n",
    "TARGET = 'cap_hit_m'\n",
    "\n",
    "# Base filter: cap + grade non-null, 2015+ (contracts more complete)\n",
    "model_df = df[\n",
    "    df['cap_hit_m'].notna() &\n",
    "    df['perf_grade'].notna() &\n",
    "    df['season'].between(2015, 2024)\n",
    "].dropna(subset=FEATURES + [TARGET]).copy()\n",
    "\n",
    "print(f'Model rows: {len(model_df)}')\n",
    "print(model_df['pos_model'].value_counts())\n",
    "print(f'Cap range: ${model_df[TARGET].min():.1f}M – ${model_df[TARGET].max():.1f}M')\n",
], "cell-7"))

cells.append(code([
    "# ── Train / Val / Test ─────────────────────────────────────────────────────\n",
    "import xgboost as xgb\n",
    "from sklearn.metrics import mean_absolute_error, r2_score\n",
    "\n",
    "train = model_df[model_df['season'] <= 2020]\n",
    "val   = model_df[model_df['season'] == 2021]\n",
    "test  = model_df[model_df['season'] >= 2022]\n",
    "\n",
    "model = xgb.XGBRegressor(\n",
    "    n_estimators=400, max_depth=4, learning_rate=0.05,\n",
    "    subsample=0.8, colsample_bytree=0.8,\n",
    "    reg_alpha=1.0, reg_lambda=2.0,\n",
    "    random_state=42, n_jobs=-1, verbosity=0,\n",
    "    early_stopping_rounds=30,\n",
    ")\n",
    "model.fit(\n",
    "    train[FEATURES], train[TARGET],\n",
    "    eval_set=[(val[FEATURES], val[TARGET])],\n",
    "    verbose=100\n",
    ")\n",
    "\n",
    "for label, split in [('Train',train),('Val',val),('Test',test)]:\n",
    "    pred = model.predict(split[FEATURES])\n",
    "    mae = mean_absolute_error(split[TARGET], pred)\n",
    "    r2  = r2_score(split[TARGET], pred)\n",
    "    print(f'{label:<6} | MAE: ${mae:.2f}M | R²: {r2:.3f}')\n",
], "cell-8"))

cells.append(code([
    "# ── Feature importance ─────────────────────────────────────────────────────\n",
    "importance = pd.Series(model.feature_importances_, index=FEATURES).sort_values(ascending=False)\n",
    "print('=== WHAT PREDICTS DEFENSIVE CAP HITS ===')\n",
    "print(importance.round(4).to_string())\n",
    "\n",
    "fig, ax = plt.subplots(figsize=(8, 5))\n",
    "importance.sort_values().plot(kind='barh', ax=ax, color='#2ecc71')\n",
    "ax.set_title('What Predicts Defensive Player Cap Hits?', fontsize=11)\n",
    "ax.set_xlabel('XGBoost Gain')\n",
    "plt.tight_layout()\n",
    "plt.savefig('../models/model1b_feature_importance.png', dpi=150)\n",
    "plt.close()\n",
    "print('Saved feature importance chart')\n",
], "cell-9"))

cells.append(code([
    "# ── Surplus + credibility tiers ────────────────────────────────────────────\n",
    "model_df['predicted_cap_m'] = model.predict(model_df[FEATURES])\n",
    "model_df['surplus_m'] = model_df['predicted_cap_m'] - model_df['cap_hit_m']\n",
    "\n",
    "model_df['cred_tier'] = pd.cut(model_df['snap_cred'],\n",
    "    bins=[0, 0.25, 0.75, 1.01],\n",
    "    labels=['Low (<25%: 1-4 games)','Medium (25-75%: partial season)','High (>75%: full season)'])\n",
    "\n",
    "# Use player name from defense_summary if available\n",
    "name_col = 'player' if 'player' in model_df.columns else None\n",
    "\n",
    "print('=== TOP 15 UNDERVALUED DEFENSIVE PLAYERS (High confidence, all seasons) ===')\n",
    "high_conf = model_df[model_df['cred_tier']=='High (>75%: full season)']\n",
    "show_cols = [c for c in [name_col,'pos_model','season','cap_hit_m','surplus_m','perf_grade','snap_cred','age'] if c and c in model_df.columns]\n",
    "print(high_conf.nlargest(15,'surplus_m')[show_cols].to_string(index=False))\n",
], "cell-10"))

cells.append(code([
    "# ── 2024 rankings ──────────────────────────────────────────────────────────\n",
    "r2024 = model_df[model_df['season']==2024].copy()\n",
    "print(f'2024 total: {len(r2024)}')\n",
    "print()\n",
    "\n",
    "for pos in ['DL','LB','DB']:\n",
    "    sub = r2024[r2024['pos_model']==pos]\n",
    "    high = sub[sub['cred_tier']=='High (>75%: full season)']\n",
    "    print(f'=== TOP 10 UNDERVALUED {pos}s (2024, high confidence) ===')\n",
    "    print(high.nlargest(10,'surplus_m')[show_cols].to_string(index=False))\n",
    "    print()\n",
], "cell-11"))

cells.append(code([
    "# ── Save ───────────────────────────────────────────────────────────────────\n",
    "import pickle\n",
    "\n",
    "save_cols = [c for c in [name_col,'gsis_id','pos_model','season','cap_hit_m',\n",
    "    'predicted_cap_m','surplus_m','perf_grade','wcs','snap_cred','cred_tier',\n",
    "    'age','years_exp','games_missed_avg','guaranteed_pct'] if c and c in model_df.columns]\n",
    "\n",
    "rankings = model_df.sort_values('surplus_m', ascending=False)[save_cols].reset_index(drop=True)\n",
    "rankings.index += 1\n",
    "rankings.to_csv('../models/model1b_defense_rankings.csv')\n",
    "\n",
    "r2024_out = r2024.sort_values('surplus_m', ascending=False)[save_cols].reset_index(drop=True)\n",
    "r2024_out.index += 1\n",
    "r2024_out.to_csv('../models/model1b_defense_rankings_2024.csv')\n",
    "\n",
    "with open('../models/model1b_defense_surplus.pkl','wb') as f:\n",
    "    pickle.dump(model, f)\n",
    "model.save_model('../models/model1b_defense_surplus.ubj')\n",
    "\n",
    "print(f'Saved {len(rankings)} rows → model1b_defense_rankings.csv')\n",
    "print(f'Saved {len(r2024_out)} rows → model1b_defense_rankings_2024.csv')\n",
    "print()\n",
    "print('='*55)\n",
    "print('MODEL 1b — DEFENSIVE SURPLUS SUMMARY')\n",
    "print('='*55)\n",
    "preds = model.predict(model_df[FEATURES])\n",
    "print(f'Overall MAE: ${mean_absolute_error(model_df[TARGET], preds):.2f}M')\n",
    "print(f'Overall R²:  {r2_score(model_df[TARGET], preds):.3f}')\n",
    "print(f'Positions: DL / LB / DB | OL: deferred (ID linkage fix needed)')\n",
    "print(f'Seasons: 2015–2024')\n",
], "cell-12"))

nb = {
    "nbformat": 4,
    "nbformat_minor": 5,
    "metadata": {"kernelspec": {"display_name": "Python 3","language": "python","name": "python3"},"language_info": {"name": "python","version": "3.10.14"}},
    "cells": cells
}

with open('/Users/zacheryvienneau/Desktop/Projects/sports-analytics/notebooks/model1b_defense_surplus.ipynb', 'w') as f:
    json.dump(nb, f, indent=1)
print('model1b_defense_surplus.ipynb written')
