"""Other classics playing nearby that are not on the list.

The cheapest useful form of recommendation, as sketched in the build document:
films that are old enough to count as a classic, playing in the region, ranked
by rating. Filmladder prints an IMDb rating next to each film, so this needs no
extra requests and no API key.

Films already on the watchlist are excluded whether or not they matched, so a
list film never shows up as a suggestion.
"""

from __future__ import annotations

import urllib.parse
from datetime import datetime

from .letterboxd import Film
from .match import dedupe_sorted, normalise, to_showing
from .sources.filmladder import Screening


def letterboxd_search(title: str, year: int | None) -> str:
    """Letterboxd has no stable slug for a film we never looked up, so link a
    search instead. It is one tap from adding the film to the list."""
    query = f"{title} {year}" if year else title
    return "https://letterboxd.com/search/films/" + urllib.parse.quote(query) + "/"


def recommend(
    films: list[Film],
    screenings: list[Screening],
    *,
    now: datetime,
    travel_by_city: dict[str, int] | None = None,
    city_labels: dict[str, str] | None = None,
    min_age_years: int = 25,
    min_rating: float = 7.0,
    max_films: int = 12,
) -> list[dict]:
    travel_by_city = travel_by_city or {}
    city_labels = city_labels or {}

    # Everything on the list is excluded, matched or not.
    on_list = {normalise(f.title) for f in films}
    newest_year = now.year - min_age_years

    buckets: dict[str, dict] = {}
    for screening in screenings:
        if screening.year is None or screening.year > newest_year:
            continue
        if screening.rating is None or screening.rating < min_rating:
            continue

        key = normalise(screening.title)
        if not key or key in on_list:
            continue

        bucket = buckets.get(key)
        if bucket is None:
            bucket = buckets[key] = {
                "title": screening.title,
                "year": screening.year,
                "rating": screening.rating,
                "showings": [],
            }
        # Keep the best rating seen; cinemas occasionally disagree.
        bucket["rating"] = max(bucket["rating"], screening.rating)
        bucket["showings"].append(to_showing(screening, travel_by_city, city_labels))

    results = []
    for bucket in buckets.values():
        showings = dedupe_sorted(bucket["showings"])
        results.append(
            {
                "film": {
                    "title": bucket["title"],
                    "year": bucket["year"],
                    "rating": round(bucket["rating"], 1),
                    "letterboxd": letterboxd_search(bucket["title"], bucket["year"]),
                    "slug": normalise(bucket["title"]).replace(" ", "-"),
                },
                "showings": [s.to_dict() for s in showings],
            }
        )

    # Best rated first; an earlier first showing breaks ties.
    results.sort(key=lambda r: (-r["film"]["rating"], r["showings"][0]["start"]))
    return results[:max_films]
