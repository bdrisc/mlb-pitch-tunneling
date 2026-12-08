"""Read-only local Phase 8A/B benchmark and versioned export candidates. No publishing."""
import argparse, gzip, hashlib, json, math, random, sqlite3, time
from pathlib import Path
from collections import Counter, defaultdict
from statistics import mean
ROOT=Path(__file__).resolve().parent
VERSION='tunneling-export-1'
METRICS=['angle_150','angle_distance','xz_distance','mean_150','peak_150','rate_150','plate_sep','gain','flight_delta']
PERCENTILES=['angle_150','angle_distance','xz_distance','mean_150']
FIELDS=['game_pk','at_bat_number','pitch_number','plate_x','plate_z','vx0','vy0','vz0','ax','ay','az','release_pos_x','release_pos_y','release_pos_z','game_date','game_year','game_type','pitcher','batter','player_name','pitch_type','pitch_name','stand','p_throws','release_speed','release_extension','sz_top','sz_bot','pfx_x','pfx_z','release_spin_rate','spin_axis','description','events','balls','strikes','inning','inning_topbot','home_team','away_team','replay_eligible','flight_time_ms','release_fit_residual_inches']
def compact(o):return json.dumps(o,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,b):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(b);tmp.replace(path)
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def connect(db):return sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True)
def metric_summary(leader_path,report_path):
    source=leader_path.read_bytes();report_bytes=report_path.read_bytes();rows=json.loads(source);report=json.loads(report_bytes)
    if report['status']!='PASS' or report['scope']!='FULL':raise ValueError('Full PASS research report required')
    pitch=[r for r in rows if r['level']=='pitcher'];keys=[(r['season'],int(r['pitcher'])) for r in pitch]
    if len(set(keys))!=len(keys):raise ValueError('Duplicate pitcher summary keys')
    for y in (2025,2026):
        if sum(r['pairs'] for r in pitch if r['season']==y)!=report['counts'][str(y)]['actual_pairs']:raise ValueError('Pitcher denominator mismatch')
    out={}
    for r in pitch:
        y,p=r['season'],int(r['pitcher']);n=int(r['pairs']);m={}
        for k in METRICS:
            v=r[k+'_mean'];c=int(r[k+'_count']);assert 0<=c<=n and (v is not None)==(c>0)
            if v is not None:assert math.isfinite(v)
            m[k]={'value':v,'n':c}
        assert bool(r['qualifies'])==(m['angle_150']['n']>=100)
        assert abs(r['coverage']-m['angle_150']['n']/n)<1e-12
        out.setdefault(str(y),{})[str(p)]={'name':r['name'],'pairs':n,'coverage_150':r['coverage'],'metrics':m}
    # Same empirical reverse-rank convention as 7.2, average ties; population fixed before any public filtering.
    for y,season in out.items():
        for k in PERCENTILES:
            eligible=[(p,r['metrics'][k]['value']) for p,r in season.items() if r['metrics']['angle_150']['n']>=100 and r['metrics'][k]['n']>=100]
            eligible.sort(key=lambda x:-x[1]);N=len(eligible);i=0
            for r in season.values():r['metrics'][k].update(percentile=None,peer_n=N)
            while i<N:
                j=i+1
                while j<N and eligible[j][1]==eligible[i][1]:j+=1
                if N>=20:
                    for p,_ in eligible[i:j]:season[p]['metrics'][k]['percentile']=100*((i+1+j)/2)/N
                i=j
    for r in pitch:
        p=out[str(r['season'])][str(int(r['pitcher']))]['metrics']['angle_150']['percentile'];q=r['angle_percentile']
        if (p is None)!=(q is None) or (p is not None and abs(p-q)>1e-10):raise ValueError('150-ms percentile parity failed')
    return {'schema':VERSION,'scope':'FULL','source_leaderboards_sha256':sha(source),'source_report_sha256':sha(report_bytes),'source_feature_provenance':report['feature_provenance'],'policy':{'min_reference_pairs':100,'min_metric_pairs':100,'min_peers':20,'percentile_direction':'smaller observed separation = higher similarity percentile; not effectiveness','percentile_metrics':PERCENTILES,'means':'Phase 7.2 ordinary fitted flight, metric-specific eligibility'},'seasons':out}
def encode_group(c,y,p):
    rows=[]
    for payload,eligible,flight,residual in c.execute('SELECT payload,eligible,flight,residual FROM pitches WHERE season=? AND pitcher=? ORDER BY game,pa,pn',(y,p)):
        r=json.loads(payload);assert set(r)==set(FIELDS[:-3]);actual=r['pitch_type'] not in ('','UN',None) and r['description'] not in ('automatic_ball','automatic_strike')
        r.update(replay_eligible=bool(eligible) and actual,flight_time_ms=flight,release_fit_residual_inches=residual)
        arr=[r[k] for k in FIELDS];assert dict(zip(FIELDS,arr))==r;rows.append(arr)
    b=compact({'schema':VERSION,'fields':FIELDS,'rows':rows});z=gzip.compress(b,compresslevel=6,mtime=0)
    # Exact round trip including all original decimal strings; no quantization.
    decoded=json.loads(gzip.decompress(z));assert decoded['fields']==FIELDS and decoded['rows']==rows
    return b,z,len(rows),sum(r[-3] for r in rows)
