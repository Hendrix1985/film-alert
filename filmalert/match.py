"""Match watchlist films against cinema screenings.

A screening matches a list film when the normalised titles agree (exactly, or at
a fuzzy score at/above the threshold) and the release years are within the
tolerance. When the source gives no year, only an exact title match counts and
the result is flagged "check" for review on the page.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

from .letterboxd import Film
from .sources.filmladder import Screening

#: Cinema-programme decoration that is not part of the title.
LABELS = (
    "4k restauratie", "4k restoration", "2k restauratie", "digitaal gerestaureerd",
    "digitally restored", "gerestaureerde versie", "restored version", "restauratie",
    "restoration", "re release", "rerelease", "reissue", "heruitgave",
    "classics", "classic", "cult", "originele versie", "original version",
    "70mm", "35mm", "16mm", "imax", "3d", "ov", "nl ondertiteld", "english subtitles",
    "sing along", "singalong", "special", "jubileumeditie", "anniversary edition",
    "director s cut", "directors cut", "extended cut", "the final cut",
    "filmclub", "sneak preview", "premiere", "marathon", "double bill",
)
#: Leading articles that cinemas and Letterboxd disagree about.
ARTICLES = ("the", "de", "het", "een", "a", "an", "la", "le", "les", "el", "il", "lo")
#: A parenthetical is dropped when it looks like decoration rather than title text.
DECORATIVE = re.compile(
    r"\((?:[^()]*(?:\d{4}|mm\b|4k|2k|restaur|restor|release|versie|version|"
    r"subtitle|ondertitel|cut|edition|editie|imax|3d|ov)[^()]*)\)",
    re.IGNORECASE,
)


def normalise(title: str) -> str:
    """Reduce a title to a comparable key."""
    text = title.lower().strip()

    # Drop decorative parentheticals/brackets before anything else.
    text = DECORATIVE.sub(" ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)

    # Strip accents.
    text = "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )

    text = text.replace("&", " and ")
    # Punctuation to spaces so label tokens below can be matched as words.
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Remove label tokens wherever they appear (longest first).
    for label in sorted(LABELS, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(label)}\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Finally drop a leading article.
    parts = text.split(" ")
    if len(parts) > 1 and parts[0] in ARTICLES:
        parts = parts[1:]
    return " ".join(parts).strip()


@dataclass
class Showing:
    cinema: str
    city: str
    travel_min: int | None
    start: str
    tickets: str
    source: str

    def to_dict(self) -> dict:
        return {
            "cinema": self.cinema,
            "city": self.city,
            "travel_min": self.travel_min,
            "start": self.start,
            "tickets": self.tickets,
            "source": self.source,
        }


def to_showing(
    screening: Screening,
    travel_by_city: dict[str, int],
    city_labels: dict[str, str],
) -> Showing:
    return Showing(
        cinema=screening.cinema,
        city=city_labels.get(screening.city, screening.city.title()),
        travel_min=travel_by_city.get(screening.city),
        start=screening.start,
        tickets=screening.tickets,
        source=screening.source,
    )


def dedupe_sorted(showings: list[Showing]) -> list[Showing]:
    """Chronological, with one entry per cinema and start time."""
    unique: list[Showing] = []
    seen: set[tuple[str, str]] = set()
    for showing in sorted(showings, key=lambda s: s.start):
        key = (showing.cinema, showing.start)
        if key not in seen:
            seen.add(key)
            unique.append(showing)
    return unique


def match_screenings(
    films: list[Film],
    screenings: list[Screening],
    *,
    travel_by_city: dict[str, int] | None = None,
    city_labels: dict[str, str] | None = None,
    aliases: dict | None = None,
    fuzzy_threshold: int = 90,
    year_tolerance: int = 1,
) -> list[dict]:
    """Group screenings under the watchlist films they match."""
    travel_by_city = travel_by_city or {}
    city_labels = city_labels or {}
    aliases = aliases or {}
    alias_map = {normalise(k): v for k, v in (aliases.get("map") or {}).items()}
    blocked = {v for k, v in (aliases.get("block") or {}).items() if not k.startswith("_")}

    keyed = [(normalise(f.title), f) for f in films]
    by_key: dict[str, Film] = {}
    for key, film in keyed:
        by_key.setdefault(key, film)

    # film slug -> (film, showings, uncertain?)
    buckets: dict[str, dict] = {
        f.slug: {"film": f, "showings": [], "check": False} for f in films
    }

    for screening in screenings:
        if screening.source_slug in blocked:
            continue

        key = normalise(screening.title)
        if not key:
            continue

        film: Film | None = None
        uncertain = False

        # 1. An alias wins outright.
        alias_target = alias_map.get(key)
        if alias_target:
            film = next((f for f in films if f.slug == alias_target), None)

        # 2. Otherwise compare titles, then gate on the year.
        if film is None:
            candidate = by_key.get(key)
            exact = candidate is not None
            if candidate is None:
                best, best_score = None, 0.0
                for cand_key, cand in keyed:
                    score = fuzz.ratio(key, cand_key)
                    if score > best_score:
                        best, best_score = cand, score
                if best is not None and best_score >= fuzzy_threshold:
                    candidate = best

            if candidate is not None:
                if screening.year is None:
                    # No year from the source: only an exact title counts, and it
                    # is flagged for review.
                    if exact:
                        film, uncertain = candidate, True
                elif candidate.year is None:
                    film, uncertain = candidate, True
                elif abs(candidate.year - screening.year) <= year_tolerance:
                    film = candidate

        if film is None:
            continue

        bucket = buckets[film.slug]
        bucket["check"] = bucket["check"] or uncertain
        bucket["showings"].append(to_showing(screening, travel_by_city, city_labels))

    results = []
    for bucket in buckets.values():
        if not bucket["showings"]:
            continue
        unique = dedupe_sorted(bucket["showings"])

        film: Film = bucket["film"]
        results.append(
            {
                "film": {
                    "title": film.title,
                    "year": film.year,
                    "letterboxd": film.letterboxd,
                    "slug": film.slug,
                },
                "check": bucket["check"],
                "showings": [s.to_dict() for s in unique],
            }
        )

    results.sort(key=lambda r: r["showings"][0]["start"])
    return results
