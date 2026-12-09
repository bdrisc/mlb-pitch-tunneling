# Phase 8F.9 — Standalone release gate

Local package acceptance: 1,741 shards, 1,424,023 pitches, 1,056,650 pairs,
1,740 summaries, 43,570 leaderboard rows, 802 batter names. Site 208,757,332
bytes; immutable archive 209,009,116 bytes. Code source 6917673f6efbf5cd86db202770844b8db6aedc83.
The archive digest and nine fixed-file digests are pinned in scripts/verify_pages_release.py.
The workflow verifies every entry and exact inventory before uploading a Pages artifact.

This is source-only deployment preparation. No new pitch data is committed to the
public repository. Keep the release asset in the existing PRIVATE
bdrisc/mlb-tunneling-release-artifacts repository, tag standalone-full-20261208-v1,
asset mlb-tunneling-standalone-full-v1.zip. Do not replace the existing top100 asset.
Only after separately confirming redistribution permission for the full replay dataset,
derived summary and leaderboard: configure Pages source GitHub Actions, create a
read-only Contents token scoped solely to the private artifact repository, store it
as repository Actions secret TUNNELING_RELEASE_READER (never in code or chat),
and manually dispatch from main with PUBLISH_FULL_2025_2026. Public artifact and
site access begin at the publication workflow, not the private upload. No schedule
or automatic dispatch on push. Do not use an unreviewed archive or bypass pins.
The local audit's public_release_approved remains false; this document does not
assert third-party permission or enable deployment.

After publication, validate HTTPS, full inventory, sampled raw shard digests,
summary and leaderboard digest, both seasons, example, pitcher search, filters,
arsenal, comparison tray, replay and fullscreen. Keep dashboards independent.
If an issue occurs, disable Pages or redeploy a separately approved previous artifact.
