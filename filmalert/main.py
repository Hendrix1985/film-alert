"""Run the whole job: read the list, collect listings, match, save, notify."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import letterboxd, notify
from .http import BotCheckError, Fetcher
from .match import match_screenings
from .recommend import recommend
from .sources import filmladder

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
AMSTERDAM = ZoneInfo("Europe/Amsterdam")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def selected_cities(preset: dict, max_travel: int | None) -> list[dict]:
    limit = max_travel if max_travel is not None else preset["default_max_travel_min"]
    return [c for c in preset["cities"] if c["travel_min"] <= limit]


def collect_watchlist(settings: dict, fetcher: Fetcher, problems: list[str]) -> list:
    """Letterboxd first; fall back to the CSV export if it blocks us."""
    csv_path = ROOT / settings.get("letterboxd_csv_fallback", "")
    try:
        films = letterboxd.fetch_list(settings["letterboxd_list_url"], fetcher)
        if films:
            return films
        problems.append("Letterboxd returned no films")
    except (BotCheckError, Exception) as exc:  # noqa: BLE001
        problems.append(f"Letterboxd failed ({type(exc).__name__})")

    if csv_path.is_file():
        print(f"  falling back to {csv_path.name}", file=sys.stderr)
        return letterboxd.load_csv_fallback(csv_path)
    return []


def in_window(start: str, days_ahead: int, now: datetime) -> bool:
    try:
        when = datetime.fromisoformat(start)
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=AMSTERDAM)
    return now <= when <= now + timedelta(days=days_ahead)


def load_stored_screenings(
    path: Path, now: datetime, days_ahead: int, max_age_days: float
) -> tuple[list[filmladder.Screening], str, str]:
    """Re-use the screenings the last full run committed.

    Returns (screenings, scraped_at, problem). A non-empty problem means the
    stored data cannot be trusted and the caller should scrape instead.
    """
    if not path.is_file():
        return [], "", "no stored screenings yet"

    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], "", f"stored screenings unreadable ({type(exc).__name__})"

    scraped_at = stored.get("generated_at", "")
    rows = stored.get("screenings", [])
    if not rows:
        return [], scraped_at, "stored screenings are empty"

    try:
        age_days = (now - datetime.fromisoformat(scraped_at)).total_seconds() / 86400
    except (TypeError, ValueError):
        return [], scraped_at, "stored screenings have no usable timestamp"

    if age_days > max_age_days:
        return [], scraped_at, f"stored screenings are {age_days:.1f} days old"

    # Showings that have since passed are dropped; nothing in the past matters.
    screenings = [
        filmladder.Screening(**row)
        for row in rows
        if in_window(row.get("start", ""), days_ahead, now)
    ]
    if not screenings:
        return [], scraped_at, "no stored screenings are still upcoming"

    return screenings, scraped_at, ""


def _force_utf8_output() -> None:
    """Windows consoles default to cp1252, and film titles are not ASCII
    (Amélie, Paisà, La jetée). Without this the job crashes when it prints
    its results - after all the scraping work is done."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _force_utf8_output()
    parser = argparse.ArgumentParser(prog="film-alert")
    parser.add_argument("--preset", default=None, help="region preset to use")
    parser.add_argument("--max-travel", type=int, default=None)
    parser.add_argument("--cities", default=None, help="comma-separated city slugs")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--notify-now", action="store_true", help="send immediately")
    parser.add_argument("--dry-run", action="store_true", help="do not write data/")
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="re-read the Letterboxd list and re-match the screenings already "
        "stored in data/, without contacting any cinema listing source",
    )
    args = parser.parse_args(argv)

    settings = load_json(CONFIG / "settings.json")
    regions = load_json(CONFIG / "regions.json")
    aliases = load_json(CONFIG / "aliases.json")

    preset_name = args.preset or settings["home_preset"]
    preset = regions["presets"][preset_name]

    cities = selected_cities(preset, args.max_travel)
    if args.cities:
        wanted = {c.strip() for c in args.cities.split(",") if c.strip()}
        cities = [c for c in cities if c["city"] in wanted]

    now = datetime.now(AMSTERDAM)
    problems: list[str] = []
    source_status: dict[str, dict] = {}
    screenings_path = DATA / "screenings.json"

    # In list-only mode re-use what the last full run stored, but only if it is
    # recent enough to still describe what is playing.
    reused = False
    screenings: list[filmladder.Screening] = []
    scraped_at = ""
    if args.list_only:
        max_age = settings.get("max_stored_age_days", 3)
        screenings, scraped_at, stale = load_stored_screenings(
            screenings_path, now, settings["days_ahead"], max_age
        )
        if stale:
            print(f"Cannot re-use stored screenings: {stale}", file=sys.stderr)
            print("Falling back to a full scrape.", file=sys.stderr)
        else:
            reused = True
            print(
                f"Re-using {len(screenings)} stored screenings from {scraped_at}",
                file=sys.stderr,
            )

    with Fetcher(
        settings["user_agent"], settings.get("request_delay_seconds", 3)
    ) as fetcher:
        print("Reading Letterboxd list...", file=sys.stderr)
        films = collect_watchlist(settings, fetcher, problems)
        print(f"  {len(films)} films", file=sys.stderr)
        if not films:
            problems.append("watchlist is empty")

        ok_cities = len(cities) if reused else 0
        if not reused:
            print(f"Collecting listings for {len(cities)} cities...", file=sys.stderr)
            for city in cities:
                slug = city["city"]
                try:
                    found = filmladder.fetch_city(slug, fetcher)
                except Exception as exc:  # noqa: BLE001
                    print(f"  {slug:14} FAILED {type(exc).__name__}", file=sys.stderr)
                    problems.append(f"{slug}: {type(exc).__name__}")
                    continue
                ok_cities += 1
                kept = [
                    s for s in found if in_window(s.start, settings["days_ahead"], now)
                ]
                screenings.extend(kept)
                print(f"  {slug:14} {len(kept):>5} showtimes in window", file=sys.stderr)
            scraped_at = now.isoformat()

    source_status["filmladder"] = {
        "cities_requested": len(cities),
        "cities_ok": ok_cities,
        "screenings": len(screenings),
        "scraped_at": scraped_at,
        "reused": reused,
        "ok": ok_cities > 0 and len(screenings) > 0,
    }
    if ok_cities and not screenings:
        problems.append("filmladder returned zero screenings")

    travel_by_city = {c["city"]: c["travel_min"] for c in cities}
    city_labels = {c["city"]: c["label"] for c in cities}

    matches = match_screenings(
        films,
        screenings,
        travel_by_city=travel_by_city,
        city_labels=city_labels,
        aliases=aliases,
        fuzzy_threshold=settings.get("fuzzy_threshold", 90),
        year_tolerance=settings.get("year_tolerance", 1),
    )

    # "new this week" = not present in the previous run's matches.
    previous_path = DATA / "matches.json"
    previous: set[str] = set()
    if previous_path.is_file():
        try:
            old = load_json(previous_path)
            previous = {m["film"]["slug"] for m in old.get("matches", [])}
        except Exception:  # noqa: BLE001
            previous = set()
    for match in matches:
        match["new"] = match["film"]["slug"] not in previous if previous else False

    rec_settings = settings.get("recommendations", {})
    recommendations = (
        recommend(
            films,
            screenings,
            now=now,
            travel_by_city=travel_by_city,
            city_labels=city_labels,
            min_age_years=rec_settings.get("min_age_years", 25),
            min_rating=rec_settings.get("min_rating", 7.0),
            max_films=rec_settings.get("max_films", 12),
        )
        if rec_settings.get("enabled", True)
        else []
    )

    showing_slugs = {m["film"]["slug"] for m in matches}

    payload = {
        "generated_at": now.isoformat(),
        "preset": preset_name,
        "preset_label": preset["label"],
        "list_url": settings["letterboxd_list_url"],
        # Lets the page's Refresh button find the workflow to re-run.
        "repo": os.environ.get("GITHUB_REPOSITORY", settings.get("repo", "")),
        "workflow": "weekly.yml",
        "days_ahead": settings["days_ahead"],
        "cities": [
            {"city": c["city"], "label": c["label"], "travel_min": c["travel_min"]}
            for c in cities
        ],
        "sources": source_status,
        "problems": problems,
        "watchlist_count": len(films),
        "screenings_count": len(screenings),
        # When the cinema listings were last actually fetched, which in a
        # list-only run is older than generated_at.
        "screenings_scraped_at": scraped_at,
        "mode": "list-only" if reused else "full",
        # The page lists these under the filters so it is clear what was searched for.
        "watchlist": [
            {**f.to_dict(), "showing": f.slug in showing_slugs} for f in films
        ],
        "matches": matches,
        "recommendations": recommendations,
    }

    print(
        f"\n{len(matches)} of {len(films)} list films are showing "
        f"({len(screenings)} screenings scanned)",
        file=sys.stderr,
    )
    for match in matches:
        film = match["film"]
        flag = " [check]" if match["check"] else ""
        print(
            f"  {film['title']} ({film['year']}) - "
            f"{len(match['showings'])} showings{flag}",
            file=sys.stderr,
        )

    if recommendations:
        print(f"\n{len(recommendations)} other classics nearby:", file=sys.stderr)
        for rec in recommendations:
            film = rec["film"]
            print(
                f"  {film['rating']:>4}  {film['title']} ({film['year']}) - "
                f"{len(rec['showings'])} showings",
                file=sys.stderr,
            )

    if args.dry_run:
        print("\n--dry-run: nothing written", file=sys.stderr)
        return 0

    write_json(DATA / "watchlist.json", [f.to_dict() for f in films])
    if not reused:
        # Only a real scrape rewrites this. A list-only run would otherwise
        # discard the showings it filtered out as already past, shrinking the
        # stored set a little more on every refresh.
        write_json(
            screenings_path,
            {
                "generated_at": scraped_at,
                "days_ahead": settings["days_ahead"],
                "cities": [c["city"] for c in cities],
                "count": len(screenings),
                "screenings": [s.to_dict() for s in screenings],
            },
        )
    write_json(previous_path, payload)
    print(f"\nWrote {DATA / 'matches.json'}", file=sys.stderr)

    if args.no_notify:
        return 0

    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        print("NTFY_TOPIC not set; skipping push", file=sys.stderr)
        return 0
    if not matches and not settings.get("notify_when_empty", False) and not problems:
        print("Nothing matched; no push (notify_when_empty is false)", file=sys.stderr)
        return 0

    title, body = notify.build_message(matches, problems)
    deliver_at = None if args.notify_now else notify.next_tuesday_noon(now)
    # The workflow knows the Pages URL; settings.json is the manual override.
    click_url = os.environ.get("PAGE_URL", "").strip() or settings.get("page_url", "")
    result = notify.send(
        topic,
        title,
        body,
        click_url=click_url,
        deliver_at=deliver_at,
    )
    when = "immediately" if deliver_at is None else deliver_at.isoformat()
    print(f"Push queued for {when} (id {result.get('id', '?')})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
