"""Compare every fixture query with the original SQLite server through the actual JS adapter."""
import argparse, json, math, sys, subprocess
from pathlib import Path
NODE=r'''
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');const site=process.argv[1],queries=JSON.parse(fs.readFileSync(0,'utf8'));
global.location={href:'https://tunneling.test/project/'};global.fetch=async url=>{let name=new URL(url).pathname.replace(/^\/project\//,'');let p=path.join(site,name);return fs.existsSync(p)?new Response(fs.readFileSync(p)):new Response('',{status:404})};
vm.runInThisContext(fs.readFileSync(path.join(site,'static_api.js'),'utf8')+'\nglobal.api=StaticPitchAPI.api;');
(async()=>{let out=[];for(let [p,q] of queries)out.push(await global.api(p,q));process.stdout.write(JSON.stringify(out))})().catch(e=>{console.error(e);process.exit(1)});
'''
def check(site,db,source):
    sys.path.insert(0,str(source));from server import connect,query
    c=connect(db);names=json.loads((site/'assets/batter_names.json').read_text());queries=[];expected=[]
    def add(p,q):
        v=query(c,'/api/'+p,q,names);queries.append([p,q]);expected.append(v);return v
    for season in ['all','2025','2026']:
        for r in add('pitchers',{'season':season}):
            q={'season':season,'pitcher':str(r['id'])};add('games',q);add('filter-options',q);add('arsenal',q);pas=add('pas',q)
            for pa in pas:add('pitches',q|{'game':str(pa['game']),'pa':str(pa['pa']),'batter':str(pa['batter']) if pa['batter'] is not None else 'null'})
            if pas:
                z=q|{'game':str(pas[0]['game'])};opts=add('filter-options',z);add('pas',z)
                for f,k in [('hand','hand'),('type','ptype'),('count','count'),('batter','batter')]:
                    for x in opts[k]:add('pas',z|{f:str(x)});add('arsenal',z|{f:str(x)})
    c.close();actual=json.loads(subprocess.check_output(['node','-e',NODE,str(site)],input=json.dumps(queries).encode()))
    def eq(a,b):
        if isinstance(a,dict) and isinstance(b,dict):assert a.keys()==b.keys();[eq(a[k],b[k]) for k in a]
        elif isinstance(a,list) and isinstance(b,list):assert len(a)==len(b);[eq(x,y) for x,y in zip(a,b)]
        elif isinstance(a,(int,float)) and isinstance(b,(int,float)):assert math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10),(a,b)
        else:assert a==b,(a,b)
    for q,a,b in zip(queries,actual,expected):
        try:eq(a,b)
        except AssertionError as e:raise AssertionError((q,str(e))) from e
    return {'status':'PASS','endpoint_comparisons':len(queries),'transport':'Node 22 native DecompressionStream and SHA-256, local fetch adapter','scope':'189-pitch fixture'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--site',type=Path,required=True);a.add_argument('--db',type=Path,required=True);a.add_argument('--source',type=Path,required=True);p=a.parse_args();print(json.dumps(check(p.site,p.db,p.source),indent=2))
