# Film Alert – build document

Dec 4, 2026 · @Torben

## Goal

Film Alert tells you on your Android phone when a film from your Letterboxd list is showing at a cinema within about an hour of Amersfoort Centraal. Every Tuesday at 12:00 (Amsterdam time) a push notification lists the matches. A web page on your home screen shows the full list with showtimes and ticket links.

- **Watchlist:** the films on [Classics in the cinema](https://letterboxd.com/hendrix/list/classics-in-the-cinema/) (Letterboxd user hendrix). Later maybe recommendations based on your taste.
- **Cinema listings:** every cinema within about 1 hour of travel from Amersfoort Centraal, all of Amsterdam included. The region can change when you visit another city.
- **Matches and alerts:** films that appear in both, in one list, with a weekly push.

Constraints: no server of your own, works on Android, free.

## Where we left off

The architecture is decided (below); no code has been written yet. The blocker is a GitHub account: on the old computer GitHub showed an "unusual activity" bot check during sign-in.

- **GitHub check:** usually clears by itself. Close developer tools (F12), turn off VPN, proxy and ad-block extensions, try another browser or mobile data, or wait an hour. Still stuck → contact GitHub Support. Last resort → GitLab (see Risks).
- **Chrome on the old computer:** chrome://flags had "Insecure origins treated as secure" switched on for one local network address, which shows a warning bar. Reset it to Default and relaunch Chrome. If the new computer shows the same bar, check chrome://flags there too.

First actions on the new computer:

- [ ] Create or sign in to a GitHub account
- [ ] Install Git and Python 3.12 or newer
- [ ] Install the ntfy app on your phone (Play Store or F-Droid)
- [ ] Paste the prompt at the end of this doc into Claude Code

## Architecture

A weekly job on GitHub does the scraping and matching; the phone only shows the results and receives the push. No server of your own, no cost.

| Part | Service | Role |
| --- | --- | --- |
| Weekly job | GitHub Actions (free scheduled runs) | Reads the list, collects listings, matches, saves JSON, sends the push |
| Phone page | GitHub Pages (free static hosting) | Shows the matches; added to the Android home screen it opens like an app |
| Push | ntfy.sh + ntfy Android app (free, no account) | Delivers the Tuesday 12:00 notification; tapping it opens the page |

Why not the alternatives:

- **Web page that scrapes when opened:** browsers block a page from reading other sites (CORS), so it would need a third-party proxy that breaks often. Slow and no push.
- **Native Android app:** works, but needs Android Studio and installing APK files, and every scraper fix means rebuilding and reinstalling.

## Data sources

None of these has been checked yet; build step 1 tests each one before anything is built on it. The plan is one site that collects listings for many cinemas, instead of 50+ cinema websites.

| Source | What it gives | Use |
| --- | --- | --- |
| [Letterboxd list](https://letterboxd.com/hendrix/list/classics-in-the-cinema/) | Titles, years, Letterboxd links (film pages link to TMDB and IMDb) | Watchlist. The list has several pages |
| [Filmladder](https://www.filmladder.nl/) | Listings for nearly all Dutch cinemas, by city | Main listing source, if it checks out |
| [Cineville](https://www.cineville.nl/) | Art-house cinemas, where most classics play | Second source, fills gaps |
| [Eye Filmmuseum](https://www.eyefilm.nl/) | Eye's own programme, many classics | Only if the sources above miss it |
| [Pathé](https://www.pathe.nl/) | Pathé cinemas, including classics screenings | Only if the sources above miss it |
| [TMDB](https://www.themoviedb.org/) API | Dutch and alternative titles, film ids | Better matching, later recommendations. Free API key |

Rules for reading these sites:

- Only sources that load without a bot check. The job never works around bot protection; a blocked source is replaced.
- Respect robots.txt and the site's terms. One run a week, few requests, a pause between them, a plain user agent.
- Fallback for Letterboxd: if hendrix is your account, Letterboxd's data export (in the account settings) includes your lists as CSV. Drop that file in the repo when the list changes.

## Region

The default region is every city about an hour or less by train from Amersfoort Centraal. The times below are approximate and from memory; check them in the NS journey planner in build step 4. They are train times only; a cinema can be another 5–20 minutes from the station.

| City | Train from Amersfoort Centraal (approx. min) | In default region |
| --- | --- | --- |
| Amersfoort | 0 | Yes |
| Utrecht | 15 | Yes |
| Hilversum | 20 | Yes |
| Harderwijk | 20 | Yes |
| Apeldoorn | 30 | Yes |
| Amsterdam (all cinemas) | 35 | Yes |
| Zwolle | 35 | Yes |
| Almere | 40 | Yes |
| Ede | 40 | Yes |
| Deventer | 45 | Yes |
| Gouda | 45 | Yes |
| Arnhem | 55–60 | Borderline |
| Haarlem, Leiden, Den Haag, Rotterdam | 60–65 | Borderline |
| Nijmegen | 70 | No |

Smaller towns along these lines (Baarn, Bussum, Nijkerk, Barneveld, Zeist and others) are added from the listing source in step 3.

**Visiting another city:** the region lives in `config/regions.json` as presets: a base city plus its cities and travel minutes. The phone page has a preset picker and a max-travel-time slider; the push always uses the home preset. If the listing source covers the whole country cheaply, the job collects everything and any preset works at once. Otherwise a new preset is added to the config before the trip and the next run includes it.

## Matching

A list film matches a screening when the cleaned-up titles agree and the release years are within one year; a small alias file fixes the cases that slip through.

1. **Per list film:** title, original title, year and TMDB id. Optionally add Dutch and alternative titles from TMDB.
2. **Clean up screening titles:** lowercase, remove accents and punctuation, strip labels such as "(4K restauratie)", "35mm", "re-release", "classics", "OV", and a leading The / De / Het.
3. **Match:** equal cleaned titles, or a fuzzy score of 90 or more, and year within ±1 when the source gives a year. No year in the source → exact title only, marked "check" on the page.
4. **Aliases:** `config/aliases.json` maps a cinema's title to a list film, or blocks a wrong match.
5. **Remakes:** the year check keeps a remake from matching the original (Suspiria 1977 vs 2018). Without a year, use director or runtime when the source has them.

## Notification

The job runs early Tuesday morning and hands the message to ntfy with a delivery time of 12:00 Amsterdam time, so the push arrives at noon however late GitHub starts the job and whether it is summer or winter time.

- **Schedule:** GitHub cron `0 6 * * 2` = Tuesday 06:00 UTC (07:00 in winter, 08:00 in summer in NL). GitHub runs can start late; that is harmless here.
- **Delivery time:** the job computes Tuesday 12:00 Europe/Amsterdam and sends it as ntfy's scheduled-delivery time (the `At` header). Check ntfy.sh's maximum delay in step 7.
- **Topic:** a long random topic name works as a password, e.g. `film-alert-` plus 20 random characters. It is stored as the GitHub secret `NTFY_TOPIC`; you subscribe to it in the ntfy app.
- **Message:** title "Film Alert: 3 films this week". One line per film with cinema, city and first showtime; new matches marked. Tapping opens the phone page.
- **Nothing matched:** no push by default (setting `notify_when_empty` in `config/settings.json`).
- **Problems:** if a source returns zero screenings, the push says so, so a broken scraper does not go unnoticed.

## Phone page

A static page on GitHub Pages that reads `data/matches.json`. Added to the Android home screen it opens full screen with its own icon.

- **Matches, grouped by film:** each showing has cinema, city, travel time, date and time, and a ticket link. Links to the film's Letterboxd page; "new this week" badge; "check" mark on uncertain matches.
- **Last updated:** when the job last ran, and per source whether it worked.
- **Settings, stored on the phone:** region preset, max travel time, cities on or off, how far ahead (default 2 weeks).
- **Refresh now (optional):** starts the GitHub job on demand; results appear a few minutes later. It needs a GitHub token with access to this one repo's Actions only, stored on the phone only.

## Tech stack and repository

Python for the weekly job, plain HTML, CSS and JavaScript for the page (no build step), one public GitHub repository called `film-alert`.

- **Job:** Python 3.12, `httpx` or `requests`, `beautifulsoup4` or `selectolax`, `rapidfuzz` for fuzzy titles, `zoneinfo` for Amsterdam time.
- **Page:** vanilla JS, a web app manifest and icon for the home screen.
- **Hosting:** GitHub Actions deploys `site/` plus `data/matches.json` to GitHub Pages.
- **Public repo:** free GitHub Pages needs one. Everything in it is public anyway; the ntfy topic stays a secret.

```
film-alert/
├─ .github/workflows/weekly.yml   # Tuesday cron + manual run: scrape, match, commit, deploy, notify
├─ config/
│  ├─ settings.json    # list URL, notify rules, home preset
│  ├─ regions.json     # presets: base city -> cities + travel minutes
│  └─ aliases.json     # manual title fixes
├─ filmalert/
│  ├─ letterboxd.py    # list -> watchlist
│  ├─ sources/         # one module per listing source
│  ├─ match.py
│  ├─ notify.py        # ntfy
│  └─ main.py          # runs everything
├─ data/                # written by the job, committed each run
│  ├─ watchlist.json
│  ├─ screenings.json
│  └─ matches.json     # what the page reads
├─ site/                # the phone page
├─ tests/               # saved sample pages + matching tests
├─ requirements.txt
└─ README.md
```

One entry in `matches.json`:

```json
{
  "film": {"title": "Paris, Texas", "year": 1984, "letterboxd": "https://letterboxd.com/film/paris-texas/"},
  "new": true,
  "check": false,
  "showings": [
    {"cinema": "Eye Filmmuseum", "city": "Amsterdam", "travel_min": 35,
     "start": "2026-12-10T20:30:00+01:00", "tickets": "https://...", "source": "filmladder"}
  ]
}
```

## Build steps

Nine steps, in order; each ends with a check. Step 1 decides the sources, so stop there and review before building the rest. Accounts and tools come first (see Where we left off).

- [ ] **1. Check the data sources**

  Fetch the Letterboxd list and each listing source, from this computer and from a test GitHub Actions run. Look for bot checks, robots.txt rules, page structure and coverage of the region. Done when the chosen sources are noted in the README.
- [ ] **2. Letterboxd reader**

  All pages of the list into `data/watchlist.json`. Done when the film count equals the count on Letterboxd.
- [ ] **3. Listing scraper**

  Chosen source(s) into `data/screenings.json`, default region, next 14 days. Done when three cinemas are spot-checked against their own websites.
- [ ] **4. Region config**

  `config/regions.json` with the home preset; travel times checked in the NS journey planner. Done when every city in the screenings is either in the preset or left out on purpose.
- [ ] **5. Matcher**

  `match.py`, `aliases.json`, tests on saved sample pages. Done when the tests pass, including a remake and a "(4K restauratie)" title.
- [ ] **6. Phone page**

  `site/` reading `matches.json`; test locally with `python -m http.server`. Done when it works in Chrome's mobile view.
- [ ] **7. Push**

  `notify.py` with the 12:00 delivery time; test with an immediate send first. Done when a test push arrives on the phone.
- [ ] **8. GitHub job and hosting**

  `weekly.yml` with the Tuesday cron and a manual run button; commits `data/`, deploys the page, uses the secret `NTFY_TOPIC`. Done when a manual run updates the page and schedules the push.
- [ ] **9. Phone setup**

  Open the page, Add to Home screen; subscribe to the topic in ntfy. Done when the first Tuesday push arrives at 12:00.

## Risks and open questions

The biggest unknown is whether the sources can be read from GitHub's servers; step 1 settles it.

| Risk | Effect | Fallback |
| --- | --- | --- |
| Letterboxd blocks GitHub's servers | Watchlist not updated | Letterboxd data export (CSV) in the repo, or run the list step on your PC |
| A listing source adds a bot check or changes layout | Cinemas missing | Switch source; the push reports sources that return nothing |
| Titles differ between Letterboxd and cinemas | Missed or wrong alerts | Aliases file; "check" mark on uncertain matches |
| GitHub sign-in keeps failing | No hosting | GitLab: scheduled pipelines and GitLab Pages, also free; new accounts may need phone verification |
| GitHub pauses scheduled jobs in public repos after 60 days without activity | Alerts stop | The weekly data commit counts as activity |
| GitHub starts the job late | None | ntfy holds the push until 12:00 |

Open questions:

- Is hendrix your own Letterboxd account? That decides the export fallback and whether recommendations can use your ratings.
- Travel time: train only, or door to door including the walk or tram to the cinema?
- How far ahead should the page show screenings? Default: 2 weeks.
- A push when nothing matches? Default: no.

## Later

Once the weekly alert works, these build on the same data.

- **Other classics nearby:** films at least 25 years old, or labelled as a restoration or re-release, playing in the region but not on your list, ranked by Letterboxd average rating. Cheapest form of recommendations.
- **Similar to your list:** TMDB recommendations for your list films, kept only when they are actually playing nearby.
- **Based on your ratings:** if hendrix is your account, weight suggestions by your own ratings and diary.
- **Trip presets:** region presets for cities you visit.
- **Calendar:** add a screening to your phone's calendar from the page.
- **More lists:** your Letterboxd watchlist or other lists next to Classics in the cinema.

## Prompt for the new computer

Open an empty project folder in Claude Code (signed in to the same Claude account) and paste this:

```
I'm building "Film Alert". The full plan is in this Claude doc: https://claude.ai/artifact/L7bcfUm7YRg34tXdQgkcUf
Read it with the docs tools (don't web-fetch it). Start with "Where we left off", then do build step 1
(check the data sources) and report what works before building anything else.
```

If Claude there cannot open the doc, export it as Markdown, save it in the project folder as `BUILD.md`, and replace the link in the prompt with "Read BUILD.md".
