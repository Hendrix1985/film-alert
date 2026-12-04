"""Tests for re-using stored screenings (--list-only)."""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from filmalert.main import load_stored_screenings  # noqa: E402

AMS = ZoneInfo("Europe/Amsterdam")
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=AMS)


def write(tmp: Path, payload) -> Path:
    path = tmp / "screenings.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def row(start, title="Persona"):
    return {
        "title": title, "year": 1966, "source_slug": "persona-1966",
        "cinema": "EYE", "city": "amsterdam", "start": start,
        "tickets": "https://t/1", "rating": 8.0, "source": "filmladder",
    }


def stored(scraped_at, rows):
    return {"generated_at": scraped_at, "days_ahead": 14,
            "cities": ["amsterdam"], "count": len(rows), "screenings": rows}


def test_missing_file_is_a_problem():
    with tempfile.TemporaryDirectory() as d:
        got, at, problem = load_stored_screenings(
            Path(d) / "nope.json", NOW, 14, 3
        )
        assert got == [] and "no stored screenings" in problem


def test_fresh_data_is_reused():
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), stored(
            (NOW - timedelta(hours=6)).isoformat(),
            [row((NOW + timedelta(days=2)).isoformat())],
        ))
        got, at, problem = load_stored_screenings(path, NOW, 14, 3)
        assert problem == "", problem
        assert len(got) == 1
        assert got[0].title == "Persona"
        assert got[0].rating == 8.0


def test_too_old_is_rejected():
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), stored(
            (NOW - timedelta(days=5)).isoformat(),
            [row((NOW + timedelta(days=2)).isoformat())],
        ))
        got, at, problem = load_stored_screenings(path, NOW, 14, 3)
        assert got == []
        assert "5.0 days old" in problem, problem


def test_age_boundary():
    with tempfile.TemporaryDirectory() as d:
        rows = [row((NOW + timedelta(days=2)).isoformat())]
        just_ok = write(Path(d), stored(
            (NOW - timedelta(days=2, hours=23)).isoformat(), rows))
        assert load_stored_screenings(just_ok, NOW, 14, 3)[2] == ""

        just_old = write(Path(d), stored(
            (NOW - timedelta(days=3, hours=1)).isoformat(), rows))
        assert load_stored_screenings(just_old, NOW, 14, 3)[2] != ""


def test_past_showings_are_dropped():
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), stored(
            (NOW - timedelta(hours=6)).isoformat(),
            [
                row((NOW - timedelta(days=1)).isoformat(), "Yesterday"),
                row((NOW + timedelta(days=1)).isoformat(), "Tomorrow"),
            ],
        ))
        got, at, problem = load_stored_screenings(path, NOW, 14, 3)
        assert problem == ""
        assert [s.title for s in got] == ["Tomorrow"]


def test_showings_beyond_the_window_are_dropped():
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), stored(
            (NOW - timedelta(hours=6)).isoformat(),
            [
                row((NOW + timedelta(days=3)).isoformat(), "Near"),
                row((NOW + timedelta(days=40)).isoformat(), "Far"),
            ],
        ))
        got, _, problem = load_stored_screenings(path, NOW, 14, 3)
        assert problem == ""
        assert [s.title for s in got] == ["Near"]


def test_all_past_means_unusable():
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), stored(
            (NOW - timedelta(hours=6)).isoformat(),
            [row((NOW - timedelta(days=1)).isoformat())],
        ))
        got, _, problem = load_stored_screenings(path, NOW, 14, 3)
        assert got == []
        assert "still upcoming" in problem


def test_empty_and_corrupt_files_are_rejected_not_raised():
    with tempfile.TemporaryDirectory() as d:
        empty = write(Path(d), stored(NOW.isoformat(), []))
        assert load_stored_screenings(empty, NOW, 14, 3)[2] != ""

        bad = Path(d) / "screenings.json"
        bad.write_text("{not json", encoding="utf-8")
        got, _, problem = load_stored_screenings(bad, NOW, 14, 3)
        assert got == [] and "unreadable" in problem


def test_missing_timestamp_is_rejected():
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), {"screenings": [row(NOW.isoformat())]})
        got, _, problem = load_stored_screenings(path, NOW, 14, 3)
        assert got == [] and "timestamp" in problem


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
