import csv, hashlib, json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
from build_index import build as build_index
from phase7_features import pack_pairs,build,load,ROOT
from phase7_study import prepare,study,priors,run,leaderboard,contact_join
from phase6_audit import metrics,adjacent
from trajectory import reconstruct

class ResearchTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    with (ROOT/'sample.csv').open(newline='',encoding='utf-8-sig') as f:cls.rows=sorted(csv.DictReader(f),key=lambda r:(int(r['game_pk']),int(r['at_bat_number']),int(r['pitch_number'])))
    cls.df,cls.counts=pack_pairs(cls.rows)
 def test_geometry_parity(self):
    self.assertEqual(len(self.df),173);self.assertEqual(self.counts['pitches'],189);self.assertEqual(self.df.angle_150.notna().sum(),157);self.assertEqual(self.df.angle_distance.notna().sum(),173)
    index=self.df.set_index(['game','pa','pn']);maxerr=0;cases=0
    for a,b in adjacent(self.rows):
      r=index.loc[tuple(int(b[k]) for k in ['game_pk','at_bat_number','pitch_number'])]
      for mode,value,label in [('distance',23.8,'distance'),('time',150,'150')]:
        m=metrics(reconstruct(a),reconstruct(b),a,b,mode,value);cases+=1
        if not m['point']:self.assertTrue(np.isnan(r['angle_'+label]));continue
        for x,k in [('angle','angle'),('xz','xz'),('sizeDelta','size')]:self.assertAlmostEqual(m['point'][x],r[k+'_'+label],places=8)
        for k in ('mean','peak','rate'):
          err=abs(m['profile'][k]-r[k+'_'+label]);maxerr=max(maxerr,err);self.assertLess(err,1e-8)
    print('Independent parity',cases,'cases; max profile error',maxerr,flush=True)
 def test_no_bridge_and_ground(self):
    a,b=next(adjacent(self.rows));c=dict(b,pitch_number=str(int(a['pitch_number'])+2));mid=dict(b,pitch_number=str(int(a['pitch_number'])+1),description='automatic_ball',pitch_type='')
    self.assertTrue(pack_pairs([a,c])[0].empty);self.assertTrue(pack_pairs([a,mid,c])[0].empty)
    self.assertTrue(self.df.loc[self.df.ground==1,['angle_150','plate_sep','flight_delta']].isna().all().all())
 def test_cache_contact_and_report(self):
    with tempfile.TemporaryDirectory() as tmp:
      p=Path(tmp);f=p/'source.csv';r=pd.read_csv(ROOT/'sample.csv');r['launch_speed']=95.5;r['estimated_woba_using_speedangle']=.4;r['delta_run_exp']=.01;r.to_csv(f,index=False)
      db=p/'sample.sqlite';build_index(db=db,sample=f);before=hashlib.sha256(db.read_bytes()).hexdigest();cache=p/'cache';m=build(db,cache,64);self.assertTrue(m['complete']);self.assertEqual(m['counts']['actual_pairs'],173)
      m2=build(db,cache,64);self.assertEqual(m['chunks'],m2['chunks']);df,_=load(cache);self.assertEqual(len(df),173);joined,contact=contact_join(df,db,cache);self.assertEqual(contact['exact_key_match_count'],173);self.assertTrue((joined.launch_speed==95.5).all());self.assertEqual(contact_join(df,db,cache)[1]['unmatched'],0)
      report=run(SimpleNamespace(cache=cache,db=db,out=p/'out',contact=True,cap=100,iterations=2));self.assertEqual(report['scope'],'PILOT');self.assertEqual(report['status'],'PARTIAL');self.assertIn('run_value',report['outcomes']);self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(),before);self.assertTrue((p/'out'/'leaderboards.json').exists());self.assertEqual(report['contact']['exact_key_match_count'],173)
      # Detect damaged chunk rather than trusting filename.
      chunk=next(cache.glob('2025-*.csv.gz'));chunk.write_bytes(chunk.read_bytes()+b'x');with_error=False
      try:load(cache)
      except AssertionError:with_error=True
      self.assertTrue(with_error)
 def test_temporal_priors_and_model_selection(self):
    base=prepare(self.df);rng=np.random.default_rng(7);frames=[]
    for i,(y,m) in enumerate([(2025,5),(2025,9),(2026,5)]):
      p=base.loc[base.common].sample(500,replace=True,random_state=i).copy();p['season']=y;p['date']=pd.Timestamp(year=y,month=m,day=1)+pd.to_timedelta(rng.integers(0,24,len(p)),unit='D');p['game']=i*1000+rng.integers(0,24,len(p));p['whiff']=rng.binomial(1,.3,len(p));p['run_value']=rng.normal(0,.1,len(p));frames.append(p)
    df=pd.concat(frames,ignore_index=True);a=study(df,'whiff',500,2);b=df.copy();b.loc[b.season==2026,'whiff']=1-b.loc[b.season==2026,'whiff'];z=study(b,'whiff',500,2)
    self.assertEqual(a['status'],'PASS');self.assertEqual(a['selected_definition_2025'],z['selected_definition_2025']);self.assertEqual(a['selected_model_2025'],z['selected_model_2025']);self.assertEqual({k:v['development'] for k,v in a['models'].items()},{k:v['development'] for k,v in z['models'].items()});self.assertEqual(study(df,'run_value',500,2)['score_type'],'mse')
    p=pd.DataFrame({'date':pd.to_datetime(['2025-05-01','2025-05-01','2025-05-02','2026-05-01']),'pitcher':[1]*4,'batter':[2]*4,'whiff':[1.,0.,1.,0.]});q=priors(p,np.array([True,True,True,False]),'whiff');self.assertEqual(q.pitcher_prior.iloc[0],.25);self.assertEqual(q.pitcher_prior.iloc[1],.25);self.assertAlmostEqual(q.pitcher_prior.iloc[2],13.5/52);self.assertAlmostEqual(q.pitcher_prior.iloc[3],14.5/53)
 def test_qualification(self):
    r=leaderboard(prepare(self.df));self.assertTrue({'pitcher','arsenal','sequence','league_sequence'}<=set(r.level));self.assertTrue((r.loc[r.qualifies&(r.level=='pitcher'),'angle_150_count']>=100).all());self.assertTrue((r.loc[r.qualifies&(r.level!='pitcher'),'angle_150_count']>=30).all())
if __name__=='__main__':unittest.main(verbosity=2)
