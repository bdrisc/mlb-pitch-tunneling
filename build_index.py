"""Build a separate local, read-only-to-the-source Statcast index. Python stdlib only."""
import argparse, csv, gzip, json, math, os, sqlite3, time
from pathlib import Path
from collections import Counter
from trajectory import reconstruct, time_at_y, FRONT

ROOT=Path(__file__).resolve().parent
KEY=['game_pk','at_bat_number','pitch_number']
FIT=['plate_x','plate_z','vx0','vy0','vz0','ax','ay','az','release_pos_x','release_pos_y','release_pos_z']
META=['game_date','game_year','game_type','pitcher','batter','player_name','pitch_type','pitch_name','stand','p_throws','release_speed','release_extension','sz_top','sz_bot','pfx_x','pfx_z','release_spin_rate','spin_axis','description','events','balls','strikes','inning','inning_topbot','home_team','away_team']
FIELDS=KEY+FIT+META
REQUIRED=set(KEY+FIT+['pitcher','batter','pitch_type','game_type','game_date'])
EXPECTED={2025:(709909,709906,873,2430),2026:(714114,714114,868,2429)}
SCHEMA='phase5.1'
DEFAULT_CACHE=Path.home()/'Documents/GitHub/mlb-pitch-intelligence-flask/data/cache/statcast'

def numeric(v):
    try:
        x=float(v); return x if math.isfinite(x) else None
    except (TypeError,ValueError): return None

def ident(v):
    x=numeric(v)
    return int(x) if x is not None and x.is_integer() and x>=0 else None

def files_for(root, sample):
    if sample: return [(None,Path(sample))],[]
    out=[]; skipped=[]
    for year in (2025,2026):
        paths=sorted((root/str(year)).glob(f'statcast_{year}-*.csv.gz'))
        if not paths: raise ValueError(f'No chunks found for {year} in {root}')
        replacement='statcast_2026-09-11_2026-09-15.csv.gz'
        for p in paths:
            if year==2026 and p.name=='statcast_2026-09-11_2026-09-14.csv.gz' and any(q.name==replacement for q in paths): skipped.append(str(p)); continue
            out.append((year,p))
    return out,skipped

def manifest(paths):
    return [{'path':str(p.resolve()),'size':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns,'season':y} for y,p in paths]

def open_rows(path): return gzip.open(path,'rt',encoding='utf-8-sig',newline='') if path.suffix=='.gz' else path.open('r',encoding='utf-8-sig',newline='')

