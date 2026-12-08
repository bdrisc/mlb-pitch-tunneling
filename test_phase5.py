import csv, gzip, json, sqlite3, tempfile, threading, unittest
from pathlib import Path
from collections import Counter
from build_index import build, ROOT
from server import connect, query, make_server

class ExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.db=Path(cls.tmp.name)/'test.sqlite';cls.report=build(db=cls.db,sample=ROOT/'sample.csv');cls.c=connect(cls.db)
    @classmethod
    def tearDownClass(cls):cls.c.close();cls.tmp.cleanup()
    def test_counts(self):
        self.assertEqual([(r['rows'],r['replay_eligible']) for r in self.report['seasons']],[(94,94),(95,95)])
    def test_reuse(self):self.assertEqual(build(db=self.db,sample=ROOT/'sample.csv')['manifest'],self.report['manifest'])
    def test_example(self):
        rows=query(self.c,'/api/pitches',dict(season='2026',pitcher='700241',game='823026',pa='5',batter=str(self.c.execute('SELECT batter FROM pitches WHERE game=823026 AND pa=5 LIMIT 1').fetchone()[0])))
        self.assertEqual([int(r['pitch_number']) for r in rows],list(range(1,12)));self.assertEqual([r['pitch_type'] for r in rows[-2:]],['SL','SI'])
    def test_filter_preserves_context(self):
        q=dict(season='2026',pitcher='700241',type='SL');pas=query(self.c,'/api/pas',q);self.assertEqual(len(pas),1);p=pas[0];self.assertEqual(p['n'],11);rows=query(self.c,'/api/pitches',{**q,'game':p['game'],'pa':p['pa'],'batter':p['batter']});self.assertGreater(len({r['pitch_type'] for r in rows}),1)
    def test_arsenal_actual(self):
        for p in query(self.c,'/api/pitchers',dict(season='all')):
            q=dict(season='all',pitcher=str(p['id']));rs=query(self.c,'/api/arsenal',q);self.assertAlmostEqual(sum(r['usage'] for r in rs),100)
            for r in rs:
                a=r['representative'];self.assertIsNotNone(a);self.assertEqual(a['pitch_type'],r['type']);self.assertEqual(a['pitcher'],str(p['id']));self.assertTrue(self.c.execute('SELECT 1 FROM pitches WHERE game=? AND pa=? AND pn=?',(a['game_pk'],a['at_bat_number'],a['pitch_number'])).fetchone())
    def test_duplicate_and_conflict(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'x.csv';lines=(ROOT/'sample.csv').read_text().splitlines();path.write_text('\n'.join(lines+[lines[1]])+'\n');db=Path(t)/'x.sqlite';r=build(db=db,sample=path);self.assertEqual(r['counts']['duplicate_extra_rows'],1);self.assertEqual(sum(x['rows'] for x in r['seasons']),189)
            with path.open(newline='') as f: reader=csv.DictReader(f);fields=reader.fieldnames;row=next(reader)
            row['plate_x']=str(float(row['plate_x'])+1)
            with path.open('a',newline='') as f:csv.DictWriter(f,fieldnames=fields).writerow(row)
            with self.assertRaisesRegex(ValueError,'Conflicting duplicate'):build(db=db,sample=path,force=True)
            with connect(db) as c:self.assertEqual(c.execute('select count(*) from pitches').fetchone()[0],189)
    def test_read_only(self):
        with self.assertRaises(sqlite3.OperationalError):self.c.execute('DELETE FROM pitches')
    def test_http(self):
        import http.client
        server=make_server(self.db,0);threading.Thread(target=server.serve_forever,daemon=True).start();h=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
        try:
            h.request('GET','/api/status');r=h.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())['mode'],'sample')
            h.request('GET','/');r=h.getresponse();self.assertEqual(r.status,200);self.assertIn(b'Explore arsenal',r.read())
        finally:h.close();server.shutdown();server.server_close()
    def test_cache_gate_and_superseded(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/'out.sqlite'
            with (ROOT/'sample.csv').open(newline='') as f:reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
            for y in (2025,2026):
                folder=root/str(y);folder.mkdir();name='statcast_2026-09-11_2026-09-15.csv.gz' if y==2026 else 'statcast_2025-01-01_2025-12-31.csv.gz'
                with gzip.open(folder/name,'wt',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(r for r in rows if r['game_year']==str(y))
            (root/'2026/statcast_2026-09-11_2026-09-14.csv.gz').write_text('intentionally unusable superseded chunk')
            with self.assertRaisesRegex(ValueError,'Baseline mismatch'):build(cache_root=root,db=db)
            self.assertFalse(db.exists());r=build(cache_root=root,db=db,allow_count_change=True);self.assertEqual(len(r['skipped_superseded']),1);self.assertEqual(sum(x['rows'] for x in r['seasons']),189)
    def test_untracked_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'x.csv';db=Path(t)/'x.sqlite'
            with (ROOT/'sample.csv').open(newline='') as f:reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
            row=next(r for r in rows if r['game_pk']=='823026' and r['pitch_number']=='5');row['vx0']='';row['pitch_type']='';row['description']='automatic_ball'
            with path.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
            build(db=db,sample=path)
            with connect(db) as c:
                p=query(c,'/api/pas',dict(season='2026',pitcher='700241'))[0];rs=query(c,'/api/pitches',dict(season='2026',pitcher='700241',game=p['game'],pa=p['pa'],batter=p['batter']));self.assertEqual(len(rs),11);self.assertFalse(rs[4]['replay_eligible']);self.assertEqual(rs[5]['pitch_number'],'6')
    def test_invalid_filter(self):
        with self.assertRaises(ValueError):query(self.c,'/api/pitchers',dict(season='2027'))
    def test_identity(self):
        self.assertEqual(len(query(self.c,'/api/pitchers',dict(season='2026'))),8)
    def test_missing_game(self):
        with self.assertRaises(ValueError):query(self.c,'/api/pitches',dict(season='2026',pitcher='700241',pa='5',batter='1'))

if __name__=='__main__':unittest.main(verbosity=2)
