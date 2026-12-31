import pandas as pd,numpy as np,warnings;warnings.filterwarnings('ignore')
from sklearn.linear_model import RidgeCV
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from scipy.stats import spearmanr
from pathlib import Path
R=str(Path(__file__).resolve().parents[2]/'data')+'/'
P={'Quarterback':'QB','Running Back':'RB','Wide Receiver':'WR','Tight End':'TE'}
d=pd.read_csv(R+'external/college/draft_picks.csv',usecols=['collegeAthleteId','collegeTeam','year','overall','name','position','collegeConference','weight'])
d['pos']=d.position.map(P);d=d[d.pos.notna()&d.year.between(2006,2022)].copy()
# target: PPR points, first 3 regular seasons
x=pd.read_csv(R+'nflverse/player_ids_crosswalk.csv',usecols=['gsis_id','draft_year','draft_ovr','name'],low_memory=False).dropna(subset=['gsis_id','draft_ovr'])
x=x.drop_duplicates(['draft_year','draft_ovr'])
d=d.merge(x[['gsis_id','draft_year','draft_ovr']],left_on=['year','overall'],right_on=['draft_year','draft_ovr'],how='left')
w=pd.read_csv(R+'nflverse/player_stats_weekly.csv',usecols=['player_id','player_display_name','season','season_type','fantasy_points_ppr'],low_memory=False);w=w[w.season_type=='REG']
n=lambda s:s.str.lower().str.replace(r"[^a-z ]",'',regex=True).str.replace(r' (jr|sr|ii|iii|iv|v)$','',regex=True)
f=w.groupby('player_id').agg(first=('season','min'),nm=('player_display_name','first')).reset_index();f['nm']=n(f.nm)
d['nm']=n(d.name);fb=f.drop_duplicates(['nm','first'])
d['idm']=d.gsis_id.notna()
for lag in (0,1,2):
    m=d[['nm','year']].assign(first=d.year+lag).merge(fb,on=['nm','first'],how='left').player_id.values
    d['gsis_id']=d.gsis_id.where(d.gsis_id.notna(),m)
