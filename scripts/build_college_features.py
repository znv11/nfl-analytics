"""
Build college and recruiting features per NFL player:
  1. recruiting_features.csv  -- stars, rating, ranking per gsis_id
  2. college_ppa_features.csv -- avg/best college PPA + preDraftGrade per gsis_id
"""

import os
import re
import pandas as pd
from rapidfuzz import process, fuzz

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)


def p(path):
    return os.path.join(ROOT, path)


def normalize_name(s):
    if pd.isna(s):
        return ''
    s = str(s).lower().strip()
    s = re.sub(r"['\-\.]", '', s)
    s = re.sub(r'\s+', ' ', s)
    return s


def normalize_school(s):
    if pd.isna(s):
        return ''
    s = str(s).lower().strip()
    replacements = {
        'penn st': 'penn state',
        'ohio st': 'ohio state',
        'michigan st': 'michigan state',
        'florida st': 'florida state',
        'usc': 'southern california',
        'ole miss': 'mississippi',
        'pitt': 'pittsburgh',
        'miami (fl)': 'miami',
        'tcu': 'texas christian',
        'smu': 'southern methodist',
        'nc state': 'north carolina state',
        'uconn': 'connecticut',
    }
    if s in replacements:
        s = replacements[s]
    s = re.sub(r"['\-\.]", '', s)
    s = re.sub(r'\s+', ' ', s)
    return s


print("Loading data...")
recruiting = pd.read_csv(p('data/external/college/recruiting_players.csv'))
nfl_draft_picks = pd.read_csv(p('data/nflverse/draft_picks.csv'))
college_draft_picks = pd.read_csv(
    p('data/external/college/draft_picks.csv'), low_memory=False
)
player_ppa = pd.read_csv(p('data/external/college/player_ppa_season.csv'))

# ==============================================================
# PART 1: RECRUITING FEATURES
# ==============================================================
print("\n=== PART 1: Recruiting Features ===")

rec = recruiting[recruiting['recruitType'] == 'HighSchool'].copy()
rec = rec[rec['committedTo'].notna() & rec['stars'].notna()].copy()
rec['name_norm'] = rec['name'].apply(normalize_name)
rec['school_norm'] = rec['committedTo'].apply(normalize_school)
rec['recruit_year'] = rec['year'].astype(int)

ndp = nfl_draft_picks[nfl_draft_picks['gsis_id'].notna()].copy()
ndp['name_norm'] = ndp['pfr_player_name'].apply(normalize_name)
ndp['school_norm'] = ndp['college'].apply(normalize_school)
ndp['draft_year_int'] = ndp['season'].astype(int)

print(f"Recruiting records (HS, committed, starred): {len(rec):,}")
print(f"NFL draft picks with gsis_id: {len(ndp):,}")

# Build per-year candidate lists for fuzzy search
ndp_by_year = {}
for yr in ndp['draft_year_int'].unique():
    subset = ndp[ndp['draft_year_int'] == yr]
    ndp_by_year[yr] = list(
        zip(subset['name_norm'], subset['school_norm'], subset['gsis_id'])
    )

results = []
for _, row in rec.iterrows():
    rname = row['name_norm']
    rschool = row['school_norm']
    ryear = row['recruit_year']

    best_gsis = None
    best_score = 0

    for offset in [4, 3, 5]:
        draft_yr = ryear + offset
        candidates = ndp_by_year.get(draft_yr, [])
        if not candidates:
            continue

        # Exact name first
        exact = [(g, s) for n, s, g in candidates if n == rname]
        if exact:
            school_scores = [
                (fuzz.token_sort_ratio(rschool, s), g) for g, s in exact
            ]
            school_scores.sort(reverse=True)
            if school_scores[0][0] >= 60:
                best_gsis = school_scores[0][1]
                best_score = 100
                break

        # Fuzzy name
        names_only = [n for n, s, g in candidates]
        match = process.extractOne(
            rname, names_only,
            scorer=fuzz.token_sort_ratio,
            score_cutoff=88,
        )
        if match:
            matched_name = match[0]
            matched_score = match[1]
            for n, s, g in candidates:
                if n == matched_name:
                    school_score = fuzz.token_sort_ratio(rschool, s)
                    if school_score >= 55 and matched_score > best_score:
                        best_score = matched_score
                        best_gsis = g

    if best_gsis:
        results.append({
            'gsis_id': best_gsis,
            'recruit_year': ryear,
            'recruiting_stars': row['stars'],
            'recruiting_rating': row['rating'],
            'recruiting_ranking': row['ranking'],
        })

rec_features = pd.DataFrame(results)
print(
    f"Matched: {len(rec_features):,} / {len(rec):,} "
    f"({len(rec_features)/len(rec):.1%})"
)

# Keep best recruiting record per player (highest stars)
rec_features = (
    rec_features
    .sort_values('recruiting_stars', ascending=False)
    .drop_duplicates('gsis_id')
)
print(f"Unique players: {len(rec_features):,}")

