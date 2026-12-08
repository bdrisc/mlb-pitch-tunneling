"""Serve ONLY the local static candidate; bind before opening the browser."""
import functools, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
site=Path(__file__).resolve().parent/'data/phase8/site_candidate'
if not (site/'index.html').is_file() or not (site/'assets/manifest.json').is_file():raise SystemExit('Build the static candidate first.')
with ThreadingHTTPServer(('127.0.0.1',8060),functools.partial(SimpleHTTPRequestHandler,directory=str(site))) as server:
    url='http://127.0.0.1:8060/';print('Local candidate preview:',url,flush=True);webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
