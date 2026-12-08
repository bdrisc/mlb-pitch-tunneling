"""Read-only validation of saved Phase 7 exports; run in existing research venv."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd

METRICS=['angle_150','angle_distance','xz_distance','mean_150','peak_150','rate_150','plate_sep','gain','flight_delta']
GROUPS={'pitcher':['season'],'arsenal':['season','type'],'sequence':['season','prev_type','type']}
MIN_PEERS=20

def audit(csv_path,json_path,report_path,checkpoint_path):
    files=[Path(x) for x in (csv_path,json_path,report_path,checkpoint_path)]
    digests={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    a=pd.read_csv(files[0]);b=pd.DataFrame(json.loads(files[1].read_text(encoding='utf-8')))
    report=json.loads(files[2].read_text(encoding='utf-8'));checkpoint=json.loads(files[3].read_text(encoding='utf-8'))
    pd.testing.assert_frame_equal(a,b[a.columns],check_dtype=False,rtol=1e-10,atol=1e-10)
    assert checkpoint['targets']==report['outcomes']
    assert not a.duplicated(['season','level','pitcher','type','prev_type']).any()
    assert (a.pairs>0).all() and (a.pairs%1==0).all()
    assert (a.qualifies==a.angle_150_count.ge(np.where(a.level.eq('pitcher'),100,30))).all()
    np.testing.assert_allclose(a.coverage,a.angle_150_count/a.pairs,rtol=1e-12,atol=1e-12)
    for k in METRICS:
        n=a[k+'_count'];v=a[k+'_mean'];assert (n.ge(0)&n.le(a.pairs)&n.mod(1).eq(0)).all();assert (v.notna()==n.gt(0)).all();assert np.isfinite(v.dropna()).all()
        if k not in ('rate_150','gain'):assert v.dropna().ge(0).all()
    assert a.loc[~a.qualifies|a.level.eq('league_sequence'),'angle_percentile'].isna().all()
    suppress=0;small=0;single=0;groups_total=0;visible=0
    for level,keys in GROUPS.items():
        q=a.loc[a.level.eq(level)&a.qualifies].copy();g=q.groupby(keys,dropna=False)['angle_150_mean'];rank=g.rank(ascending=False,pct=True)*100
        np.testing.assert_allclose(q.angle_percentile,rank,rtol=1e-10,atol=1e-10)
        sizes=g.size();groups_total+=len(sizes);small+=int((sizes<MIN_PEERS).sum());single+=int((sizes==1).sum());suppress+=int(sizes[sizes<MIN_PEERS].sum());visible+=int(sizes[sizes>=MIN_PEERS].sum())
    coverage={};max_gap=0
    for y,g in a.groupby('season'):
        expected=report['counts'][str(y)]['actual_pairs'];coverage[str(y)]={}
        for level,h in g.groupby('level'):
            assert int(h.pairs.sum())==expected
            coverage[str(y)][level]={'rows':len(h),'qualified':int(h.qualifies.sum()),'pairs':int(h.pairs.sum())}
        for k in METRICS:
            counts=[];weighted=[]
            for _,h in g.groupby('level'):
                n=h[k+'_count'];counts.append(int(n.sum()));weighted.append(float((h[k+'_mean'].fillna(0)*n).sum()/n.sum()))
            assert len(set(counts))==1
            # Underlying summaries were exported from float32 feature data; weighted recombinations can differ slightly.
            gap=max(weighted)-min(weighted);max_gap=max(max_gap,gap);assert gap<1e-4,(y,k,gap)
    assert all(hashlib.sha256(p.read_bytes()).hexdigest()==digests[p.name] for p in files)
    return dict(status='PASS',scope=report['scope'],rows=len(a),pairs=report['source_counts']['actual_pairs'],metrics=len(METRICS),coverage=coverage,peer_minimum=MIN_PEERS,peer_groups=groups_total,small_peer_groups=small,singleton_peer_groups=single,percentiles_suppressed=suppress,percentiles_retained=visible,max_weighted_mean_gap=max_gap,source_sha256=digests,source_files_unchanged=True,limitation='Export reconciliation, not independent reconstruction of all source pitches. Peer safeguard is a presentation rule, not a confidence interval.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',type=Path,default=Path(__file__).resolve().parent/'data/phase7/full');p.add_argument('--out',type=Path);p.add_argument('--uploaded',type=Path,help='Directory with (1) suffixed full-run uploads');args=p.parse_args()
    base=args.uploaded or args.folder;suffix='(1)' if args.uploaded else ''
    result=audit(*(base/(name+suffix+ext) for name,ext in [('leaderboards','.csv'),('leaderboards','.json'),('phase7_research_report','.json'),('model_checkpoint','.json')]))
    print(json.dumps(result,indent=2));
    if args.out:args.out.write_text(json.dumps(result,indent=2),encoding='utf-8')
