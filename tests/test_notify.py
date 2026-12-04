"""Tests for the scheduled-delivery time and the push message body."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from filmalert.notify import (  # noqa: E402
    AMSTERDAM, _ascii_header, build_message, next_tuesday_noon,
)

UTC = ZoneInfo("UTC")


def at(y, m, d, hh=0, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=AMSTERDAM)


def test_from_a_thursday_goes_to_next_tuesday():
    got = next_tuesday_noon(at(2026, 12, 4, 7, 0))  # Friday
    assert got == at(2026, 12, 8, 12, 0), got
    assert got.weekday() == 1


def test_tuesday_before_noon_uses_today():
    assert next_tuesday_noon(at(2026, 12, 8, 6, 30)) == at(2026, 12, 8, 12, 0)


def test_tuesday_after_noon_rolls_to_next_week():
    assert next_tuesday_noon(at(2026, 12, 8, 12, 1)) == at(2026, 12, 15, 12, 0)


def test_winter_noon_is_eleven_utc():
    """Winter: Amsterdam is UTC+1, so 12:00 local == 11:00 UTC."""
    got = next_tuesday_noon(at(2026, 12, 4, 7, 0)).astimezone(UTC)
    assert (got.hour, got.minute) == (11, 0), got


def test_summer_noon_is_ten_utc():
    """Summer: Amsterdam is UTC+2, so 12:00 local == 10:00 UTC.

    This is the whole point of scheduling delivery instead of sending directly.
    """
    got = next_tuesday_noon(at(2026, 7, 2, 7, 0)).astimezone(UTC)
    assert (got.hour, got.minute) == (10, 0), got


def test_delivery_is_always_local_noon_all_year():
    for month in range(1, 13):
        got = next_tuesday_noon(at(2026, month, 1, 7, 0))
        assert got.hour == 12 and got.minute == 0, (month, got)
        assert got.weekday() == 1, (month, got)


def _match(title, year, cinema="EYE", city="Amsterdam", check=False):
    return {
        "film": {"title": title, "year": year, "letterboxd": "", "slug": "s"},
        "check": check,
        "showings": [{
            "cinema": cinema, "city": city, "travel_min": 35,
            "start": "2026-12-10T20:30:00+01:00", "tickets": "", "source": "filmladder",
        }],
    }


def test_message_counts_and_lists_films():
    title, body = build_message(
        [_match("Paris, Texas", 1984), _match("Chinatown", 1974)], []
    )
    assert title == "Film Alert: 2 films this week"
    assert "Paris, Texas (1984)" in body
    assert "EYE, Amsterdam" in body
    assert "Thu 10 Dec 20:30" in body


def test_singular_for_one_film():
    title, _ = build_message([_match("Chinatown", 1974)], [])
    assert title == "Film Alert: 1 film this week"


def test_check_flag_is_marked():
    _, body = build_message([_match("Chinatown", 1974, check=True)], [])
    assert "(check)" in body


def test_problems_are_reported_so_a_broken_scraper_is_noticed():
    _, body = build_message([], ["filmladder returned zero screenings"])
    assert "Problems:" in body
    assert "zero screenings" in body


def test_empty_message_is_still_readable():
    title, body = build_message([], [])
    assert title == "Film Alert: 0 films this week"
    assert "No films" in body


def test_header_is_latin1_safe():
    """ntfy headers must encode to latin-1 or the request fails."""
    folded = _ascii_header("Film Alert: Amélie & Café — 3 films")
    folded.encode("latin-1")
    assert "Amelie" in folded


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
