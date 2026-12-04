# Film Alert

Tells you when a film from the Letterboxd list
[Classics in the cinema](https://letterboxd.com/hendrix/list/classics-in-the-cinema/)
is showing at a cinema within about an hour of Amersfoort Centraal.

A GitHub Actions job runs every Tuesday morning, scrapes the listings, matches
them against the list and hands the result to ntfy, which delivers the push at
12:00 Amsterdam time. A static page on GitHub Pages shows the full list.

No server, no cost. The plan is in `Film Alert – build document.md`.

## Chosen data sources (build step 1)

Checked on 4 Dec 2026 from a local machine.

| Source | Verdict | Notes |
| --- | --- | --- |
| Letterboxd list | **Used** | Server-rendered; every film is in the HTML as `data-item-name` / `data-item-slug`. No bot check. |
| Filmladder `/<city>/bioscopen` | **Used** | One request per city returns every cinema, film and showtime for the week. |
| Filmladder `/<city>/films` | Not used | Lists films but carries no showtimes. |
| Filmladder `/film/<slug>/popup/<city>` | Not used | Redirects to the bare film page and drops the showtimes. |
| Cineville | **Not needed** | Filmladder already covers the art-house cinemas (EYE, LAB111, Kriterion, Het Ketelhuis, De Uitkijk, Rialto, Filmhallen, Cinecenter, De Balie). |
| Eye, Pathé | Not needed | Both already appear inside Filmladder. |
| TMDB | Not needed yet | Matching works on titles and years alone so far. |

A first live run scanned **7,690 screenings across 20 cities** and found 1 of the
9 list films showing.

### Why `/<city>/bioscopen`

It is the only page that carries showtimes in a single request, and the markup is
unusually good: each slot is a `div[itemprop="startDate"]` whose `content`
attribute is a full ISO 8601 timestamp **with a timezone offset**, so no date
parsing or DST guessing is needed. The film slug (`black-narcissus-1947`) supplies
the release year, which is what keeps remakes apart.

### robots.txt

Both sources were checked before anything was fetched.

- **Filmladder** disallows only `/kaartjes/*` and `/film/*voorstellingen`. The
  pages used here are neither. Ticket links are *linked to*, never fetched.
- **Letterboxd** disallows a long list of AI crawlers (including `ClaudeBot`)
  but permits `User-agent: *` on list pages. The job identifies itself plainly
  as `film-alert/0.1`, makes one request a week and pauses between requests.
- The job never works around a bot check. `filmalert/http.py` raises
  `BotCheckError` if a challenge page appears, so a blocked source fails loudly
  and gets replaced rather than evaded.

## Run it locally

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows; use source .venv/bin/activate elsewhere
pip install -r requirements.txt

python -m filmalert.main --no-notify     # scrape + match -> data/
python scripts/serve_local.py            # page on http://127.0.0.1:8000/
python tests/test_match.py               # 13 tests
python tests/test_recommend.py           # 13 tests
python tests/test_notify.py              # 12 tests
```

On Windows, set `PYTHONIOENCODING=utf-8` first: the console defaults to cp1252
and the job prints film titles such as *Le Fabuleux Destin d'Amélie Poulain*.

Useful flags:

| Flag | Effect |
| --- | --- |
| `--no-notify` | Never send a push |
| `--notify-now` | Send immediately instead of scheduling for Tuesday noon |
| `--dry-run` | Print the result, write nothing |
| `--cities utrecht,amsterdam` | Only these cities (fast while developing) |
| `--max-travel 35` | Override the preset's travel limit |

A full run takes a few minutes: 20 cities with a 3 second pause between requests.

## Layout

```
config/settings.json    list URL, notify rules, thresholds
config/regions.json     presets: base city -> cities + travel minutes
config/aliases.json     manual title fixes (map / block)
filmalert/http.py       shared client: plain UA, delay, bot-check detection
filmalert/letterboxd.py list -> watchlist (plus CSV-export fallback)
filmalert/sources/      filmladder.py parses /<city>/bioscopen
filmalert/match.py      title normalisation + year gate
filmalert/recommend.py  other classics nearby, ranked by rating
filmalert/notify.py     ntfy push with scheduled delivery
filmalert/main.py       runs everything
data/                   written each run, committed by the job
site/                   the phone page (vanilla JS, no build step)
tests/fixtures/         trimmed real pages, used by the parsing tests
```

## Matching

A screening matches a list film when the normalised titles agree and the years
are within one.

1. Normalise: lowercase, strip accents, drop decorative parentheticals
   (`(4K restauratie)`, `(2018)`), remove labels (`35mm`, `re-release`, `OV`,
   `director's cut`, …), `&` → `and`, strip a leading `The` / `De` / `Het`.
2. Compare: exact normalised match, or a RapidFuzz score ≥ 90.
3. Gate on the year: within ±1 when the source gives one.
4. No year from the source → exact title only, and the result is flagged
   **check** on the page.
5. `config/aliases.json` can force (`map`) or forbid (`block`) a match.

Remakes stay apart because the year gate runs after the title comparison:
*Suspiria* (1977) does not match `suspiria-2018`. *The Rock* (1996) scores 88.9
against *Rocky* (1976) — below the threshold, and the year gate would reject it
anyway.

## Other classics nearby

Under the matches the page lists classics that are playing in the region but are
**not** on your list, so there is something to look at even in a quiet week.

Filmladder prints an IMDb rating next to every film (about 85% have one), so this
costs no extra requests and needs no API key. A film qualifies when it is at least
`min_age_years` old, rated at least `min_rating`, and not on the list — matched or
not, so a list film never shows up as a suggestion. Ranked by rating, best first.

Tune it in `config/settings.json`:

```json
"recommendations": { "enabled": true, "min_age_years": 25, "min_rating": 7.0, "max_films": 12 }
```

These are page-only. The weekly push still covers just your own list.

The **Filters** panel also lists the films being searched for, with a filled dot
next to the ones currently showing, and links each to its Letterboxd page.

## Deploying

1. Push this repo to GitHub (public, so Pages is free).
2. **Settings → Pages → Source: GitHub Actions.**
3. **Settings → Secrets and variables → Actions → New repository secret:**
   `NTFY_TOPIC` = `film-alert-` plus ~20 random characters. The long name is the
   only thing keeping the topic private.
4. **Actions → Weekly film alert → Run workflow** to test it.
5. Subscribe to the same topic in the ntfy Android app, then open the Pages URL
   on the phone and *Add to Home screen*.

The job commits `data/` on every run, which also keeps GitHub from pausing the
cron after 60 days of inactivity.

## Still open

- Travel times in `config/regions.json` come from the build document and have
  **not** been checked in the NS journey planner (build step 4). They are train
  times only; a cinema can be another 5–20 minutes from the station.
- Zwolle, Den Haag and Rotterdam sit at or past the one-hour edge; the preset's
  `default_max_travel_min` of 60 currently excludes Den Haag and Rotterdam.
- Only the home preset exists. Add another to `config/regions.json` before a trip.
- "Refresh now" from the phone (build step 9, optional) is not implemented.
- Recommendations rank by IMDb rating, not by the Letterboxd average the build
  document suggested, because Filmladder already supplies IMDb for free. Taste-based
  suggestions still need TMDB or your Letterboxd ratings.
