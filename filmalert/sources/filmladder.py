"""Filmladder listing source.

One request per city to /<city>/bioscopen returns every cinema in that city with
its films and the full week of showtimes. That page is allowed by robots.txt
(which only disallows /kaartjes/* and /film/*voorstellingen), and each showtime
carries a timezone-aware ISO timestamp in itemprop="startDate".

Page shape:
    div.cinema
      div.info.cinema-name > h3 > a      cinema name
      div.movies > div.hall.<film-slug>
        div.hall-container
          h4 > a.movie-link              film title as the cinema advertises it
          .week > .day
            div[itemprop=startDate][content=ISO]
              a.ticket[href]             ticket link (we link, never fetch it)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import datetime

from bs4 import BeautifulSoup, Tag

from ..http import Fetcher

BASE = "https://www.filmladder.nl"
#: "black-narcissus-1947" -> year 1947. "10s-across-the-borders" -> no year.
TRAILING_YEAR = re.compile(r"-(\d{4})$")
#: "7.1★" or "7,1★"
RATING = re.compile(r"(\d+(?:[.,]\d+)?)")


@dataclass
class Screening:
    title: str
    year: int | None
    source_slug: str
    cinema: str
    city: str
    start: str
    tickets: str
    #: IMDb rating as shown by Filmladder; about 15% of films have none.
    rating: float | None = None
    source: str = "filmladder"

    def to_dict(self) -> dict:
        return asdict(self)


def city_url(city: str) -> str:
    return f"{BASE}/{city}/bioscopen"


def _film_slug(hall: Tag) -> str:
    """The hall div carries the film slug as its second class."""
    classes = [c for c in (hall.get("class") or []) if c != "hall"]
    return classes[0] if classes else ""


def _rating(container: Tag) -> float | None:
    """The IMDb rating Filmladder prints next to the title, e.g. '7.1★'."""
    el = container.select_one(".star-rating")
    if el is None:
        return None
    match = RATING.search(el.get_text(strip=True))
    if not match:
        return None
    value = float(match.group(1).replace(",", "."))
    return value if 0.0 <= value <= 10.0 else None


def _split_year(slug: str) -> int | None:
    match = TRAILING_YEAR.search(slug)
    if not match:
        return None
    year = int(match.group(1))
    # Guard against slugs where the trailing digits are not a release year.
    return year if 1880 <= year <= datetime.now().year + 3 else None


def parse_city(html: str, city: str) -> list[Screening]:
    """Parse one /<city>/bioscopen page into screenings."""
    soup = BeautifulSoup(html, "html.parser")
    screenings: list[Screening] = []

    for cinema_block in soup.select("div.cinema"):
        name_el = cinema_block.select_one(".cinema-name h3")
        cinema = name_el.get_text(strip=True) if name_el else ""
        if not cinema:
            continue

        for hall in cinema_block.select("div.hall"):
            container = hall.select_one(".hall-container") or hall
            title_el = container.select_one("h4 a.movie-link, h4")
            title = title_el.get_text(strip=True) if title_el else ""
            if not title:
                continue

            slug = _film_slug(hall)
            year = _split_year(slug)
            rating = _rating(container)

            for slot in container.select("[itemprop=startDate][content]"):
                start = (slot.get("content") or "").strip()
                if not start:
                    continue
                ticket = slot.select_one("a.ticket[href]")
                screenings.append(
                    Screening(
                        title=title,
                        year=year,
                        source_slug=slug,
                        cinema=cinema,
                        city=city,
                        start=start,
                        tickets=ticket["href"] if ticket else "",
                        rating=rating,
                    )
                )

    return screenings


def fetch_city(city: str, fetcher: Fetcher) -> list[Screening]:
    return parse_city(fetcher.get(city_url(city)), city)
