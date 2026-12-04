"""Sanity-check the matcher against real data: for each watchlist film, show the
closest screening titles, so a false negative is visible.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from filmalert.match import normalise  # noqa: E402

watchlist = json.loads((ROOT / "data" / "watchlist.json").read_text(encoding="utf-8"))
screenings = json.loads(
    (ROOT / "data" / "screenings.json").read_text(encoding="utf-8")
)["screenings"]
matches = json.loads((ROOT / "data" / "matches.json").read_text(encoding="utf-8"))

matched_slugs = {m["film"]["slug"] for m in matches["matches"]}

# Distinct screening titles with their years.
distinct: dict[tuple[str, int | None], set[str]] = {}
for s in screenings:
    distinct.setdefault((s["title"], s["year"]), set()).add(f'{s["cinema"]} ({s["city"]})')

print(f"watchlist={len(watchlist)}  screenings={len(screenings)}  "
      f"distinct titles={len(distinct)}  matched={len(matched_slugs)}\n")

for film in watchlist:
    key = normalise(film["title"])
    status = "MATCHED" if film["slug"] in matched_slugs else "       "
    print(f"[{status}] {film['title']} ({film['year']})  key={key!r}")

    scored = []
    for (title, year), venues in distinct.items():
        score = fuzz.ratio(key, normalise(title))
        if score >= 70:
            scored.append((score, title, year, sorted(venues)[:3]))
    scored.sort(reverse=True)
    if not scored:
        print("            no screening title scores >= 70")
    for score, title, year, venues in scored[:4]:
        print(f"            {score:5.1f}  {title!r} ({year})  {venues}")
    print()