def run(db,cohort_path,out,mode='benchmark',sample=False):
    start=time.monotonic();cohort=load(cohort_path);must=set(cohort['ids']);assert len(must)==100 and len(cohort['ids'])==100
    stat=db.stat();c=connect(db)
    try:
        raw=c.execute("SELECT value FROM metadata WHERE key='audit'").fetchone()[0];audit=json.loads(raw)
        if audit['status']!='PASS' or audit['schema']!='phase5.1' or (audit['mode']!='full' and not sample):raise ValueError('Validated full index required')
        inv=[(int(y),int(p),int(n)) for y,p,n in c.execute('SELECT season,pitcher,count(*) FROM pitches INDEXED BY idx_pitcher GROUP BY season,pitcher') if p is not None]
        null_n=c.execute('SELECT count(*) FROM pitches INDEXED BY idx_pitcher_all WHERE pitcher IS NULL').fetchone()[0]
        assert sum(n for _,_,n in inv)+null_n==sum(r['rows'] for r in audit['seasons'])
        rank=sorted([(p,n) for y,p,n in inv if y==2026],key=lambda x:(-x[1],x[0]));available={p for p,_ in rank};missing=must-available
        if missing and not sample:raise ValueError(f'Existing public dashboard cohort missing {sorted(missing)}')
        fallback=must&available;fallback.update(p for p,n in rank if p not in must and len(fallback)<150)
        if not sample:assert len(fallback)==150 and must<=fallback
        selected=[r for r in inv if mode!='150' or r[1] in fallback]
        report={'schema':VERSION,'status':'PASS','mode':mode,'source_mode':audit['mode'],'source_audit_sha256':sha(raw.encode()),'source_rows':sum(n for _,_,n in inv)+null_n,'unassigned_pitcher_rows':null_n,'source_bytes':stat.st_size,'source_mtime_ns':stat.st_mtime_ns,'public100_blob_sha':cohort['blob_sha'],'public100_missing':sorted(missing),'fallback_150_ids':sorted(fallback),'populations':{},'files':[]}
        for label,data in [('all',inv),('150',[r for r in inv if r[1] in fallback])]:report['populations'][label]={'pitchers':len({p for _,p,_ in data}),'pitcher_seasons':len(data),'pitches':sum(n for _,_,n in data)}
        # Workload-stratified per-season samples, separately inside/outside fallback cohort.
        strata=[];rng=random.Random(8026)
        for y in (2025,2026):
            for membership in (False,True):
                pool=sorted([r for r in selected if r[0]==y and (r[1] in fallback)==membership],key=lambda r:(r[2],r[1]))
                for k in range(3):
                    group=pool[k*len(pool)//3:(k+1)*len(pool)//3]
                    if group:strata.append((membership,group,rng.sample(group,min(2,len(group))) if mode=='benchmark' else group))
        for membership,pop,chosen in strata:
            measured=[]
            for y,p,n in chosen:
                b,z,actual,eligible=encode_group(c,y,p);assert n==actual
                record={'season':y,'pitcher':p,'rows':n,'replay_eligible':eligible,'json_bytes':len(b),'gzip_bytes':len(z),'gzip_sha256':sha(z),'in_150':membership};measured.append(record);report['files'].append(record)
                if mode!='benchmark':write(out/'pitches'/str(y)/(str(p)+'.json.gz'),z)
                print(f'{y} {p}: {n:,} pitches | {len(z):,} bytes gzip',flush=True)
            totals=sum(r[2] for r in pop);den=sum(r['rows'] for r in measured)
            for label in ('all','150'):
                if (label=='150' and not membership) or (label=='all' and mode=='150'):continue
                dest=report['populations'][label]
                for field in ('json_bytes','gzip_bytes'):dest[field+'_estimate']=dest.get(field+'_estimate',0)+round(totals*sum(r[field] for r in measured)/den)
        if mode=='benchmark':report['estimate_note']='Stratified ratio estimate, not a measured full release or confidence bound. Does not include site code, name dictionaries or leaderboard files.'
        else:
            assert sum(r['rows'] for r in report['files'])==sum(n for _,_,n in selected)
            report['actual_export_bytes']=sum(r['gzip_bytes'] for r in report['files']);report['actual_export_rows']=sum(r['rows'] for r in report['files'])
            report['estimate_note']='Actual selected pitch shard sizes; other assets not included. Unselected population estimates not available in 150-only mode.'
        if (db.stat().st_size,db.stat().st_mtime_ns)!=(stat.st_size,stat.st_mtime_ns):raise ValueError('Source index changed during export')
        report['elapsed_seconds']=round(time.monotonic()-start,2);return report
    finally:c.close()
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=ROOT/'data/pitches.sqlite');p.add_argument('--research',type=Path,default=ROOT/'data/phase7/full');p.add_argument('--out',type=Path,default=ROOT/'data/phase8/staging');p.add_argument('--mode',choices=['benchmark','all','150'],default='benchmark');p.add_argument('--sample',action='store_true');a=p.parse_args()
    if a.mode!='benchmark' and a.out.exists() and any(a.out.iterdir()):p.error('Use an empty output directory for a candidate export (no stale shards).')
    report=run(a.db,ROOT/'public100.json',a.out,a.mode,a.sample)
    if not a.sample:
        summary=metric_summary(a.research/'leaderboards.json',a.research/'phase7_research_report.json');provenance=summary['source_feature_provenance'];assert provenance['source_audit_sha256']==report['source_audit_sha256'] and provenance['source_bytes']==report['source_bytes'] and provenance['source_mtime_ns']==report['source_mtime_ns'],'Research/index provenance mismatch'
        b=compact(summary);write(a.out/'pitcher_tunneling_summary.json',b);report['summary']={'bytes':len(b),'gzip_bytes':len(gzip.compress(b,mtime=0)),'pitcher_seasons':sum(map(len,summary['seasons'].values())),'sha256':sha(b)}
    write(a.out/'phase8_storage_report.json',json.dumps(report,indent=2).encode());print('PASS:',a.out/'phase8_storage_report.json',flush=True)
