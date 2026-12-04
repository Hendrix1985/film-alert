"""Build step 1: check each data source before anything is built on it.

Fetches one page per source, reports status / bot checks, and saves the HTML to
tests/samples/ so the structure can be inspected without fetching again.
"""

import sys
import time
from pathlib import Path

import httpx

SAMPLES = Path(__file__).parent / "samples"
SAMPLES.mkdir(exist_ok=True)

# A plain, honest user agent. Not a browser impersonation, not ClaudeBot.
UA = "film-alert/0.1 (personal cinema listing matcher; +https://github.com/)"

#: The endpoints the job actually depends on. Re-run this when something breaks.
TARGETS = [
    ("letterboxd-list", "https://letterboxd.com/hendrix/list/classics-in-the-cinema/"),
    ("bioscopen-amersfoort", "https://www.filmladder.nl/amersfoort/bioscopen"),
    ("bioscopen-amsterdam", "https://www.filmladder.nl/amsterdam/bioscopen"),
    ("robots-letterboxd", "https://letterboxd.com/robots.txt"),
    ("robots-filmladder", "https://www.filmladder.nl/robots.txt"),
]

# Same markers as filmalert/http.py. Deliberately NOT a bare "captcha": that
# matches data-captcha-action on Letterboxd's ordinary sign-in form.
BOT_CHECK_MARKERS = [
    "cf-browser-verification",
    "Just a moment",
    "Checking your browser",
    "Attention Required",
    "Enable JavaScript and cookies to continue",
]


def probe(name: str, url: str) -> dict:
    result = {"name": name, "url": url}
    try:
        with httpx.Client(
            headers={"User-Agent": UA, "Accept-Language": "nl,en;q=0.8"},
            timeout=30.0,
            follow_redirects=True,
        ) as client:
            r = client.get(url)
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result

    body = r.text
    result["status"] = r.status_code
    result["final_url"] = str(r.url)
    result["bytes"] = len(body)
    result["server"] = r.headers.get("server", "-")
    result["bot_check"] = [m for m in BOT_CHECK_MARKERS if m.lower() in body.lower()]

    out = SAMPLES / f"{name}.html"
    out.write_text(body, encoding="utf-8")
    result["saved"] = str(out.relative_to(Path(__file__).parent.parent))
    return result


def main() -> int:
    rows = []
    for i, (name, url) in enumerate(TARGETS):
        if i:
            time.sleep(3)  # a pause between requests, per the build doc
        res = probe(name, url)
        rows.append(res)
        if "error" in res:
            print(f"[FAIL] {name:24} {res['error']}")
        else:
            flag = "BOT CHECK" if res["bot_check"] else "ok"
            print(
                f"[{res['status']}] {name:24} {res['bytes']:>8} bytes  "
                f"server={res['server']:<12} {flag}"
            )
            if res["final_url"] != url:
                print(f"       -> redirected to {res['final_url']}")

    bad = [r for r in rows if "error" in r or r.get("status") != 200 or r.get("bot_check")]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} sources usable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
