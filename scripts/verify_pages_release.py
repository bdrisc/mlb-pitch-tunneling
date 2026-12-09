"""Verify and extract the single accepted standalone archive; no network access."""
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

ARCHIVE_SHA = "3be212d4f21a2da9a939190b52bbf0127388dc4858925d974267fb45d9ce857f"
ARCHIVE_BYTES = 209009116
SITE_BYTES = 208757332
FIXED = {
    ".nojekyll": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "assets/batter_names.json": "a92afad94161e34fb1cb76f26ede5cea2763bbd1bbf101355c467d11b99cbd25",
    "assets/leaderboard_report.json": "681e77a00d8001d237425d8b79dd501987c4962d557f298d9c28f0f3a617003c",
    "assets/leaderboards.json.gz": "526251ba070bfe9b1d525f908b62c95938d6113048ba94ab609991025f049441",
    "assets/manifest.json": "30ae7dd66778ecf12e877f0347622d238bf2d4b13dce24ace775e9b56eac73d8",
    "assets/pitcher_tunneling_summary.json": "c5e60b15f050cbf9e816676e07cd13c9344c49314f4dffe16b3019f2faf391a7",
    "index.html": "a9c6289426fbd62c6bfcf21e0c5b124419cd67c13c254d9604b2db46fe699b30",
    "leaderboards.html": "28656ca304bf1bd61d9a3c0bd556f7c0331dec436753cc9899e876ea3e586319",
    "static_api.js": "cc78838873e8f0e6645d2fd4fc0ba2ce8817a80f4bc20140fbac5c3ec2b62260",
}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verify(archive, output):
    require(not output.exists(), "Output must not already exist")
    require(archive.stat().st_size == ARCHIVE_BYTES, "Archive size mismatch")
    with archive.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == ARCHIVE_SHA,
                "Archive digest mismatch")
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) == 1750 and len(set(z.namelist())) == 1750,
                "Archive inventory mismatch")
        require(sum(i.file_size for i in entries) == SITE_BYTES, "Site size mismatch")
        manifest_bytes = z.read("assets/manifest.json")
        require(digest(manifest_bytes) == FIXED["assets/manifest.json"], "Manifest mismatch")
        manifest = json.loads(manifest_bytes)
        require(manifest["status"] == "PASS" and manifest["coverage"] == "all",
                "Not the validated full release")
        require(len(manifest["files"]) == 1741, "Shard count mismatch")
        pins = dict(FIXED)
        sizes = {}
        for row in manifest["files"]:
            path = f"assets/pitches/{row['season']}/{row['pitcher']}.json.gz"
            require(re.fullmatch(r"assets/pitches/(2025|2026)/[1-9][0-9]*\.json\.gz", path)
                    and path not in pins, "Invalid or duplicate shard path")
            pins[path] = row["gzip_sha256"]
            sizes[path] = row["gzip_bytes"]
        require(sum(r["rows"] for r in manifest["files"]) == 1424023, "Pitch count mismatch")
        require(set(z.namelist()) == set(pins), "Unapproved file in archive")
        output.mkdir(parents=True, exist_ok=False)
        for entry in entries:
            name = entry.filename
            require(not entry.is_dir() and not stat.S_ISLNK(entry.external_attr >> 16),
                    "Nonregular archive entry")
            require(entry.file_size == sizes.get(name, entry.file_size), "Shard size mismatch")
            data = z.read(entry)
            require(digest(data) == pins[name], "File digest mismatch: " + name)
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as dest:
                dest.write(data)
    return {"status": "PASS", "archive_sha256": ARCHIVE_SHA, "files": 1750,
            "pitcher_seasons": 1741, "pitch_rows": 1424023, "site_bytes": SITE_BYTES}

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: verify_pages_release.py ARCHIVE NEW_OUTPUT_DIRECTORY")
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2]))))
