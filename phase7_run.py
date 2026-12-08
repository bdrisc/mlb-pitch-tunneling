"""Explicit pilot/full command. Never called by the explorer launcher."""
import argparse
from pathlib import Path
from phase7_features import ROOT,build
from phase7_study import run
p=argparse.ArgumentParser();p.add_argument('--scope',choices=['pilot','full'],required=True);p.add_argument('--db',type=Path,default=ROOT/'data/pitches.sqlite');p.add_argument('--games-per-season',type=int,default=64);p.add_argument('--no-contact',action='store_true');p.add_argument('--cap',type=int,default=200000);p.add_argument('--iterations',type=int,default=60);a=p.parse_args();a.cache=ROOT/'data'/'phase7'/('pilot_features' if a.scope=='pilot' else 'full_features');a.out=ROOT/'data'/'phase7'/a.scope;a.contact=a.scope=='full' and not a.no_contact
if a.scope=='pilot' and not 1<=a.games_per_season<=500:p.error('Pilot games must be 1–500')
if a.cap<100 or a.iterations<1:p.error('Invalid training cap or iterations')
if not a.db.exists():p.error('Existing validated pitch index not found')
build(a.db,a.cache,a.games_per_season if a.scope=='pilot' else 0);run(a)