s=w.groupby(['player_id','season']).fantasy_points_ppr.sum().reset_index()
j=d[['gsis_id','year','overall']].merge(s,left_on='gsis_id',right_on='player_id');j=j[(j.season>=j.year)&(j.season<=j.year+2)]
t=j.groupby(['year','overall']).fantasy_points_ppr.sum().rename('y').reset_index()
d=d.merge(t,on=['year','overall'],how='left');d['nostat']=d.y.isna();d['y']=d.y.fillna(0).clip(lower=0)
print('id matched',d.idm.mean().round(3),'no NFL stats (scored 0)',d.nostat.mean().round(3),'of which top-100 picks',int((d.nostat&(d.overall<=100)).sum()))
# college
c=pd.read_csv(R+'external/college/player_season_stats.csv',usecols=['season','playerId','player','team','category','statType','stat'])
NM=c.dropna(subset=['player'])[['playerId','player','team','season']].drop_duplicates();NM['nm']=n(NM.player)
have=set(c.playerId)
d=d.reset_index(drop=True);mis=d[~d.collegeAthleteId.isin(have)].reset_index()
mm_=mis.merge(NM,left_on=['nm','collegeTeam'],right_on=['nm','team']);mm_=mm_[(mm_.season<mm_.year)&(mm_.season>=mm_.year-5)]
u=mm_.groupby('index').playerId.agg(['nunique','first']);u=u[u['nunique']==1]
d.loc[u.index,'collegeAthleteId']=u['first'];print('fixed by name+school',len(u))
d=d[d.collegeAthleteId.notna()]
c=c[c.category.isin(['passing','rushing','receiving'])&c.statType.isin(['YDS','TD','REC','CAR','ATT','INT'])]
c['k']=c.category.str[:4]+'_'+c.statType;c['stat']=pd.to_numeric(c.stat,errors='coerce')
c=c.pivot_table(index=['season','playerId','team'],columns='k',values='stat',aggfunc='max').fillna(0).reset_index()
T=c.groupby(['season','team'])[['pass_ATT','rece_YDS','rece_TD','rush_YDS','rush_CAR']].sum().add_prefix('T_').reset_index()
c=c.merge(T,on=['season','team'])
q=lambda a,b:(a/b.replace(0,np.nan)).fillna(0)
c['yptpa']=q(c.rece_YDS,c.T_pass_ATT).clip(0,6);c['recsh']=q(c.rece_YDS,c.T_rece_YDS).clip(0,1);c['tdsh']=q(c.rece_TD,c.T_rece_TD).clip(0,1);c['rushsh']=q(c.rush_YDS,c.T_rush_YDS).clip(0,1)
c['scrim']=c.rush_YDS+c.rece_YDS;c['ypa']=q(c.pass_YDS,c.pass_ATT).clip(0,15);c['tdint']=q(c.pass_TD-c.pass_INT,c.pass_ATT)
F=['yptpa','recsh','tdsh','rushsh','scrim','rece_REC','rush_YDS','pass_YDS','ypa','tdint']
c=c.merge(d[['collegeAthleteId','year']].drop_duplicates('collegeAthleteId'),left_on='playerId',right_on='collegeAthleteId');c=c[c.season<c.year]
g=c.sort_values('season').groupby('playerId');A=pd.concat([g[F].max().add_prefix('b_'),g[F].last().add_prefix('l_'),g.season.nunique().rename('nseas')],axis=1).reset_index()
d=d.merge(A,left_on='collegeAthleteId',right_on='playerId',how='left');print('has college stats',d.nseas.notna().mean().round(3))
r=pd.read_csv(R+'external/college/recruiting_players.csv',usecols=['athleteId','rating']).dropna().drop_duplicates('athleteId')
d=d.merge(r,left_on='collegeAthleteId',right_on='athleteId',how='left')
d['p5']=d.collegeConference.isin(['SEC','Big Ten','Big 12','ACC','Pac-12','Pac-10']).astype(int);d['lp']=np.log(d.overall)
C=['b_'+a for a in F]+['l_'+a for a in F]+['nseas','rating','p5','weight'];d=d[d.nseas.notna()].copy()
d['ty']=np.sqrt(d.y);out=[]
for yr in range(2013,2023):
  for p in ['QB','RB','WR','TE']:
    # only classes whose 3 seasons were complete before the test draft
    tr=d[(d.pos==p)&(d.year<=yr-3)];te=d[(d.pos==p)&(d.year==yr)].copy()
    if len(te)==0: continue
    med=tr[C].median().fillna(0);a,b=tr.copy(),te.copy();a[C]=a[C].fillna(med);b[C]=b[C].fillna(med)
    rg=lambda:make_pipeline(StandardScaler(),RidgeCV(np.logspace(0,4,20)))
    te['pick']=rg().fit(a[['lp']],a.ty).predict(b[['lp']])
    te['college']=rg().fit(a[C],a.ty).predict(b[C])
    te['both']=rg().fit(a[C+['lp']],a.ty).predict(b[C+['lp']])
    te['gbm_both']=GradientBoostingRegressor(n_estimators=80,max_depth=2,learning_rate=.05,subsample=.7,random_state=0).fit(a[C+['lp']],a.ty).predict(b[C+['lp']])
    out.append(te)
o=pd.concat(out);M=['pick','college','both','gbm_both'];print('test players',len(o),'train sizes end',d[d.year<=2019].pos.value_counts().to_dict())
def sc(z): return {m:spearmanr(z[m],z.y)[0] for m in M}
rows={p:sc(o[o.pos==p]) for p in ['QB','RB','WR','TE']};print(pd.DataFrame(rows).T.round(3).assign(n=o.pos.value_counts()))
print('MAE',{m:round(float((np.maximum(o[m],0)**2-o.y).abs().mean()),1) for m in M})
rng=np.random.default_rng(0);avg=lambda z,m:np.mean([spearmanr(z[z.pos==p][m],z[z.pos==p].y)[0] for p in ['QB','RB','WR','TE']])
yrs=o.year.unique();B={m:[] for m in M[1:]}
for _ in range(1000):
    z=pd.concat([o[o.year==y] for y in rng.choice(yrs,len(yrs))]);b0=avg(z,'pick')
    for m in B:B[m].append(avg(z,m)-b0)
for m in B:print(m,'minus pick: %.3f'%(avg(o,m)-avg(o,'pick')),'95%% CI %.3f to %.3f'%tuple(np.percentile(B[m],[2.5,97.5])))
# flag test: disagreements among WR/RB/TE by 'both' vs 'pick'
o['resid']=np.maximum(o['pick'],0)**2;o['gap']=o['college'].groupby([o.year,o.pos]).rank(pct=True)-o['pick'].groupby([o.year,o.pos]).rank(pct=True)
for nm,z in (('college likes more',o[o.gap>=.25]),('college likes less',o[o.gap<=-.25])):print(nm,len(z),'actual pts minus pick-expected (mean, median):',(z.y-z.resid).mean().round(1),(z.y-z.resid).median().round(1))
