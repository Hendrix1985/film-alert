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

1. Create an **empty public** repository on GitHub called `film-alert`
   (public, so Pages is free). Do not add a README or .gitignore.
2. Push:

   ```bash
   git remote add origin https://github.com/<you>/film-alert.git
   git push -u origin main
   ```

3. **Settings → Pages → Source: GitHub Actions.**
4. **Actions → Weekly film alert → Run workflow.** The first run populates the
   page and publishes it at `https://<you>.github.io/film-alert/`.

The job commits `data/` on every run, which also keeps GitHub from pausing the
cron after 60 days of inactivity. Those commits use `GITHUB_TOKEN`, which by
design does not re-trigger workflows, so there is no loop.

### Notifications are optional

Nothing needs to be configured for the push. If the `NTFY_TOPIC` secret is not
set, the job logs `NTFY_TOPIC not set; skipping push` and carries on. Set the
secret later if you ever want the Tuesday notification.

## Refreshing from the phone

Two speeds, because re-reading your list is cheap and re-scraping 20 cities is not.

| | What it does | Time | Filmladder requests |
| --- | --- | --- | --- |
| **Refresh** | Re-reads the Letterboxd list, re-matches the screenings already committed in `data/` | ~1.5 min | **none** |
| **Re-scan every cinema** | Fetches all 20 cities again | ~3.5 min | 20 |
| Tuesday cron | Always a full scrape | ~3.5 min | 20 |

Use **Refresh** after editing your list — that is the common case, and it puts no
load on Filmladder at all. Use **Re-scan** if a film should be showing but is not
listed, which means the stored listings predate the cinema announcing it.

If the stored screenings are older than `max_stored_age_days` (default 3), a quick
refresh upgrades itself to a full scrape rather than matching stale listings. The
page shows both timestamps so you can always tell which you are looking at.

Locally:

```bash
python -m filmalert.main --no-notify             # full scrape
python -m filmalert.main --no-notify --list-only # re-match what is stored
```

`data/screenings.json` is committed on purpose. It is 2.4 MB but is overwritten
rather than appended, so git deltas it to roughly 90 KB per weekly commit —
about 4 MB of history a year, measured over 8 simulated runs.

It needs a GitHub token, because starting a workflow is a write action:

1. GitHub → **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token.**
2. **Repository access:** Only select repositories → `film-alert`.
3. **Permissions → Repository permissions → Actions: Read and write.** Nothing else.
4. Set an expiry you are comfortable with, generate, and copy it.
5. On the page: **Filters → Refresh access**, paste, **Save**.

The token is kept in that browser's `localStorage` only. It is never part of the
page, so visitors to the public site cannot see it — but anyone with that unlocked
phone could, which is why the token is scoped to one repository and one permission.
**Forget this token** removes it; *Reset filters* deliberately does not.

Without a token the page still works; Refresh just explains what is missing.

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
