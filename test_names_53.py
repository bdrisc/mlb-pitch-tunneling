import tempfile, unittest, threading, hashlib, json, time
from pathlib import Path
from build_index import build,ROOT
from batter_names import NameLookup,cache_path
from server import make_server,connect,query
class NamesTests(unittest.TestCase):
 def test_nonblocking_and_exact_ids(self):
  with tempfile.TemporaryDirectory() as d:
   db=Path(d)/'sample.sqlite';build(db=db,sample=ROOT/'sample.csv');before=hashlib.sha256(db.read_bytes()).hexdigest()
   gate=threading.Event();seen=[]
   def fake(path,params):
    seen.append((path,params));gate.wait(3)
    if path.endswith('/players'):return [{'id':123,'fullName':'Roster Player'}]
    return [{'id':int(k),'fullName':'Test '+k} for k in params['personIds'].split(',')]+[{'id':9999,'fullName':'Do not accept'}]
   lookup=NameLookup(db,fetch=fake);server=make_server(db,0,lookup=lookup)
   self.assertEqual(lookup.snapshot()['669236'],'Jeremiah Jackson');self.assertFalse(lookup.ready)
   lookup.request([555]);gate.set()
   for _ in range(100):
    if cache_path(db).exists() and '555' in lookup.snapshot() and '555' in json.loads(cache_path(db).read_text())['names']:break
    time.sleep(.03)
   self.assertEqual(lookup.snapshot()['555'],'Test 555');self.assertNotIn('9999',lookup.snapshot());self.assertTrue(lookup.ready)
   self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(),before)
   self.assertEqual(NameLookup(db).snapshot()['555'],'Test 555');lookup.jobs.put(None);server.server_close()
 def test_no_network_fallback(self):
  with tempfile.TemporaryDirectory() as d:
   db=Path(d)/'fake.sqlite';db.touch()
   def fail(*args):raise OSError('offline')
   lookup=NameLookup(db,fetch=fail);lookup.start([2025,2026]);lookup.request([999]);
   for _ in range(100):
    if len(lookup.errors)>=3:break
    time.sleep(.01)
   self.assertEqual(lookup.snapshot()['669236'],'Jeremiah Jackson');self.assertNotIn('999',lookup.snapshot());self.assertGreaterEqual(len(lookup.errors),3);lookup.jobs.put(None)
if __name__=='__main__':unittest.main()