out_cols = [
    'gsis_id', 'recruit_year', 'recruiting_stars',
    'recruiting_rating', 'recruiting_ranking',
]
rec_features[out_cols].to_csv(p('models/recruiting_features.csv'), index=False)
print("Saved: models/recruiting_features.csv")

# ==============================================================
# PART 2: COLLEGE PPA FEATURES
# ==============================================================
print("\n=== PART 2: College PPA Features ===")

ppa_clean = player_ppa[
    ['id', 'season', 'avg_ppa_all', 'total_ppa_all',
     'avg_ppa_pass', 'avg_ppa_rush']
].copy()
ppa_clean['id'] = pd.to_numeric(ppa_clean['id'], errors='coerce')
ppa_clean = ppa_clean.dropna(subset=['id'])
ppa_clean['id'] = ppa_clean['id'].astype(int)

ppa_agg = ppa_clean.groupby('id').agg(
    college_ppa_avg=('avg_ppa_all', 'mean'),
    college_ppa_best=('avg_ppa_all', 'max'),
    college_ppa_total=('total_ppa_all', 'sum'),
    college_ppa_pass_avg=('avg_ppa_pass', 'mean'),
    college_ppa_rush_avg=('avg_ppa_rush', 'mean'),
    college_seasons=('season', 'count'),
).reset_index()

cdp = college_draft_picks.copy()
cdp['collegeAthleteId'] = pd.to_numeric(
    cdp['collegeAthleteId'], errors='coerce'
)
cdp['draft_year_int'] = (
    pd.to_numeric(cdp['draft_year'], errors='coerce')
    .fillna(pd.to_numeric(cdp['year'], errors='coerce'))
    .astype('Int64')
)

# Join PPA via collegeAthleteId
cdp_ppa = cdp.merge(
    ppa_agg,
    left_on='collegeAthleteId',
    right_on='id',
    how='left',
)
ppa_fill = cdp_ppa['college_ppa_avg'].notna().mean()
print(f"PPA fill via collegeAthleteId: {ppa_fill:.1%}")

# Link to gsis_id via name + draft_year (exact first)
cdp_ppa['name_norm'] = cdp_ppa['name'].apply(normalize_name)

ndp_name_year = ndp.set_index(
    ['name_norm', 'draft_year_int']
)['gsis_id'].to_dict()

cdp_ppa['gsis_id'] = cdp_ppa.apply(
    lambda r: ndp_name_year.get(
        (r['name_norm'], r['draft_year_int'])
    ),
    axis=1,
)
exact_hit = cdp_ppa['gsis_id'].notna().mean()
print(f"Exact name+year → gsis_id: {exact_hit:.1%}")

# Fuzzy fill remaining
unmatched_mask = cdp_ppa['gsis_id'].isna()
print(f"Fuzzy matching {unmatched_mask.sum()} remaining...")

ndp_by_year_full = {}
for yr in ndp['draft_year_int'].unique():
    subset = ndp[ndp['draft_year_int'] == yr]
    ndp_by_year_full[yr] = list(zip(subset['name_norm'], subset['gsis_id']))

fuzzy_results = {}
for idx, row in cdp_ppa[unmatched_mask].iterrows():
    name = row['name_norm']
    yr = row['draft_year_int']
    if pd.isna(yr):
        continue
    yr = int(yr)
    candidates = ndp_by_year_full.get(yr, [])
    if not candidates:
        continue
    names = [n for n, g in candidates]
    match = process.extractOne(
        name, names, scorer=fuzz.token_sort_ratio, score_cutoff=85
    )
    if match:
        gsis = next((g for n, g in candidates if n == match[0]), None)
        if gsis:
            fuzzy_results[idx] = gsis

cdp_ppa.loc[list(fuzzy_results.keys()), 'gsis_id'] = list(
    fuzzy_results.values()
)
final_hit = cdp_ppa['gsis_id'].notna().mean()
print(f"Final gsis_id fill after fuzzy: {final_hit:.1%}")

# Final output
college_features = cdp_ppa[cdp_ppa['gsis_id'].notna()].copy()
college_features = college_features[[
    'gsis_id', 'draft_year_int', 'preDraftGrade',
    'college_ppa_avg', 'college_ppa_best', 'college_ppa_total',
    'college_ppa_pass_avg', 'college_ppa_rush_avg', 'college_seasons',
]].rename(columns={'draft_year_int': 'draft_year'})

college_features = college_features.drop_duplicates('gsis_id')
print(f"Unique players with college data: {len(college_features):,}")
print(
    f"preDraftGrade fill: "
    f"{college_features['preDraftGrade'].notna().mean():.1%}"
)
print(
    f"college_ppa_avg fill: "
    f"{college_features['college_ppa_avg'].notna().mean():.1%}"
)

college_features.to_csv(
    p('models/college_ppa_features.csv'), index=False
)
print("Saved: models/college_ppa_features.csv")
print("\nDone.")