def build(cache_root=DEFAULT_CACHE, db=ROOT/'data/pitches.sqlite', sample=None, force=False, allow_count_change=False):
    db=Path(db).resolve(); db.parent.mkdir(parents=True,exist_ok=True); paths,skipped=files_for(Path(cache_root),sample)
    before=manifest(paths); mode='sample' if sample else 'full'; report_path=db.with_suffix('.audit.json')
    if db.exists() and not force:
        with sqlite3.connect(f'{db.as_uri()}?mode=ro',uri=True) as c:
            prior=json.loads(c.execute("select value from metadata where key='audit'").fetchone()[0])
        if prior['manifest']==before and prior['mode']==mode and prior['schema']==SCHEMA and prior['status']=='PASS':
            report_path.write_text(json.dumps(prior,indent=2),encoding='utf-8'); print('Existing validated index is current; no rebuild.',flush=True); return prior
        raise ValueError('Index exists but sources or schema changed; run with --force to rebuild atomically.')
    tmp=db.with_name(db.name+'.building');
    if tmp.exists(): raise ValueError(f'Build file already exists: {tmp}. Stop any running builder; remove only this temporary file if a previous build was interrupted.')
    c=sqlite3.connect(tmp); start=time.monotonic(); counts=Counter(); perfile=[]; conflicts=[]
    try:
        c.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=MEMORY;
        CREATE TABLE pitches(game INTEGER NOT NULL,pa INTEGER NOT NULL,pn INTEGER NOT NULL,season INTEGER NOT NULL,pitcher INTEGER,batter INTEGER,name TEXT,date TEXT,home TEXT,away TEXT,hand TEXT,ptype TEXT,count TEXT,eligible INTEGER NOT NULL,flight REAL,residual REAL,core TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(game,pa,pn)) WITHOUT ROWID;
        CREATE TEMP TABLE incoming AS SELECT * FROM pitches WHERE 0; CREATE INDEX temp.idx_incoming_key ON incoming(game,pa,pn);
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);''')
        sql='INSERT INTO incoming VALUES('+','.join('?'*18)+')'
        for ix,(expected,path) in enumerate(paths,1):
            batch=[]; n=0; kept=0
            with open_rows(path) as f:
                reader=csv.DictReader(f)
                if not reader.fieldnames or REQUIRED-set(reader.fieldnames): raise ValueError(f'{path}: missing columns {sorted(REQUIRED-set(reader.fieldnames or []))}')
                for r in reader:
                    n+=1
                    if r.get('game_type')!='R': counts['non_regular']+=1; continue
                    counts['regular_input']+=1
                    keys=[ident(r.get(k)) for k in KEY]; season=ident(r.get('game_year')) or ident(str(r.get('game_date',''))[:4])
                    if None in keys or min(keys)<=0: counts['missing_keys']+=1; continue
                    if season not in EXPECTED or (expected is not None and season!=expected): raise ValueError(f'Unexpected season {season} in {path}')
                    pitcher,batter=ident(r.get('pitcher')),ident(r.get('batter'))
                    row={k:r.get(k,'') or '' for k in FIELDS}; row['game_year']=str(season)
                    for k,v in zip(KEY,keys): row[k]=str(v)
                    for k,v in [('pitcher',pitcher),('batter',batter)]: row[k]='' if v is None else str(v)
                    eligible=0; flight=residual=None
                    try:
                        t=reconstruct(row); tt=time_at_y(t.vy,t.ay,FRONT+23.8)
                        if not (float(row['release_pos_y'])>FRONT+23.8 and t.release_t<tt<t.front_t and tt>0): raise ValueError('Invalid tunnel plane')
                        eligible=1; flight=t.duration*1000; residual=t.release_error_inches
                    except (ValueError,TypeError,KeyError,OverflowError): pass
                    core=json.dumps([season,pitcher,batter]+[numeric(row[k]) for k in FIT],separators=(',',':'))
                    count=f"{ident(row['balls'])}-{ident(row['strikes'])}" if ident(row['balls']) is not None and ident(row['strikes']) is not None else ''
                    batch.append((*keys,season,pitcher,batter,row['player_name'],row['game_date'],row['home_team'],row['away_team'],row['stand'],row['pitch_type'],count,eligible,flight,residual,core,json.dumps(row,separators=(',',':'))));kept+=1
                    if len(batch)>=10000: flush(c,batch,sql,counts,conflicts);batch=[]
                if batch: flush(c,batch,sql,counts,conflicts)
            perfile.append({'file':path.name,'rows':n,'regular_keyed':kept}); print(f'[{ix}/{len(paths)}] {path.name}: {kept:,} regular-season keyed rows',flush=True)
        if manifest(files_for(Path(cache_root),sample)[0])!=before: raise ValueError('Source files changed during build; rerun after cache refresh completes.')
        if counts['missing_keys'] or counts['conflicts']: raise ValueError(f'Missing keys or conflicting duplicate trajectories/identities: {dict(counts)}; examples {conflicts}')
        c.executescript('''CREATE INDEX idx_pitcher ON pitches(season,pitcher,date,game,pa,pn); CREATE INDEX idx_pitcher_all ON pitches(pitcher,season,game,pa,pn); CREATE INDEX idx_arsenal ON pitches(pitcher,season,ptype,hand,count,eligible); ANALYZE;''')
        seasons=[]
        for y,n,e,p,g,odd in c.execute('SELECT season,count(*),sum(eligible),count(distinct pitcher),count(distinct game),sum(eligible AND (flight<250 OR flight>700)) FROM pitches GROUP BY season ORDER BY season'):
            seasons.append(dict(season=y,rows=n,replay_eligible=e,pitchers=p,games=g,unusual_flight=odd,baseline_match=(n,e,p,g)==EXPECTED[y] if not sample else None))
        if not sample and (len(seasons)!=2 or not all(r['baseline_match'] for r in seasons)) and not allow_count_change: raise ValueError(f'Baseline mismatch: {seasons}. Review the source change; --allow-count-change only for intentional changes.')
        if not seasons: raise ValueError('Empty index')
        if c.execute('PRAGMA quick_check').fetchone()[0]!='ok': raise ValueError('SQLite integrity check failed')
        report=dict(schema=SCHEMA,status='PASS',mode=mode,seasons=seasons,manifest=before,skipped_superseded=skipped,counts=dict(counts),files=perfile,baseline_override=allow_count_change,elapsed_seconds=round(time.monotonic()-start,2))
        c.execute('INSERT INTO metadata VALUES (?,?)',('audit',json.dumps(report,separators=(',',':'))));c.commit();c.close();os.replace(tmp,db)
        report_path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(seasons,indent=2),flush=True);return report
    except Exception:
        c.close();tmp.unlink(missing_ok=True);raise

def flush(c,batch,sql,counts,conflicts):
    c.execute('DELETE FROM incoming');c.executemany(sql,batch)
    # Detect conflicts within this batch and across previously indexed intervals.
    bad=c.execute('SELECT game,pa,pn FROM incoming GROUP BY game,pa,pn HAVING count(distinct core)>1 LIMIT 10').fetchall()
    bad2=c.execute('SELECT i.game,i.pa,i.pn FROM incoming i JOIN pitches p USING(game,pa,pn) WHERE i.core<>p.core LIMIT 10').fetchall()
    if bad or bad2: counts['conflicts']+=len(bad)+len(bad2);conflicts.extend((bad+bad2)[:10]);raise ValueError(f'Conflicting duplicate keys: {conflicts[:10]}')
    prev=c.total_changes
    c.execute('INSERT OR IGNORE INTO pitches SELECT * FROM incoming')
    counts['duplicate_extra_rows']+=len(batch)-(c.total_changes-prev)
    # For non-core metadata differences, retain last source row deterministically and audit the count.
    counts['metadata_difference_rows']+=c.execute('SELECT count(*) FROM incoming i JOIN pitches p USING(game,pa,pn) WHERE i.payload<>p.payload').fetchone()[0]
    c.execute('INSERT OR REPLACE INTO pitches SELECT i.* FROM incoming i JOIN pitches p USING(game,pa,pn) WHERE i.payload<>p.payload AND i.rowid=(SELECT max(j.rowid) FROM incoming j WHERE j.game=i.game AND j.pa=i.pa AND j.pn=i.pn) ORDER BY i.rowid');c.commit()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache-root',type=Path,default=DEFAULT_CACHE);p.add_argument('--db',type=Path);p.add_argument('--sample',type=Path);p.add_argument('--force',action='store_true');p.add_argument('--allow-count-change',action='store_true');a=p.parse_args();build(a.cache_root,a.db or ROOT/('data/sample.sqlite' if a.sample else 'data/pitches.sqlite'),a.sample,a.force,a.allow_count_change)
