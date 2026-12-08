"""Build a LOCAL, reviewable static candidate from a validated Phase 8 export. Never publishes."""
import argparse, gzip, hashlib, json, shutil, sqlite3
from pathlib import Path
from phase8_export import run, compact, sha, metric_summary, load, write, FIELDS
ROOT=Path(__file__).resolve().parent

def build(db,research,export,out,templates,mode='all',sample=False):
    if out.exists() and any(out.iterdir()):raise ValueError('Output directory must be empty')
    if not export.exists() or not any(export.iterdir()):
        report=run(db,ROOT/'public100.json',export,mode,sample);write(export/'phase8_storage_report.json',compact(report))
    report=load(export/'phase8_storage_report.json')
    if report['status']!='PASS' or report['mode']!=mode or (report['source_mode']!='full' and not sample):raise ValueError('Wrong export mode or unvalidated export')
    with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as c:
        raw=c.execute("SELECT value FROM metadata WHERE key='audit'").fetchone()[0];audit=json.loads(raw)
        if sha(raw.encode())!=report['source_audit_sha256'] or (db.stat().st_size,db.stat().st_mtime_ns)!=(report['source_bytes'],report['source_mtime_ns']):raise ValueError('Export/index mismatch')
        ids=set();batters=set();files=[];season_counts={};keys=set();pair_counts={};expected=report['populations'][mode]['pitches']
        for f in report['files']:
            y,p=f['season'],f['pitcher'];key=(y,p)
            if key in keys:raise ValueError('Duplicate shard')
            keys.add(key);path=Path('pitches')/str(y)/(str(p)+'.json.gz');b=(export/path).read_bytes()
            if sha(b)!=f['gzip_sha256'] or len(b)!=f['gzip_bytes']:raise ValueError('Shard integrity mismatch: '+str(path))
            d=json.loads(gzip.decompress(b));assert d['schema']=='tunneling-export-1' and d['fields']==FIELDS and len(d['rows'])==f['rows'];pi=FIELDS.index('pitcher');yi=FIELDS.index('game_year');bi=FIELDS.index('batter');gi=FIELDS.index('game_pk')
            assert all(int(r[pi])==p and int(r[yi])==y for r in d['rows']);batters.update(r[bi] for r in d['rows'] if r[bi]);ids.add(p)
            ai,ni,ti,di=[FIELDS.index(k) for k in ('at_bat_number','pitch_number','pitch_type','description')]
            def actual(r):return r[ti] not in ('','UN',None) and r[di] not in ('automatic_ball','automatic_strike','intent_ball','pitchout')
            pair_counts[key]=sum(a[gi]==b[gi] and a[ai]==b[ai] and a[bi]==b[bi] and bool(b[bi]) and int(b[ni])==int(a[ni])+1 and actual(a) and actual(b) for a,b in zip(d['rows'],d['rows'][1:]))
            name=c.execute('SELECT name FROM pitches WHERE season=? AND pitcher=? ORDER BY game DESC,pa DESC,pn DESC LIMIT 1',(y,p)).fetchone()[0]
            season_counts[y]=season_counts.get(y,0)+f['rows'];files.append({k:f[k] for k in ('season','pitcher','rows','replay_eligible','gzip_sha256','gzip_bytes')}|{'name':name})
            write(out/'assets'/path,b)
        assert sum(season_counts.values())==expected and len(keys)==report['populations'][mode]['pitcher_seasons'] and len(ids)==report['populations'][mode]['pitchers']
        actual_keys={(y,p,n) for y,p,n in c.execute('SELECT season,pitcher,count(*) FROM pitches WHERE pitcher IS NOT NULL GROUP BY season,pitcher') if mode=='all' or p in set(report['fallback_150_ids'])}
        assert {(f['season'],f['pitcher'],f['rows']) for f in files}==actual_keys
    names_path=db.with_suffix('.batters.json');names=load(names_path).get('names',{}) if names_path.exists() else {};names={k:v for k,v in names.items() if k in batters and isinstance(v,str) and v.strip()}
    write(out/'assets/batter_names.json',compact(names));missing=sorted(batters-names.keys(),key=int)
    manifest={'schema':'tunneling-export-1','status':'PASS','coverage':mode,'source_audit_sha256':report['source_audit_sha256'],'index_status':{'schema':audit['schema'],'status':'PASS','mode':'sample' if sample else ('full' if mode=='all' else 'public150'),'seasons':[{'season':y,'rows':n} for y,n in sorted(season_counts.items())],'baseline_override':audit['baseline_override']},'files':files,'batter_names':{'resolved':len(names),'missing':len(missing)}}
    if not sample:
        summary=metric_summary(research/'leaderboards.json',research/'phase7_research_report.json');prov=summary['source_feature_provenance'];assert all(prov[k]==report[k] for k in ('source_audit_sha256','source_bytes','source_mtime_ns'))
        # Do not publish filesystem provenance or raw prediction experiments.
        summary={k:v for k,v in summary.items() if k!='source_feature_provenance'};b=compact(summary);write(out/'assets/pitcher_tunneling_summary.json',b)
        r=load(research/'phase7_research_report.json');desc={k:r[k] for k in ('status','scope','counts','distributions','reliability')};write(out/'assets/leaderboard_report.json',compact(desc));z=gzip.compress(compact(load(research/'leaderboards.json')),mtime=0);write(out/'assets/leaderboards.json.gz',z);manifest['leaderboards']={'gzip_sha256':sha(z),'summary_sha256':sha(b)}
        summary_keys={(int(y),int(p)) for y,rows in summary['seasons'].items() for p in rows};missing_summary=sorted(keys-summary_keys);assert all(n==summary['seasons'].get(str(y),{}).get(str(p),{}).get('pairs',0) for (y,p),n in pair_counts.items()), 'Summary denominator differs from exact pitch shard pairs';assert sum(v['pairs'] for y in summary['seasons'].values() for v in y.values())==sum(r['counts'][y]['actual_pairs'] for y in ('2025','2026'))
    else:missing_summary=[]
    write(out/'assets/manifest.json',compact(manifest));shutil.copyfile(templates/'static_api.js',out/'static_api.js');shutil.copyfile(templates/'index.html',out/'index.html');shutil.copyfile(templates/'leaderboards.html',out/'leaderboards.html');write(out/'.nojekyll',b'')
    size=sum(p.stat().st_size for p in out.rglob('*') if p.is_file());result={'status':'PASS' if size<700_000_000 else 'SIZE_REVIEW','scope':mode,'source_mode':report['source_mode'],'actual_pitch_bytes':sum(f['gzip_bytes'] for f in files),'site_bytes':size,'pitch_rows':expected,'pitcher_seasons':len(keys),'pitchers':len(ids),'missing_batter_names':missing,'pitcher_seasons_without_summary':[list(x) for x in missing_summary],'manifest_sha256':sha((out/'assets/manifest.json').read_bytes()),'public_release_approved':False}
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=ROOT/'data/pitches.sqlite');p.add_argument('--research',type=Path,default=ROOT/'data/phase7/full');p.add_argument('--export',type=Path,default=ROOT/'data/phase8/export_all');p.add_argument('--out',type=Path,default=ROOT/'data/phase8/site_candidate');p.add_argument('--templates',type=Path,default=ROOT/'phase8_static');p.add_argument('--mode',choices=['all','150'],default='all');p.add_argument('--sample',action='store_true');a=p.parse_args();r=build(a.db,a.research,a.export,a.out,a.templates,a.mode,a.sample);path=a.out.parent/'phase8_release_report.json';write(path,json.dumps(r,indent=2).encode());print(json.dumps({k:v for k,v in r.items() if k!='missing_batter_names'},indent=2));print('Missing batter names:',len(r['missing_batter_names']));print('Report:',path)
