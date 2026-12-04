"""Serve the phone page locally, exactly as GitHub Pages will.

Copies data/matches.json into site/data/ (what the workflow does on deploy) and
serves site/ over HTTP.

    python scripts/serve_local.py [--port 8000]
"""

from __future__ import annotations

import argparse
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".webmanifest": "application/manifest+json",
        ".svg": "image/svg+xml",
    }

    def end_headers(self) -> None:
        # Never cache during development.
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"  {fmt % args}")


def stage_data() -> bool:
    src = ROOT / "data" / "matches.json"
    if not src.is_file():
        print("! data/matches.json is missing - run: python -m filmalert.main --no-notify")
        return False
    dest = SITE / "data" / "matches.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    print(f"staged {src.name} -> {dest.relative_to(ROOT)}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    stage_data()
    handler = partial(Handler, directory=str(SITE))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"\nFilm Alert on http://127.0.0.1:{args.port}/  (ctrl-c to stop)\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
