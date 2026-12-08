"""Nonblocking, exact-ID names. Season roster first, individual batches only for missing displayed IDs."""
import json, threading, queue
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode
API='https://statsapi.mlb.com/api/v1'
# Individually confirmed directly against MLB's people endpoint.
SEED={'669236':'Jeremiah Jackson'}
def cache_path(db): return Path(db).with_suffix('.batters.json')
def read_cache(db):
    try:
        a=json.loads(cache_path(db).read_text(encoding='utf-8'));return a if isinstance(a.get('names'),dict) else {}
    except (OSError,ValueError,AttributeError): return {}
def get_people(path,params):
    u=API+path+'?'+urlencode(params)
    with urlopen(Request(u,headers={'User-Agent':'MLB-Pitch-Tunneling-Lab/5.3'}),timeout=8) as r:
        return json.load(r)['people']
class NameLookup:
    def __init__(self,db,fetch=get_people):
        self.db=Path(db);self.fetch=fetch;old=read_cache(db);self.names={str(k):v for k,v in old.get('names',{}).items() if str(k).isdigit() and isinstance(v,str) and v.strip()};self.names.update(SEED)
        self.years=set(old.get('roster_years',[])) if old.get('version')==3 else set();self.pending=set();self.attempted=set();self.errors=[];self.lock=threading.Lock();self.jobs=queue.Queue();self.ready=False
    def snapshot(self):
        with self.lock:return dict(self.names)
    def save(self):
        obj={'version':3,'source':API,'names':self.snapshot(),'roster_years':sorted(self.years),'errors':self.errors[-20:]};p=cache_path(self.db);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
    def ingest(self,people,requested=None):
        with self.lock:
            for p in people:
                k=str(p.get('id'));name=p.get('fullName')
                if k.isdigit() and isinstance(name,str) and name.strip() and (requested is None or k in requested):self.names[k]=name.strip()
    def request(self,ids):
        with self.lock:
            new={str(i) for i in ids if str(i).isdigit()}-self.names.keys()-self.pending-self.attempted
            if new:self.pending.update(new);self.jobs.put(new)
    def start(self,years):
        threading.Thread(target=self.run,args=(years,),daemon=True).start()
    def run(self,years):
        for y in years:
            if y in self.years:continue
            try:
                people=self.fetch('/sports/1/players',{'season':y,'gameType':'R','fields':'people,id,fullName'});self.ingest(people)
                if people:self.years.add(y)
                self.save()
            except Exception as e:self.errors.append(str(e));print(f'Batter roster {y}: {e}',flush=True)
        self.ready=True
        print(f'Batter name cache: {len(self.snapshot()):,} player IDs; missing displayed IDs resolved on demand.',flush=True)
        while True:
            ids=self.jobs.get()
            if ids is None:return
            with self.lock:
                needed=sorted(ids-self.names.keys(),key=int);self.attempted.update(needed);self.pending.difference_update(ids)
            for i in range(0,len(needed),50):
                batch=needed[i:i+50]
                try:self.ingest(self.fetch('/people',{'personIds':','.join(batch),'fields':'people,id,fullName'}),set(batch));self.save()
                except Exception as e:
                    self.errors.append(str(e));print(f'Batter name lookup: {e}',flush=True);break
