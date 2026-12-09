# MLB Pitch Tunneling Lab

[**Launch the interactive application**](https://bdrisc.github.io/mlb-pitch-tunneling/) · [League leaderboards](https://bdrisc.github.io/mlb-pitch-tunneling/leaderboards.html) · [MLB Pitcher Dashboard](https://mlb-pitch-intelligence.onrender.com/) · [MLB Hub](https://my-mlb-hub.onrender.com/)

An independent baseball analytics portfolio project by Brendan Driscoll. Explore fitted 3D pitch trajectories, consecutive-pitch similarity and separation, and season-level tunneling measurements. Not affiliated with Major League Baseball.

## Features

- Interactive 3D pitch replay, multiple camera perspectives, and side-by-side pitch comparisons.
- Pitcher, season, game, plate appearance, batter, pitch type, handedness and count selection.
- Arsenal view using representative observed pitches.
- Physical and angular separation, early-flight similarity, plate separation, late separation gain and flight-time difference.
- League-wide descriptive leaderboards and qualified season-reference percentiles.
- Browser-side, on-demand compressed pitcher-season loading; no dedicated API or paid compute service needed for the standalone application.

## Coverage and release

The full standalone 2025–2026 regular-season release was deployed to GitHub Pages on December 8, 2026.

| Coverage | Count |
| --- | ---: |
| Seasons | 2025–2026 |
| Unique pitchers | 1,130 |
| Pitcher-season shards | 1,741 |
| Pitch records | 1,424,023 |
| Consecutive eligible pitch pairs | 1,056,650 |
| Pitcher-season summary records | 1,740 |
| Leaderboard rows | 43,570 |
| Uncompressed site files (bytes on disk) | 208,757,332 |

One 2025 pitcher-season has no qualifying consecutive pairs and therefore no descriptive summary. The underlying source repository contains code and documentation, not the generated pitch-level archives, database or leaderboard data. The standalone site loads the deployed release assets.

### Dashboard integration

The existing [MLB Pitcher Dashboard](https://mlb-pitch-intelligence.onrender.com/) has a separate scoped, hosted tunneling experience for 100 public pitchers (2026; 259,110 pitch rows), with dashboard filters and interactive replay. The local development integration supports the full candidate. The [MLB Hub](https://my-mlb-hub.onrender.com/) also publishes seven descriptive measures and eligible percentile fields for 1,541 additional pitcher-season fallback profiles, with one explicit no-pairs profile. These fallback profiles do not include replay shards. The standalone full-league application and the scoped dashboard package are distinct deployments from the same validated research source.

## Methodology

Physical separation, angular separation from a fixed assumed eye, early-flight mean/peak, divergence, spread gain and flight time difference are descriptive measures of fitted trajectories, not direct measurements of hitter perception or deception. Genuine adjacent pitch pairs only; automatic events and other nonqualifying pitches are excluded according to the documented pair policy. Metric-specific counts, qualification and peer safeguards apply. Similarity percentiles reference the entire qualified season population, not only a replay sample. No composite Tunneling+ score or outcome prediction is presented.

See [Phase 7.2 methodology](PHASE7_2_README.md) and [shared summary schema](PHASE8A_README.md). Negative predictive findings are retained in the research documentation.

## Architecture and validation

```text
Authorized pitch cache / SQLite index
  -> Phase 7 descriptive research
  -> Phase 8 static export and summary
  -> Immutable release archive
  -> GitHub Actions integrity and runtime checks
  -> GitHub Pages
```

The [successful production workflow](https://github.com/bdrisc/mlb-pitch-tunneling/actions/runs/48209199423) independently downloaded and verified the 209,009,116-byte archive, all nine fixed application assets, all 1,741 gzip shards, pitch identities, season counts and adjacent-pair denominators. Native Node 22 HTTP smoke tests exercised the static API under a Pages project subpath, including both seasons, games, plate appearances, filters, arsenal and leaderboard loading. GitHub Pages reported a successful deployment. These checks are not a substitute for exhaustive live browser interaction tests or independent validation of every tracking measurement.

Release archive SHA-256: `3be212d4f21a2da9a939190b52bbf0127388dc4858925d974267fb45d9ce857f`.

## Local use

Python 3.10+ and a modern browser. Supply your own authorized Statcast cache or reuse your existing validated `data/pitches.sqlite` and `data/phase7/full/` research results. The original SQLite schema and Phase 7.2 engine are unchanged. Cloning this repository does not require moving or rebuilding an existing database.

- `START_PHASE7_2.cmd`: launch the original local explorer.
- `RUN_PHASE8B_BUILD.cmd`: build a separate static candidate.
- `START_PHASE8B_PREVIEW.cmd`: preview the candidate on localhost.

See [Phase 8B build instructions](PHASE8B_README.md) for prerequisites and commands. For a new local index, see `python build_index.py --help`. Research scripts require the optional dependencies in `requirements-phase7.txt`. Fixture tests require a separately supplied authorized `sample.csv`; the original development fixture is not distributed here.

## Releases and refreshes

The [Pages workflow](.github/workflows/standalone-pages.yml) automates the authenticated download, integrity checks, runtime smoke tests, and deployment of the exact frozen December 2026 release. Changes to the workflow or standalone HTML trigger validation. The December 2026 presentation-only update overlays a pinned, reviewed HTML shell after checking the frozen archive and verifying that the replay scripts are unchanged; the data assets remain untouched. That specific UI release can publish automatically; subsequent data publication requires explicit manual dispatch. A future season requires a new immutable, reviewed source export and updated release checksums/counts. Scheduled Statcast acquisition, automatic rebuilding of new-season packages and automatic promotion of refreshed data are not enabled by this workflow. Existing dashboard ingestion and controlled-release tooling are separate.

## Data attribution and publication

Source: [Baseball Savant / Statcast](https://baseballsavant.mlb.com/statcast_search). This independent project derives descriptive analytical measures from fitted pitch trajectories. Review applicable [MLB terms](https://www.mlb.com/official-information/terms-of-use) and verify necessary permissions before redistribution; public availability is not itself a redistribution license. The historical local candidate's approval flag remains unchanged, and the successful technical deployment does not establish third-party redistribution clearance. Do not force-add ignored source datasets or bypass validation.

## Related projects

- [MLB Pitcher Dashboard source](https://github.com/bdrisc/mlb-pitcher-dashboard-flask)
- [MLB Dashboard](https://github.com/bdrisc/mlb-dashboard)
