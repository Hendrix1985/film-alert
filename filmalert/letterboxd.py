"""Read a Letterboxd list into a watchlist.

The list page renders every film server-side as a LazyPoster component carrying
data-item-name ("The Third Man (1949)"), data-item-slug and data-item-link, so no
JavaScript is needed. Pagination is followed defensively even though short lists
fit on one page.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, asdict
from pathlib import Path

from bs4 import BeautifulSoup

from .http import Fetcher

LETTERBOXD = "https://letterboxd.com"
#: "The Third Man (1949)" -> title, year
NAME_YEAR = re.compile(r"^(?P<title>.*?)\s*\((?P<year>\d{4})\)\s*$")
MAX_PAGES = 30


@dataclass
class Film:
    title: str
    year: int | None
    slug: str
    letterboxd: str

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_page(html: str) -> list[Film]:
    soup = BeautifulSoup(html, "html.parser")
    films: list[Film] = []
    for el in soup.select("[data-item-slug][data-item-name]"):
        name = (el.get("data-item-name") or "").strip()
        if not name:
            continue
        match = NAME_YEAR.match(name)
        title = match.group("title") if match else name
        year = int(match.group("year")) if match else None
        link = el.get("data-item-link") or f"/film/{el['data-item-slug']}/"
        films.append(
            Film(
                title=title,
                year=year,
                slug=el["data-item-slug"],
                letterboxd=LETTERBOXD + link,
            )
        )
    return films


def _has_next_page(html: str, page: int) -> bool:
    soup = BeautifulSoup(html, "html.parser")
    return any(
        f"/page/{page + 1}" in (a.get("href") or "") for a in soup.find_all("a", href=True)
    )


def fetch_list(list_url: str, fetcher: Fetcher) -> list[Film]:
    """Fetch every page of a Letterboxd list, de-duplicated, in list order."""
    base = list_url.rstrip("/")
    films: list[Film] = []
    seen: set[str] = set()

    for page in range(1, MAX_PAGES + 1):
        url = base + "/" if page == 1 else f"{base}/page/{page}/"
        html = fetcher.get(url)
        found = _parse_page(html)
        new = [f for f in found if f.slug not in seen]
        for film in new:
            seen.add(film.slug)
            films.append(film)

        # Stop when the page added nothing or advertises no successor.
        if not new or not _has_next_page(html, page):
            break

    return films


def load_csv_fallback(path: str | Path) -> list[Film]:
    """Read a Letterboxd data export (CSV with Name, Year, Letterboxd URI)."""
    films: list[Film] = []
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("Name") or "").strip()
            if not name:
                continue
            uri = (row.get("Letterboxd URI") or "").strip()
            raw_year = (row.get("Year") or "").strip()
            films.append(
                Film(
                    title=name,
                    year=int(raw_year) if raw_year.isdigit() else None,
                    slug=uri.rstrip("/").split("/")[-1] or name.lower().replace(" ", "-"),
                    letterboxd=uri,
                )
            )
    return films
