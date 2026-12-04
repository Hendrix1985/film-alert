"""Tests for 'other classics nearby'."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from filmalert.letterboxd import Film  # noqa: E402
from filmalert.recommend import letterboxd_search, recommend  # noqa: E402
from filmalert.sources.filmladder import Screening, parse_city  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 4, tzinfo=ZoneInfo("Europe/Amsterdam"))


def _film(title, year, slug=None):
    slug = slug or title.lower().replace(" ", "-")
    return Film(title=title, year=year, slug=slug, letterboxd=f"https://lb/{slug}/")


def _s(title, year, rating, cinema="EYE", city="amsterdam",
       start="2026-12-10T20:30:00+01:00", slug=None):
    return Screening(
        title=title, year=year, source_slug=slug or f"{title.lower()}-{year}",
        cinema=cinema, city=city, start=start, tickets="https://t/1", rating=rating,
    )


def test_old_and_well_rated_is_recommended():
    out = recommend([], [_s("Persona", 1966, 8.0)], now=NOW)
    assert len(out) == 1
    assert out[0]["film"]["title"] == "Persona"
    assert out[0]["film"]["rating"] == 8.0


def test_recent_films_are_not_classics():
    assert recommend([], [_s("Behemoth!", 2026, 9.0)], now=NOW) == []


def test_age_boundary_uses_min_age_years():
    # now.year 2026 - 25 => 2001 is the newest year still counted.
    assert len(recommend([], [_s("Donnie Darko", 2001, 8.0)], now=NOW)) == 1
    assert recommend([], [_s("Later Film", 2002, 8.0)], now=NOW) == []


def test_low_rated_is_dropped():
    assert recommend([], [_s("Meh", 1980, 5.5)], now=NOW) == []


def test_unrated_is_dropped():
    assert recommend([], [_s("Unknown", 1980, None)], now=NOW) == []


def test_films_on_the_list_are_never_recommended():
    films = [_film("Chinatown", 1974)]
    out = recommend(films, [_s("Chinatown", 1974, 8.1)], now=NOW)
    assert out == []


def test_list_film_excluded_even_when_it_did_not_match():
    """A list film playing under a decorated title must not resurface here."""
    films = [_film("Chinatown", 1974)]
    out = recommend(films, [_s("Chinatown (4K restauratie)", 1974, 8.1)], now=NOW)
    assert out == []


def test_same_film_in_two_cinemas_is_one_entry():
    out = recommend([], [
        _s("Persona", 1966, 8.0, cinema="EYE"),
        _s("Persona", 1966, 8.0, cinema="Kriterion", start="2026-12-11T19:00:00+01:00"),
    ], now=NOW)
    assert len(out) == 1
    assert len(out[0]["showings"]) == 2


def test_sorted_by_rating_then_earliest():
    out = recommend([], [
        _s("Good", 1980, 7.5),
        _s("Best", 1980, 8.9),
        _s("Fine", 1980, 7.2),
    ], now=NOW)
    assert [r["film"]["title"] for r in out] == ["Best", "Good", "Fine"]


def test_max_films_caps_the_list():
    screenings = [_s(f"Film {i}", 1980, 7.0 + i / 100) for i in range(30)]
    out = recommend([], screenings, now=NOW, max_films=5)
    assert len(out) == 5


def test_travel_and_city_label_are_applied():
    out = recommend([], [_s("Persona", 1966, 8.0)], now=NOW,
                    travel_by_city={"amsterdam": 35},
                    city_labels={"amsterdam": "Amsterdam"})
    showing = out[0]["showings"][0]
    assert showing["travel_min"] == 35
    assert showing["city"] == "Amsterdam"


def test_search_link_is_escaped():
    url = letterboxd_search("Jeanne Dielman, 23, quai du commerce", 1975)
    assert url.startswith("https://letterboxd.com/search/films/")
    assert " " not in url
    assert "," not in url.split("/films/")[1]


def test_against_the_real_fixture():
    sample = FIXTURES / "bioscopen-amsterdam.html"
    if not sample.is_file():
        print("  (skipped: no fixture)")
        return
    screenings = parse_city(sample.read_text(encoding="utf-8"), "amsterdam")

    rated = [s for s in screenings if s.rating is not None]
    assert rated, "no ratings parsed from the real page"
    assert all(0.0 <= s.rating <= 10.0 for s in rated)

    out = recommend([], screenings, now=NOW)
    for rec in out:
        assert rec["film"]["year"] <= 2001
        assert rec["film"]["rating"] >= 7.0
        assert rec["showings"]
    ratings = [r["film"]["rating"] for r in out]
    assert ratings == sorted(ratings, reverse=True)


def run() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  PASS {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL {test.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {test.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
