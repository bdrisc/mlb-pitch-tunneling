"""Local-only pitch explorer. Serves indexed queries, never edits the source cache."""
import argparse, json, sqlite3, statistics, math, webbrowser
from collections import defaultdict
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from build_index import ROOT, SCHEMA, numeric
from batter_names import NameLookup

FEATURES=['release_speed','pfx_x','pfx_z','release_pos_x','release_pos_y','release_pos_z']

def connect(db):
    c=sqlite3.connect(f'{Path(db).resolve().as_uri()}?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c

def args_for(q, pitcher=True, filters=True):
    clauses=[];v=[]
    if q.get('season','all')!='all':
        y=int(q['season']);
        if y not in (2025,2026): raise ValueError('Unsupported season')
        clauses.append('season=?');v.append(y)
    if pitcher:
        p=int(q['pitcher']);clauses.append('pitcher=?');v.append(p)
    if q.get('game','all')!='all': clauses.append('game=?');v.append(int(q['game']))
    if filters:
        for key,col in [('hand','hand'),('type','ptype'),('count','count'),('batter','batter')]:
            if q.get(key,'all')!='all': clauses.append(col+'=?');v.append(int(q[key]) if key=='batter' else q[key])
    return ' AND '.join(clauses) or '1',v

def actual(r): return r['ptype'] not in ('','UN',None) and json.loads(r['payload']).get('description') not in ('automatic_ball','automatic_strike')

def packed(r):
    p=json.loads(r['payload']);p['replay_eligible']=bool(r['eligible']) and actual(r);p['flight_time_ms']=r['flight'];p['release_fit_residual_inches']=r['residual'];return p

def query(c,path,q,batter_names=None):
    batter_names=batter_names or {}
    def enrich(r):
        r['batter_name']=batter_names.get(str(r.get('batter')))
        return r
    if path=='/api/batter-names': return batter_names
    if path=='/api/status':
        a=json.loads(c.execute("SELECT value FROM metadata WHERE key='audit'").fetchone()[0]);return {k:a[k] for k in ['schema','mode','status','seasons','baseline_override']}
    if path=='/api/pitchers':
        w,v=args_for(q,False,False)
        # Aggregate using the small covering index, then read one name per pitcher.
        season=q.get('season','all'); extra=' AND p.season=?' if season!='all' else ''
        return [dict(r) for r in c.execute(f'''WITH ids AS (SELECT pitcher id,count(*) n FROM pitches INDEXED BY idx_pitcher WHERE {w} AND pitcher IS NOT NULL GROUP BY pitcher) SELECT id,(SELECT p.name FROM pitches p INDEXED BY idx_pitcher_all WHERE p.pitcher=ids.id{extra} ORDER BY p.season DESC,p.game DESC,p.pa DESC,p.pn DESC LIMIT 1) name,n FROM ids ORDER BY name,id''',v+([int(season)] if extra else []))]
    if path=='/api/games':
        q={**q,'game':'all'};w,v=args_for(q,True,False);return [dict(r) for r in c.execute(f'SELECT game,max(date) date,max(home) home,max(away) away,count(*) n FROM pitches WHERE {w} GROUP BY game ORDER BY date DESC,game DESC',v)]
    if path=='/api/filter-options':
        w,v=args_for(q,True,False);return {col:[r[0] for r in c.execute(f'SELECT DISTINCT {col} FROM pitches WHERE {w} AND {col} IS NOT NULL AND {col}<>\'\' ORDER BY {col}',v)] for col in ('ptype','hand','count','batter')}
    if path=='/api/pas':
        base,bv=args_for(q,True,False);condition,cv=args_for({**q,'season':'all','game':'all'},False,True)
        # Single bounded pitcher scan; qualify groups without dropping their other pitches.
        return [enrich(dict(r)) for r in c.execute(f'''SELECT game,pa,batter,max(date) date,max(home) home,max(away) away,count(*) n,sum(eligible) eligible FROM pitches WHERE {base} GROUP BY game,pa,batter HAVING max(CASE WHEN {condition} THEN 1 ELSE 0 END)=1 ORDER BY date DESC,game DESC,pa''',bv+cv)]
    if path=='/api/pitches':
        w,v=args_for(q,True,False);pa=int(q['pa']);batter=None if q['batter']=='null' else int(q['batter']);rows=c.execute(f'SELECT * FROM pitches WHERE {w} AND pa=? AND batter IS ? ORDER BY pn',v+[pa,batter]).fetchall()
        if q.get('game','all')=='all': raise ValueError('Game required for a PA')
        return [enrich(packed(r)) for r in rows]
    if path=='/api/arsenal':
        w,v=args_for(q);groups=defaultdict(list)
        for r in c.execute(f'SELECT * FROM pitches WHERE {w} ORDER BY game,pa,pn',v):
            if actual(r): groups[r['ptype']].append(packed(r))
        result=[];total=sum(map(len,groups.values()))
        for typ,rows in groups.items():
            eligible=[r for r in rows if r['replay_eligible']];complete=[(r,[numeric(r[k]) for k in FEATURES]) for r in eligible];complete=[(r,x) for r,x in complete if None not in x]
            representative=None
            if complete:
                cols=list(zip(*(x for _,x in complete)));centers=[statistics.median(x) for x in cols];floors=[1,.05,.05,.1,.1,.1];scales=[max(f,statistics.pstdev(x)) for f,x in zip(floors,cols)]
                representative=min(complete,key=lambda rx:sum(((a-b)/s)**2 for a,b,s in zip(rx[1],centers,scales)))[0]
            def avg(k):
                x=[numeric(r[k]) for r in rows];x=[v for v in x if v is not None];return statistics.mean(x) if x else None
            result.append(dict(type=typ,n=len(rows),eligible=len(eligible),representative_candidates=len(complete),usage=100*len(rows)/total,velo=avg('release_speed'),pfx_z=avg('pfx_z'),pfx_x=avg('pfx_x'),representative=enrich(representative) if representative else None))
        return sorted(result,key=lambda r:(-r['n'],r['type']))
    raise ValueError('Unknown endpoint')

def make_server(db,port=8056,lookup=None):
    with connect(db) as c:
        status=query(c,'/api/status',{});assert status['schema']==SCHEMA and status['status']=='PASS','Unsupported or unvalidated index'
    lookup=lookup or NameLookup(db)
    lookup.start([r['season'] for r in status['seasons']])
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u=urlparse(self.path);q={k:v[-1] for k,v in parse_qs(u.query).items()}
            try:
                if u.path=='/': payload=(ROOT/'explorer.html').read_bytes();ctype='text/html; charset=utf-8'
                elif u.path=='/research': payload=(ROOT/'research.html').read_bytes();ctype='text/html; charset=utf-8'
                elif u.path in ('/api/research/report','/api/research/leaderboards'):
                    scope=q.get('scope','full')
                    if scope not in ('full','pilot'):raise ValueError('Unknown research scope')
                    file=ROOT/'data'/'phase7'/scope/('phase7_research_report.json' if u.path.endswith('/report') else 'leaderboards.json')
                    if not file.exists():payload=b'{"status":"NOT_RUN"}'
                    else:payload=file.read_bytes()
                    ctype='application/json'
                elif u.path.startswith('/api/'):
                    with connect(db) as c: result=query(c,u.path,q,lookup.snapshot())
                    if u.path=='/api/filter-options':lookup.request(result['batter'])
                    elif u.path in ('/api/pas','/api/pitches'):lookup.request(r.get('batter') for r in result)
                    elif u.path=='/api/arsenal':lookup.request(r['representative'].get('batter') for r in result if r['representative'])
                    payload=json.dumps(result,allow_nan=False,separators=(',',':')).encode();ctype='application/json'
                else: self.send_error(404);return
                self.send_response(200);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(payload)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload)
            except (ValueError,KeyError,TypeError) as e:
                self.send_error(400,str(e))
            except (sqlite3.Error,OSError) as e:
                self.send_error(500,str(e))
        def log_message(self,*args): pass
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=ROOT/'data/pitches.sqlite');p.add_argument('--port',type=int,default=8056);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if not a.db.exists(): p.error('Index missing. Run build_index.py first.')
    s=make_server(a.db,a.port);url=f'http://127.0.0.1:{s.server_port}';print(f'Pitch explorer: {url} (Ctrl+C to stop)',flush=True)
    if not a.no_browser:webbrowser.open(url)
    try:s.serve_forever()
    except KeyboardInterrupt:pass
    finally:s.server_close()
