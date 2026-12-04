"""Matching tests. Runs standalone (python tests/test_match.py) or under pytest."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from filmalert.letterboxd import Film, _parse_page  # noqa: E402
from filmalert.match import match_screenings, normalise  # noqa: E402
from filmalert.sources.filmladder import Screening, parse_city, _split_year  # noqa: E402

#: Committed, trimmed real pages. tests/samples/ holds full scratch downloads
#: and is not in the repo; see scripts/make_fixture.py.
FIXTURES = Path(__file__).parent / "fixtures"


def test_normalise_strips_labels_and_articles():
    assert normalise("The Third Man") == "third man"
    assert normalise("De Grote Stilte") == "grote stilte"
    assert normalise("Chinatown (4K restauratie)") == "chinatown"
    assert normalise("Suspiria 35mm") == "suspiria"
    assert normalise("Paris, Texas") == "paris texas"
    assert normalise("Coffee & Cigarettes") == "coffee and cigarettes"
    assert normalise("Amélie") == "amelie"
    assert normalise("Se7en") == "se7en"
    assert normalise("The Last Picture Show (re-release)") == "last picture show"
    assert normalise("Red Desert [OV]") == "red desert"
    # A title that is only an article plus nothing must not vanish entirely.
    assert normalise("The Rock") == "rock"


def test_year_from_slug():
    assert _split_year("black-narcissus-1947") == 1947
    assert _split_year("suspiria-2018") == 2018
    assert _split_year("arrebato") is None
    assert _split_year("10s-across-the-borders") is None


def _film(title, year, slug):
    return Film(title=title, year=year, slug=slug, letterboxd=f"https://lb/{slug}/")


def _screening(title, year, slug, cinema="EYE", city="amsterdam", start="2026-12-10T20:30:00+01:00"):
    return Screening(
        title=title, year=year, source_slug=slug, cinema=cinema, city=city,
        start=start, tickets="https://t/1",
    )


def test_remake_does_not_match_the_original():
    films = [_film("Suspiria", 1977, "suspiria")]
    screenings = [_screening("Suspiria", 2018, "suspiria-2018")]
    assert match_screenings(films, screenings) == []


def test_original_matches_when_year_agrees():
    films = [_film("Suspiria", 1977, "suspiria")]
    screenings = [_screening("Suspiria", 1977, "suspiria-1977")]
    result = match_screenings(films, screenings)
    assert len(result) == 1
    assert result[0]["check"] is False


def test_restoration_label_still_matches():
    films = [_film("Chinatown", 1974, "chinatown")]
    screenings = [_screening("Chinatown (4K restauratie)", 1974, "chinatown-1974")]
    result = match_screenings(films, screenings)
    assert len(result) == 1
    assert result[0]["showings"][0]["cinema"] == "EYE"


def test_missing_year_matches_exactly_and_is_flagged():
    films = [_film("Red Desert", 1964, "red-desert")]
    screenings = [_screening("Red Desert", None, "red-desert")]
    result = match_screenings(films, screenings)
    assert len(result) == 1
    assert result[0]["check"] is True


def test_missing_year_does_not_fuzzy_match():
    films = [_film("Red Desert", 1964, "red-desert")]
    screenings = [_screening("Red Deserts of Mars", None, "red-deserts-of-mars")]
    assert match_screenings(films, screenings) == []


def test_year_tolerance_of_one():
    films = [_film("The Third Man", 1949, "the-third-man")]
    assert len(match_screenings(films, [_screening("The Third Man", 1950, "x-1950")])) == 1
    assert match_screenings(films, [_screening("The Third Man", 1955, "x-1955")]) == []


def test_travel_time_and_city_label_applied():
    films = [_film("Chinatown", 1974, "chinatown")]
    screenings = [_screening("Chinatown", 1974, "chinatown-1974", city="amsterdam")]
    result = match_screenings(
        films, screenings,
        travel_by_city={"amsterdam": 35},
        city_labels={"amsterdam": "Amsterdam"},
    )
    assert result[0]["showings"][0]["travel_min"] == 35
    assert result[0]["showings"][0]["city"] == "Amsterdam"


def test_duplicate_slots_collapse():
    films = [_film("Chinatown", 1974, "chinatown")]
    dup = _screening("Chinatown", 1974, "chinatown-1974")
    result = match_screenings(films, [dup, dup])
    assert len(result[0]["showings"]) == 1


def test_alias_blocks_a_wrong_match():
    films = [_film("Suspiria", 1977, "suspiria")]
    screenings = [_screening("Suspiria", 1977, "suspiria-2018")]
    aliases = {"block": {"suspiria 2018": "suspiria-2018"}}
    assert match_screenings(films, screenings, aliases=aliases) == []


def test_real_letterboxd_sample_parses():
    sample = FIXTURES / "letterboxd-list.html"
    if not sample.is_file():
        print("  (skipped: no letterboxd fixture)")
        return
    films = _parse_page(sample.read_text(encoding="utf-8"))
    assert len(films) == 9, f"expected 9 films, got {len(films)}"
    titles = {f.title for f in films}
    assert "The Third Man" in titles
    assert "Suspiria" in titles
    by_title = {f.title: f for f in films}
    assert by_title["The Third Man"].year == 1949
    assert by_title["Suspiria"].year == 1977


def test_real_bioscopen_sample_parses():
    sample = FIXTURES / "bioscopen-amsterdam.html"
    if not sample.is_file():
        print("  (skipped: no bioscopen fixture)")
        return
    screenings = parse_city(sample.read_text(encoding="utf-8"), "amsterdam")
    assert len(screenings) > 50, f"expected many screenings, got {len(screenings)}"
    assert all(s.cinema for s in screenings)
    assert all(s.start for s in screenings)
    assert all("T" in s.start for s in screenings)
    # Cinema names must come from the block header, not the ticket title, so a
    # film called "New York" cannot produce a cinema of "New York in Cinecenter".
    assert not any(" in " in s.cinema for s in screenings)
    cinemas = {s.cinema for s in screenings}
    assert "Cinecenter" in cinemas, sorted(cinemas)[:20]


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
