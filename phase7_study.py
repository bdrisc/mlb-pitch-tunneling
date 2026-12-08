"""Temporal, matched-cohort research; 2026 never used for model selection."""
import argparse, hashlib, json, math, os, time
from pathlib import Path
from contextlib import closing
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import roc_auc_score
from sklearn import __version__ as SKLEARN_VERSION
from threadpoolctl import threadpool_limits
from phase7_features import ROOT, build, load, atomic_json, SWINGS, WHIFFS, BUNTS, TAKES, INPLAY, TIMES
from trajectory import FRONT
KEY=['game','pa','pn','pitcher','batter']
CONTACT=['launch_speed','estimated_woba_using_speedangle','delta_run_exp']
BASE=['cur_'+k for k in ['release_speed','pfx_x','pfx_z','release_pos_x','release_pos_y','release_pos_z','release_extension','release_spin_rate','balls','strikes','sz_top','sz_bot','x','z']]+['type','hand','throws','zone_z','outside','matchup','pitcher_prior','batter_prior','pitcher_prior_n','batter_prior_n']
PREV=['prev_'+k for k in ['release_speed','pfx_x','pfx_z','release_pos_x','release_pos_y','release_pos_z','release_extension','release_spin_rate','x','z','balls','strikes']]+['prev_type','prev_description','sequence','velo_delta']
TRAD=['release_sep','plate_sep','xz_distance','gain','flight_delta']
ADV=['angle_150','angle_distance','mean_150','peak_150','rate_150','release_angle_150','size_150','eye_range_150','window_150','mean_distance','peak_distance','rate_distance','size_distance']
CATS={'type','hand','throws','matchup','prev_type','prev_description','sequence'}

