# MLB Pitch Tunneling Lab

Interactive 3D pitch trajectory visualization and descriptive tunneling analysis. An independent baseball analytics portfolio project, not affiliated with MLB.

## Status

Source code for the validated local explorer and static release candidate. The full local candidate covers 2025–2026: 1,424,023 pitches, 1,130 pitchers, 1,741 pitcher-season shards and 1,056,650 consecutive pitch pairs in the descriptive research. Its measured site size was 208,747,320 bytes. No raw pitch data, sample CSV, leaderboard data or research outputs are included in this repository. A public data-backed deployment has not yet been approved or enabled.

## Local use

Python 3.10+ and a modern browser. Supply your own authorized Statcast cache or reuse your existing validated `data/pitches.sqlite` and `data/phase7/full/` research results. The original SQLite schema and Phase 7.2 engine are unchanged. Existing users can continue using their original project directory; cloning this repository does not require moving or rebuilding that database. `START_PHASE7_2.cmd` launches the local app; `RUN_PHASE8B_BUILD.cmd` builds a separate local static candidate; `START_PHASE8B_PREVIEW.cmd` serves that candidate on localhost. See `PHASE8B_README.md` for exact data prerequisites and commands. No dataset download is initiated by the static client. For a new local index, see `python build_index.py --help`; the fixed full-season baseline is intentional. Supply an authorized local cache. Research scripts require the optional dependencies in `requirements-phase7.txt`. Fixture tests require a separately supplied authorized `sample.csv`; the original 189-pitch development fixture is not distributed here.

## Measurement and statistical policy

Physical separation, angular separation from a fixed assumed eye, early-flight mean/peak, divergence, spread gain and flight time difference are descriptive measures of fitted trajectories, not direct measurements of hitter perception or deception. No Tunneling+ score. Genuine adjacent pitch pairs only. Metric-specific counts, qualification and peer safeguards apply. Similarity percentiles reference the entire qualified season population, not only a replay sample. See `PHASE7_2_README.md` for definitions and limitations and `PHASE8A_README.md` for the shared summary schema. Negative predictive findings are retained in methodology documentation; outcome experiments are not public-facing scores.

## Publication

Data source: [Baseball Savant / Statcast](https://baseballsavant.mlb.com/statcast_search). Review applicable [MLB terms](https://www.mlb.com/official-information/terms-of-use) and obtain or verify necessary permission before any data redistribution. Public availability is not itself a redistribution license. The local build intentionally records `public_release_approved: false`; this source repository is not a live data-backed app. Do not force-add ignored data or bypass the gate. The original local candidate remains usable regardless of publication status.

## Related projects

- [MLB Pitcher Dashboard](https://github.com/bdrisc/mlb-pitcher-dashboard-flask)
- [MLB Dashboard](https://github.com/bdrisc/mlb-dashboard)
