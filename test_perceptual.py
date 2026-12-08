import csv,json,subprocess,math,unittest
from pathlib import Path
from itertools import combinations
from trajectory import reconstruct
from phase6_audit import groups,metrics,end_visible,angle
ROOT=Path(__file__).resolve().parent

def js_pitch(r):
    a=reconstruct(r);return dict(x=a.x50,y=50,z=a.z50,vx=a.vx,vy=a.vy,vz=a.vz,ax=a.ax,ay=a.ay,az=a.az,start=a.release_t,end=a.front_t,visualEnd=end_visible(a),hand=r['stand'])

class TestOptics(unittest.TestCase):
    def test_known_angles(self):
        self.assertAlmostEqual(angle((1,0,0),(0,1,0),(0,0,0)),90);self.assertAlmostEqual(angle((1,0,0),(2,0,0),(0,0,0)),0);self.assertAlmostEqual(angle((1,0,0),(-1,0,0),(0,0,0)),180)
    def test_all_pairs(self):
        with (ROOT/'sample.csv').open(newline='',encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
        pairs=[(a,b) for g in groups(rows) for a,b in combinations(g,2)]
        requests=[];expected=[]
        for a,b in pairs:
            for mode,v in [('distance',23.8),('time',150),('time',225)]:
                requests.append([js_pitch(a),js_pitch(b),mode,v,'auto']);expected.append(metrics(reconstruct(a),reconstruct(b),a,b,mode,v))
        js="const P=require('./perceptual.js');let s='';process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>console.log(JSON.stringify(JSON.parse(s).map(r=>{let m=P.compute(...r);if(m.profile)delete m.profile.points;return m}))));"
        actual=json.loads(subprocess.run(['node','-e',js],cwd=ROOT,input=json.dumps(requests),text=True,capture_output=True,check=True).stdout)
        maxerr=0;valid=0
        def compare(a,b):
            nonlocal maxerr
            if a is None or b is None:self.assertIs(a,b);return
            if isinstance(a,dict):
                self.assertEqual(set(a),set(b))
                for k in a:compare(a[k],b[k])
            elif isinstance(a,(tuple,list)):
                self.assertEqual(len(a),len(b))
                for x,y in zip(a,b):compare(x,y)
            else:
                err=abs(a-b);maxerr=max(maxerr,err);self.assertLess(err,1e-7)
        for a,b in zip(actual,expected):compare(a,b);valid+=a['point'] is not None
        self.assertEqual(len(actual),len(requests));print(f'{len(pairs)} pairs, {len(requests)} definitions, {valid} valid; max absolute difference {maxerr:.3g}')
        (ROOT/'perceptual_validation.json').write_text(json.dumps({'status':'PASS','pairs':len(pairs),'comparisons':len(requests),'valid':valid,'max_absolute_discrepancy_mixed_units':maxerr},indent=2))
    def test_edge_cases(self):
        js="""const P=require('./perceptual.js');const assert=require('node:assert/strict');let p={x:0,y:50,z:5,vx:0,vy:-120,vz:0,ax:0,ay:0,az:0,start:0,end:.4,visualEnd:.4,hand:'R'};let r=P.compute(p,p,'time',150);assert.equal(r.point.angle,0);assert.equal(r.profile.mean,0);assert.equal(r.profile.rate,0);let q={...p,hand:'L'};assert.equal(P.compute(p,q,'time',150).point,null);assert.equal(P.compute(p,q,'time',150,'L').point.angle,0);assert.equal(P.compute(p,{...p,visualEnd:.1},'time',150).point,null);assert.equal(P.compute(p,p,'time',500).point,null);assert.equal(P.compute(p,{...p,visualEnd:.35},'time',150).point,null);assert.equal(P.fullProfile(p,{...p,visualEnd:.35},'auto','remaining'),null);assert.equal(P.fullProfile(p,{...p,visualEnd:.35},'auto','elapsed').ms,350);assert.equal(P.fullProfile(p,p).mean,0);assert.equal(P.compute(p,p,'distance',100).point,null);let z={...p,x:2};assert.equal(P.compute(p,z,'time',150).point.angle,P.compute(z,p,'time',150).point.angle);assert.equal(P.sensitivity(p,p).length,7);"""
        subprocess.run(['node','-e',js],cwd=ROOT,check=True)
if __name__=='__main__':unittest.main()