def contact_join(df,db,cache):
    import sqlite3
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True)) as c:audit=json.loads(c.execute("select value from metadata where key='audit'").fetchone()[0])
    manifest=audit['manifest'];paths=[Path(x['path']) for x in manifest];sig=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
    path=cache/'contact.csv.gz';meta=cache/'contact.json';ids=df[KEY].copy()
    if path.exists() and meta.exists():
        m=json.loads(meta.read_text());assert m['manifest_sha256']==sig and m['file_sha256']==hashlib.sha256(path.read_bytes()).hexdigest();right=pd.read_csv(path)
    else:
        pieces=[];mapping={'game_pk':'game','at_bat_number':'pa','pitch_number':'pn'};cols=set(mapping)|{'pitcher','batter','game_type'}|set(CONTACT);missing=0
        for i,(p,rec) in enumerate(zip(paths,manifest),1):
            if not p.exists():raise FileNotFoundError(f'Original source cache missing: {p}')
            s=p.stat();assert (s.st_size,s.st_mtime_ns)==(rec['size'],rec['mtime_ns']),f'Source changed: {p}'
            f=pd.read_csv(p,usecols=lambda x:x in cols,low_memory=False).rename(columns=mapping)
            if not set(KEY+['game_type'])<=set(f):raise ValueError(f'Invalid contact source schema: {p}')
            for k in CONTACT:
                if k not in f:f[k]=np.nan;missing+=1
            f=f.loc[f.game_type=='R',KEY+CONTACT].dropna(subset=KEY);f=ids.loc[ids.game.isin(f.game.unique())].merge(f,on=KEY,how='inner',validate='one_to_many');pieces.append(f)
            s=p.stat();assert (s.st_size,s.st_mtime_ns)==(rec['size'],rec['mtime_ns']),f'Source changed: {p}'
            if i%10==0 or i==len(paths):print(f'Contact source join: {i}/{len(paths)} chunks',flush=True)
        right=pd.concat(pieces,ignore_index=True);assert not right.duplicated(KEY).any(),'Duplicate exact contact keys'
        tmp=path.with_suffix('.tmp');right.to_csv(tmp,index=False,compression='gzip');os.replace(tmp,path);m={'manifest_sha256':sig,'file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'missing_field_file_count':missing,'matched_pairs':len(right)};atomic_json(meta,m)
    result=df.merge(right,on=KEY,how='left',validate='one_to_one',indicator=True);m={**m,'exact_key_match_count':int((result['_merge']=='both').sum()),'unmatched':int((result['_merge']!='both').sum())};return result.drop(columns='_merge'),m

def prepare(df):
    df=df.copy();df['date']=pd.to_datetime(df.date);desc=df.description.fillna('');swing=desc.isin(SWINGS-BUNTS);take=desc.isin(TAKES-ACTUAL_TAKES_EXCLUDED);known=swing|take
    df['zone_z']=(df.cur_z-df.cur_sz_bot)/(df.cur_sz_top-df.cur_sz_bot).where(df.cur_sz_top>df.cur_sz_bot)
    zvalid=df[['cur_x','cur_z','zone_z']].notna().all(axis=1);outside=(df.cur_x.abs()>FRONT/2)|(df.zone_z<0)|(df.zone_z>1)
    df['outside']=outside.where(zvalid).astype(float);df['whiff']=desc.isin(WHIFFS).where(swing).astype(float);df['chase']=swing.where(known&outside&zvalid).astype(float);df['swstr']=desc.isin(WHIFFS).where(known).astype(float)
    df['inplay']=desc.isin(INPLAY).astype(int)
    if 'estimated_woba_using_speedangle' in df:df['contact_xwoba']=df.estimated_woba_using_speedangle.where(desc.isin(INPLAY))
    if 'delta_run_exp' in df:df['run_value']=df.delta_run_exp.where(known)
    if 'launch_speed' in df:df['hardhit']=(df.launch_speed>=95).where(desc.isin(INPLAY)&df.launch_speed.notna()).astype(float)
    df['matchup']=df.hand.fillna('?')+'/'+df.throws.fillna('?');df['sequence']=df.prev_type.fillna('?')+'>'+df.type.fillna('?');df['velo_delta']=df.cur_release_speed-df.prev_release_speed
    df['common']=df[['angle_'+str(x) for x in TIMES]+['angle_distance']+TRAD+ADV].notna().all(axis=1)&(df.unusual==0)&zvalid
    return df
ACTUAL_TAKES_EXCLUDED={'automatic_ball','automatic_strike','intent_ball','pitchout'}

def priors(df,train,target):
    # Training priors use ONLY earlier calendar dates. Dev/holdout use frozen fit history.
    fit=df.loc[train,['date','pitcher','batter',target]];global_prior=0.0 if target=='run_value' else .3 if target=='contact_xwoba' else .25 # fixed prior, not fitted on future dates
    for who in ('pitcher','batter'):
        daily=fit.groupby([who,'date'],sort=True)[target].agg(['sum','count']).reset_index();g=daily.groupby(who,sort=False);daily['prior_n']=g['count'].cumsum()-daily['count'];daily['prior_s']=g['sum'].cumsum()-daily['sum']
        x=df[[who,'date']].merge(daily[[who,'date','prior_n','prior_s']],on=[who,'date'],how='left',sort=False);tot=fit.groupby(who)[target].agg(['sum','count']);n=df[who].map(tot['count']).fillna(0).to_numpy(float);s=df[who].map(tot['sum']).fillna(0).to_numpy(float)
        n[train]=x.prior_n.fillna(0).to_numpy()[train];s[train]=x.prior_s.fillna(0).to_numpy()[train]
        df[who+'_prior']=(s+50*global_prior)/(n+50);df[who+'_prior_n']=np.log1p(n)
    return df

def design(df,cols,train):
    arrays=[];categorical=[]
    for col in cols:
        if col in CATS:
            # Rare training categories and unknown holdout categories are explicit unknown (0).
            counts=df.loc[train,col].value_counts();levels=counts[counts>=10].index[:250];mapping={v:i+1 for i,v in enumerate(levels)};arrays.append(df[col].map(mapping).fillna(0).to_numpy(np.float32));categorical.append(True)
        else:arrays.append(pd.to_numeric(df[col],errors='coerce').to_numpy(np.float32));categorical.append(False)
    return np.column_stack(arrays),categorical

def loss(y,p):
    p=np.clip(p,1e-7,1-1e-7);return -(y*np.log(p)+(1-y)*np.log1p(-p))

def scores(y,p,continuous=False):
    if continuous:return {'n':len(y),'target_mean':float(np.mean(y)),'mse':float(np.mean((y-p)**2)),'mae':float(np.mean(np.abs(y-p))),'mean_prediction':float(np.mean(p))}
    return {'n':len(y),'event_rate':float(np.mean(y)),'logloss':float(loss(y,p).mean()),'brier':float(np.mean((y-p)**2)),'auc':float(roc_auc_score(y,p)) if len(np.unique(y))>1 else None,'mean_prediction':float(np.mean(p))}

def delta(y,base,p,games,continuous=False):
    # Resample entire games, keeping paired losses on identical rows.
    first=(y-p)**2-(y-base)**2 if continuous else loss(y,p)-loss(y,base);second=np.abs(y-p)-np.abs(y-base) if continuous else (y-p)**2-(y-base)**2
    d=pd.DataFrame({'game':games,'diff':first,'brier':second});a=d.groupby('game').agg({'diff':['sum','count'],'brier':'sum'}).to_numpy();rng=np.random.default_rng(707);v=[];b=[]
    for _ in range(400):
        r=a[rng.integers(0,len(a),len(a))];v.append(r[:,0].sum()/r[:,1].sum());b.append(r[:,2].sum()/r[:,1].sum())
    return {('mse_change' if continuous else 'logloss_change'):float(d['diff'].mean()),'game_bootstrap_95':list(map(float,np.quantile(v,[.025,.975]))),('mae_change' if continuous else 'brier_change'):float(d.brier.mean()),'secondary_bootstrap_95':list(map(float,np.quantile(b,[.025,.975]))),'games':len(a)}

def study(df,target,cap,iterations):
    continuous=target in ('run_value','contact_xwoba');score_key='mse' if continuous else 'logloss';sub=df.loc[df.common&df[target].notna(),list(dict.fromkeys(['season','date','game','pitcher','batter',target]+[k for k in BASE if '_prior' not in k]+PREV+TRAD+ADV+['angle_'+str(k) for k in (*TIMES,'distance')]))].copy().reset_index(drop=True);train=((sub.season==2025)&(sub.date<pd.Timestamp('2025-07-15'))).to_numpy();dev=((sub.season==2025)&~train).to_numpy();test=(sub.season==2026).to_numpy();y=sub[target].to_numpy(float)
    sizes={k:int(m.sum()) for k,m in [('fit',train),('development',dev),('holdout',test)]}
    if any(m.sum()<100 or len(np.unique(y[m]))<2 for m in (train,dev,test)):return {'status':'INSUFFICIENT_DATA','cohort':sizes}
    sub=priors(sub,train,target);idx=np.flatnonzero(train)
    if len(idx)>cap:idx=np.sort(np.random.default_rng(707).choice(idx,cap,replace=False))
    specs={'fundamentals':BASE,'previous_pitch':BASE+PREV,'traditional':BASE+PREV+TRAD,'advanced':BASE+PREV+TRAD+ADV}
    # Compare definitions with same baseline and one angle only, exclusively on 2025 development.
    if target=='whiff':specs.update({'candidate_'+str(k):BASE+PREV+TRAD+['angle_'+str(k)] for k in (*TIMES,'distance')})
    preds={};models={};res={}
    with threadpool_limits(limits=4):
        for label,cols in specs.items():
            print(f'{target}: fit {label} ({len(idx):,} rows)',flush=True);x,c=design(sub,cols,train);model=(HistGradientBoostingRegressor if continuous else HistGradientBoostingClassifier)(max_iter=iterations,learning_rate=.08,max_leaf_nodes=31,min_samples_leaf=35,l2_regularization=2.,categorical_features=c,early_stopping=False,random_state=707);model.fit(x[idx],y[idx]);preds[label]=model.predict(x[dev]) if continuous else model.predict_proba(x[dev])[:,1];res[label]={'development':scores(y[dev],preds[label],continuous)};models[label]=(model,cols)
        # Freeze choices before accessing 2026 model scores. No selection from holdout.
        best=min(('fundamentals','previous_pitch','traditional','advanced'),key=lambda k:res[k]['development'][score_key])
        selection=None
        if target=='whiff':
            cand=['traditional']+[k for k in specs if k.startswith('candidate_')];selection=min(cand,key=lambda k:res[k]['development'][score_key])
        evaluate=['fundamentals','previous_pitch','traditional','advanced']+([selection] if selection and selection not in ('traditional',) else [])
        hold={}
        for label in evaluate:
            model,cols=models[label];x,_=design(sub,cols,train);hold[label]=model.predict(x[test]) if continuous else model.predict_proba(x[test])[:,1];res[label]['holdout']=scores(y[test],hold[label],continuous)
    for label,base in [('previous_pitch','fundamentals'),('traditional','previous_pitch'),('advanced','traditional')]+([(selection,'traditional')] if selection and selection!='traditional' else []):
        res[label]['holdout_increment_vs_'+base]=delta(y[test],hold[base],hold[label],sub.loc[test,'game'].to_numpy(),continuous)
    return {'status':'PASS','score_type':score_key,'cohort':sizes,'fit_rows_used':len(idx),'selected_model_2025':best,'selected_definition_2025':selection,'models':res,'candidate_holdout_policy':'Only 2025-selected angle candidate (if any) evaluated on 2026; all four preregistered ladder models evaluated.'}

def leaderboard(df):
    rows=[];measures=['angle_150','angle_distance','xz_distance','mean_150','peak_150','rate_150','plate_sep','gain','flight_delta']
    # Counts include exclusions; rank ordinary-flight geometry only, not the selected outcome cohort.
    df=df.copy(deep=False);df[measures]=df[measures].where(df.unusual.eq(0),np.nan,axis=0)
    for level,keys in [('pitcher',['season','pitcher']),('arsenal',['season','pitcher','type']),('sequence',['season','pitcher','prev_type','type']),('league_sequence',['season','prev_type','type'])]:
        print('Aggregate '+level,flush=True);group=df.groupby(keys,dropna=False,sort=False);g=group[measures].agg(['mean','count']);g.columns=['_'.join(c) for c in g.columns];g['pairs']=group.size();g['name']=group['name'].first() if 'pitcher' in keys else 'League';g['ground_pairs']=group.ground.sum(min_count=1);g['tracked_pairs']=group.tracked.sum();g['unusual_pairs']=group.unusual.sum(min_count=1);g=g.reset_index();g['level']=level;g['qualifies']=g.angle_150_count>=(100 if level=='pitcher' else 30);g['coverage']=g.angle_150_count/g.pairs
        rows.extend(g.to_dict('records'))
    # Percentile among qualified pitcher-season or same ordered pitch-type sequence; lower angular gap better.
    r=pd.DataFrame(rows);r['angle_percentile']=np.nan
    for level,keys in [('pitcher',['season']),('arsenal',['season','type']),('sequence',['season','prev_type','type'])]:
        q=(r.level==level)&r.qualifies;r.loc[q,'angle_percentile']=r.loc[q].groupby(keys)['angle_150_mean'].rank(ascending=False,pct=True)*100
    return r

def reliability(df):
    fields=['angle_150','angle_distance','mean_150','xz_distance'];out={}
    # Deterministic split by game ID hash, not by individual pitches.
    tmp=df[['season','pitcher','game']+fields].copy();tmp['half']=((tmp.game.astype('int64')*2654435761)%4294967296)>=2147483648
    for f in fields:
        a=tmp.groupby(['season','pitcher','half'])[f].agg(['mean','count']).unstack('half');years={}
        for year in (2025,2026):
            if year not in a.index.get_level_values(0) or not all((k,h) in a.columns for k in ('count','mean') for h in (False,True)):continue
            g=a.loc[year];g=g[(g[('count',False)]>=50)&(g[('count',True)]>=50)];years[year]={'pitchers':len(g),'spearman':g[('mean',False)].corr(g[('mean',True)],method='spearman') if len(g)>1 else None}
        b=tmp.groupby(['pitcher','season'])[f].agg(['mean','count']).unstack('season');both=b[(b[('count',2025)]>=100)&(b[('count',2026)]>=100)] if all(('count',y) in b for y in (2025,2026)) else b.iloc[:0]
        out[f]={'split_game_halves':years,'year_to_year':{'pitchers':len(both),'spearman':both[('mean',2025)].corr(both[('mean',2026)],method='spearman') if len(both)>1 else None}}
    return out

def clean(obj):
    if isinstance(obj,dict):return {str(k):clean(v) for k,v in obj.items()}
    if isinstance(obj,list):return [clean(v) for v in obj]
    if isinstance(obj,(np.integer,)):return int(obj)
    if isinstance(obj,(np.bool_,)):return bool(obj)
    if isinstance(obj,(float,np.floating)):return float(obj) if math.isfinite(obj) else None
    return obj

def run(args):
    start=time.monotonic();cache=args.cache;df,m=load(cache);scope='FULL' if m['provenance']['limit']==0 else 'PILOT';contact={'status':'NOT_REQUESTED'}
    if args.contact:
        df,contact=contact_join(df,args.db,cache);contact['status']='PASS' if not contact['unmatched'] else 'PARTIAL'
    df=prepare(df);counts={};dist={};ground={}
    for year,g in df.groupby('season'):
        counts[int(year)]={'actual_pairs':len(g),'tracked':int(g.tracked.sum()),'ground_pairs':int((g.ground==1).sum()),'current_ground_pairs':int((g.ground_cur==1).sum()),'previous_ground_pairs':int((g.ground_prev==1).sum()),'unusual_pairs':int((g.unusual==1).sum()),'matched_geometry_cohort':int(g.common.sum()),'valid_angle_150':int(g.angle_150.notna().sum()),'valid_angle_distance':int(g.angle_distance.notna().sum()),'outcome_eligible':{k:int((g.common&g[k].notna()).sum()) for k in ['whiff','chase','swstr']+[k for k in ['hardhit','contact_xwoba','run_value'] if k in g]}}
        common=g.loc[g.common];rank=common[['angle_'+str(k) for k in (*TIMES,'distance')]].corr(method='spearman')['angle_150'].to_dict();dist[int(year)]={'matched_n':len(common),'rank_vs_150':rank,'metrics':{k:{'n':int(g[k].notna().sum()),'median':g[k].median(),'p95':g[k].quantile(.95)} for k in ['angle_'+str(k) for k in (*TIMES,'distance')]+['mean_150','peak_150','eye_range_150','rate_150']}}
        ground[int(year)]={str(k):{'pairs':len(h),'distance_valid':int(h.angle_distance.notna().sum()),'median_distance_angle':h.angle_distance.median(),'swstr_n':int(h.swstr.notna().sum()),'swstr_rate':h.swstr.mean()} for k,h in g.loc[g.tracked==1].groupby('ground')}
    targets={};out=args.out;out.mkdir(parents=True,exist_ok=True)
    signature=hashlib.sha256(json.dumps({'chunks':m['chunks'],'contact':contact,'cap':args.cap,'iterations':args.iterations,'sklearn':SKLEARN_VERSION,'study_code':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},sort_keys=True).encode()).hexdigest();checkpoint=out/'model_checkpoint.json';saved=json.loads(checkpoint.read_text()) if checkpoint.exists() else {};targets=saved.get('targets',{}) if saved.get('signature')==signature else {}
    for t in ['whiff','chase','swstr']+[k for k in ['hardhit','contact_xwoba','run_value'] if k in df]:
        if t not in targets:
            targets[t]=study(df,t,args.cap,args.iterations);atomic_json(checkpoint,clean({'signature':signature,'targets':targets}))
        else:print(f'{t}: reusing completed model study',flush=True)
    r=leaderboard(df);out=args.out;out.mkdir(parents=True,exist_ok=True);r.to_csv(out/'leaderboards.csv',index=False);atomic_json(out/'leaderboards.json',clean(r.to_dict('records')))
    # Deliberately no arbitrary composite or claim of causal recognition.
    report=clean({'status':'PASS' if all(v['status']=='PASS' for v in targets.values()) and contact['status']!='PARTIAL' else 'PARTIAL','scope':scope,'feature_provenance':m['provenance'],'source_counts':m['counts'],'season_pitches':m['season_pitches'],'counts':counts,'distributions':dist,'ground_cohorts':ground,'ground_by_current_pitch_type':{str(y):{str(t):{'pairs':len(h),'ground_pairs':int((h.ground==1).sum()),'distance_valid_ground':int(h.loc[h.ground==1,'angle_distance'].notna().sum()),'ground_swstr_n':int(h.loc[h.ground==1,'swstr'].notna().sum()),'ground_swstr_rate':h.loc[h.ground==1,'swstr'].mean()} for t,h in g.groupby('type')} for y,g in df.groupby('season')},'reliability':reliability(df),'contact':{**contact,'field_coverage':{k:int(df[k].notna().sum()) for k in CONTACT if k in df}},'outcomes':targets,'definitions':{'whiff':'Swinging strike / non-bunt swing','chase':'Non-bunt swing / recognized take or swing outside center-based recorded rectangular zone at front plane','swstr':'Swinging strike / recognized non-bunt pitch','hardhit':'EV >=95 mph / tracked in-play ball','contact_xwoba':'Raw estimated_woba_using_speedangle among in-play pitches with value','run_value':'Raw delta_run_exp on recognized non-bunt pitches; no sign transformation','common':'All seven angular definitions, advanced reference metrics and traditional geometry available; ordinary 250–700ms flight; valid zone','split':'2025 before July 15 fit; July 15 onward development; 2026 held out; no refit or selection on holdout','priors':'Earlier-date fit cohort outcomes, 50 pseudo observations (0.25 binary, 0.3 contact xwOBA, 0.0 run value); frozen fit history for development/holdout','leaderboards':'Descriptive raw means on ordinary 250–700ms fitted flights; all actual-pair denominators retained; qualified 100 valid 150ms pairs pitcher or 30 arsenal type or ordered sequence; percentiles within season / pitch type / ordered pitch types; not adjusted deception score','composite':'Not created; outcome predictive gain alone does not establish perception or justify a composite'},'fit_cap':args.cap,'iterations':args.iterations,'elapsed_seconds':round(time.monotonic()-start,2)})
    atomic_json(out/'phase7_research_report.json',report);print(f'{report["status"]}: {out / "phase7_research_report.json"}',flush=True);return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=ROOT/'data/pitches.sqlite');p.add_argument('--cache',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--contact',action='store_true');p.add_argument('--cap',type=int,default=200000);p.add_argument('--iterations',type=int,default=60);a=p.parse_args();assert a.cap>=100 and a.iterations>=1;run(a)
