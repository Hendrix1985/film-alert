/* Film Alert phone page: reads data/matches.json, filters it on the device. */

(() => {
  "use strict";

  const STORE = "film-alert.settings.v1";
  // Kept out of STORE so "Reset filters" cannot wipe it.
  const TOKEN_STORE = "film-alert.github-token";
  const TZ = "Europe/Amsterdam";
  const POLL_EVERY_MS = 10000;
  const POLL_LIMIT_MS = 10 * 60 * 1000;

  const el = {
    summary: document.getElementById("summary"),
    results: document.getElementById("results"),
    status: document.getElementById("status"),
    settings: document.getElementById("settings"),
    toggle: document.getElementById("settings-toggle"),
    travel: document.getElementById("travel"),
    travelOut: document.getElementById("travel-out"),
    days: document.getElementById("days"),
    daysOut: document.getElementById("days-out"),
    cities: document.getElementById("cities"),
    reset: document.getElementById("reset"),
    watchlist: document.getElementById("watchlist"),
    watchlistCount: document.getElementById("watchlist-count"),
    listLink: document.getElementById("list-link"),
    showRecs: document.getElementById("show-recs"),
    recommended: document.getElementById("recommended"),
    recommendedList: document.getElementById("recommended-list"),
    refresh: document.getElementById("refresh"),
    rescan: document.getElementById("rescan"),
    refreshStatus: document.getElementById("refresh-status"),
    tokenField: document.getElementById("token-field"),
    tokenState: document.getElementById("token-state"),
    token: document.getElementById("token"),
    tokenSave: document.getElementById("token-save"),
    tokenClear: document.getElementById("token-clear"),
  };

  let payload = null;
  let settings = loadSettings();

  function loadSettings() {
    try {
      return Object.assign({}, JSON.parse(localStorage.getItem(STORE) || "{}"));
    } catch {
      return {};
    }
  }

  function saveSettings() {
    try {
      localStorage.setItem(STORE, JSON.stringify(settings));
    } catch {
      /* private mode: filters just don't persist */
    }
  }

  /* ---------- dates ---------- */

  // Calendar day in Amsterdam, as YYYY-MM-DD, regardless of device timezone.
  function dayKey(date) {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit",
    }).format(date);
  }

  function timeLabel(date) {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(date);
  }

  function dayLabel(date) {
    const today = dayKey(new Date());
    const key = dayKey(date);
    if (key === today) return "Today";

    const tomorrow = new Date(Date.now() + 864e5);
    if (key === dayKey(tomorrow)) return "Tomorrow";

    return new Intl.DateTimeFormat("en-GB", {
      timeZone: TZ, weekday: "long", day: "numeric", month: "short",
    }).format(date);
  }

  /* ---------- filtering ---------- */

  function activeCities() {
    const all = (payload.cities || []).map((c) => c.city);
    const off = new Set(settings.citiesOff || []);
    return new Set(all.filter((c) => !off.has(c)));
  }

  // Display label -> city slug, so the city toggles can be applied to showings.
  function slugByLabel() {
    const map = new Map();
    for (const c of payload.cities || []) map.set(c.label, c.city);
    return map;
  }

  function filterEntries(entries) {
    const maxTravel = Number(settings.maxTravel ?? defaultTravel());
    const days = Number(settings.days ?? payload.days_ahead ?? 14);
    const on = activeCities();
    const bySlug = slugByLabel();
    const now = Date.now();
    const horizon = now + days * 864e5;

    const films = [];
    for (const entry of entries || []) {
      const showings = (entry.showings || []).filter((s) => {
        const t = new Date(s.start).getTime();
        if (!(t >= now - 36e5 && t <= horizon)) return false;
        if (s.travel_min != null && s.travel_min > maxTravel) return false;
        const slug = bySlug.get(s.city);
        if (slug && !on.has(slug)) return false;
        return true;
      });
      if (showings.length) films.push({ ...entry, showings });
    }
    return films;
  }

  function defaultTravel() {
    const cities = payload.cities || [];
    return cities.length ? Math.max(...cities.map((c) => c.travel_min)) : 60;
  }

  /* ---------- rendering ---------- */

  function render() {
    renderMatches();
    renderRecommendations();
  }

  function renderMatches() {
    const films = filterEntries(payload.matches);
    const showings = films.reduce((n, f) => n + f.showings.length, 0);

    el.summary.textContent = films.length
      ? `${films.length} ${films.length === 1 ? "film" : "films"} · ` +
        `${showings} ${showings === 1 ? "showing" : "showings"}`
      : "Nothing from your list is showing";

    el.results.innerHTML = "";
    if (!films.length) {
      el.results.append(
        node("div", "empty", [
          node("strong", null, ["No matches"]),
          document.createTextNode(
            (payload.matches || []).length
              ? "Your filters hide every showing. Widen the travel time or turn cities back on."
              : "None of the films on your list are playing in the region right now."
          ),
        ])
      );
      return;
    }

    for (const film of films) el.results.append(filmCard(film));
  }

  function filmCard(match) {
    const f = match.film;
    const head = node("div", "film-head");

    const title = node("h2", "film-title");
    const link = node("a", null, [f.title]);
    link.href = f.letterboxd;
    link.target = "_blank";
    link.rel = "noopener";
    title.append(link);
    if (f.year) title.append(node("span", "year", [` ${f.year}`]));
    head.append(title);

    if (match.new) head.append(node("span", "badge new", ["new"]));
    if (match.check) {
      const badge = node("span", "badge check", ["check"]);
      badge.title = "Matched without a confirmed year — verify before you travel";
      head.append(badge);
    }

    const card = node("article", "film", [head]);

    for (const { date, items } of groupByDay(match.showings)) {
      const group = node("div", "day-group", [node("div", "day-label", [dayLabel(date)])]);
      for (const s of items) group.append(showingRow(s));
      card.append(group);
    }

    return card;
  }

  function showingRow(s) {
    const where = node("div", "where", [s.cinema]);
    const bits = [s.city];
    if (s.travel_min != null) bits.push(`${s.travel_min} min`);
    where.append(node("div", "city", [bits.join(" · ")]));

    const row = node("div", "showing", [
      node("div", "time", [timeLabel(new Date(s.start))]),
      where,
    ]);

    if (s.tickets) {
      const a = node("a", "tickets", ["Tickets"]);
      a.href = s.tickets;
      a.target = "_blank";
      a.rel = "noopener";
      row.append(a);
    }
    return row;
  }

  /* ---------- recommendations ---------- */

  function renderRecommendations() {
    const wanted = settings.showRecs !== false;
    const films = wanted ? filterEntries(payload.recommendations) : [];

    el.recommended.hidden = films.length === 0;
    el.recommendedList.innerHTML = "";
    for (const film of films) el.recommendedList.append(recommendationRow(film));
  }

  // Compact and collapsed: these are suggestions, not the main event.
  function recommendationRow(entry) {
    const f = entry.film;
    const summary = document.createElement("summary");
    summary.className = "rec-summary";

    if (f.rating != null) summary.append(node("span", "rating", [f.rating.toFixed(1)]));

    const name = node("span", "rec-name", [f.title]);
    if (f.year) name.append(node("span", "year", [` ${f.year}`]));
    summary.append(name);

    const n = entry.showings.length;
    summary.append(node("span", "rec-count", [`${n} ${n === 1 ? "showing" : "showings"}`]));

    const details = document.createElement("details");
    details.className = "rec";
    details.append(summary);

    const body = node("div", "rec-body");
    const byDay = groupByDay(entry.showings);
    for (const { date, items } of byDay) {
      const group = node("div", "day-group", [node("div", "day-label", [dayLabel(date)])]);
      for (const s of items) group.append(showingRow(s));
      body.append(group);
    }

    const lb = node("a", "rec-link", ["Look it up on Letterboxd →"]);
    lb.href = f.letterboxd;
    lb.target = "_blank";
    lb.rel = "noopener";
    body.append(lb);

    details.append(body);
    return details;
  }

  function groupByDay(showings) {
    const byDay = new Map();
    for (const s of showings) {
      const d = new Date(s.start);
      const key = dayKey(d);
      if (!byDay.has(key)) byDay.set(key, { date: d, items: [] });
      byDay.get(key).items.push(s);
    }
    return [...byDay.values()].sort((a, b) => a.date - b.date);
  }

  /* ---------- watchlist ---------- */

  function renderWatchlist() {
    const films = payload.watchlist || [];
    el.watchlistCount.textContent = films.length ? `(${films.length})` : "";
    el.listLink.href = payload.list_url || "https://letterboxd.com/";

    el.watchlist.innerHTML = "";
    for (const f of films) {
      const li = document.createElement("li");
      li.className = "watch-item";
      li.dataset.showing = String(!!f.showing);

      const link = node("a", null, [f.title]);
      link.href = f.letterboxd;
      link.target = "_blank";
      link.rel = "noopener";

      li.append(node("span", "tick", [f.showing ? "●" : "○"]), link);
      if (f.year) li.append(node("span", "year", [` ${f.year}`]));
      if (f.showing) li.append(node("span", "watch-flag", ["showing"]));
      el.watchlist.append(li);
    }
  }

  function stamp(iso) {
    if (!iso) return "unknown";
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: TZ, dateStyle: "medium", timeStyle: "short",
    }).format(new Date(iso));
  }

  function renderStatus() {
    const lines = [
      `List checked ${stamp(payload.generated_at)} · ` +
        `${payload.preset_label || payload.preset || ""}`,
      `Cinema listings from ${stamp(payload.screenings_scraped_at)}` +
        (payload.mode === "list-only" ? " (re-used)" : ""),
      `${payload.watchlist_count ?? "?"} films on the list · ` +
        `${payload.screenings_count ?? "?"} screenings scanned`,
    ];

    el.status.innerHTML = "";
    for (const line of lines) el.status.append(node("div", null, [line]));

    for (const [name, info] of Object.entries(payload.sources || {})) {
      const ok = info.ok;
      el.status.append(
        node("div", ok ? "ok" : "problem", [
          `${name}: ${ok ? "ok" : "problem"} — ` +
            `${info.cities_ok}/${info.cities_requested} cities, ${info.screenings} screenings`,
        ])
      );
    }

    for (const problem of payload.problems || []) {
      el.status.append(node("div", "problem", [`⚠ ${problem}`]));
    }
  }

  function renderCities() {
    el.cities.innerHTML = "";
    const off = new Set(settings.citiesOff || []);

    for (const city of payload.cities || []) {
      const chip = node("label", "city-chip", [
        node("span", "dot"),
        document.createTextNode(city.label),
        node("span", "min", [`${city.travel_min}m`]),
      ]);
      chip.dataset.on = String(!off.has(city.city));

      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = !off.has(city.city);
      box.addEventListener("change", () => {
        const next = new Set(settings.citiesOff || []);
        if (box.checked) next.delete(city.city);
        else next.add(city.city);
        settings.citiesOff = [...next];
        chip.dataset.on = String(box.checked);
        saveSettings();
        render();
      });
      chip.prepend(box);
      el.cities.append(chip);
    }
  }

  function node(tag, className, children) {
    const n = document.createElement(tag);
    if (className) n.className = className;
    for (const c of children || []) n.append(c);
    return n;
  }

  /* ---------- refresh ---------- */

  function getToken() {
    try {
      return localStorage.getItem(TOKEN_STORE) || "";
    } catch {
      return "";
    }
  }

  function setToken(value) {
    try {
      if (value) localStorage.setItem(TOKEN_STORE, value);
      else localStorage.removeItem(TOKEN_STORE);
    } catch {
      /* ignore */
    }
    syncTokenState();
  }

  function syncTokenState() {
    const has = !!getToken();
    el.tokenState.textContent = has ? "(saved)" : "(not set)";
    el.token.value = "";
    el.token.placeholder = has ? "replace the saved token…" : "github_pat_…";
  }

  // "owner/repo" from the job, or inferred from a github.io URL.
  function repoSlug() {
    if (payload && payload.repo) return payload.repo;
    const m = location.hostname.match(/^([^.]+)\.github\.io$/i);
    if (!m) return "";
    const first = location.pathname.split("/").filter(Boolean)[0];
    return first ? `${m[1]}/${first}` : "";
  }

  function status(text, kind) {
    el.refreshStatus.hidden = !text;
    el.refreshStatus.textContent = text || "";
    el.refreshStatus.className = "refresh-status" + (kind ? ` ${kind}` : "");
  }

  async function currentStamp() {
    const r = await fetch(`data/matches.json?t=${Date.now()}`, { cache: "no-store" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return (await r.json()).generated_at || "";
  }

  async function startRefresh(mode) {
    const token = getToken();
    const repo = repoSlug();

    if (!repo) {
      status(
        "Refresh only works on the published GitHub Pages site, not locally.",
        "problem"
      );
      return;
    }
    if (!token) {
      openSettings();
      el.tokenField.open = true;
      el.token.focus();
      status("Add a GitHub token below to enable refreshing.", "problem");
      return;
    }

    const before = payload.generated_at || "";
    el.refresh.disabled = true;
    el.rescan.disabled = true;
    status(
      mode === "full"
        ? "Starting a full re-scan of every cinema…"
        : "Re-reading your list…",
      "working"
    );

    try {
      const res = await fetch(
        `https://api.github.com/repos/${repo}/actions/workflows/` +
          `${payload.workflow || "weekly.yml"}/dispatches`,
        {
          method: "POST",
          headers: {
            Accept: "application/vnd.github+json",
            Authorization: `Bearer ${token}`,
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ ref: "main", inputs: { mode } }),
        }
      );

      if (res.status === 401) throw new Error("the token was rejected (401)");
      if (res.status === 403) throw new Error("the token lacks Actions write access (403)");
      if (res.status === 404) {
        throw new Error(`workflow or repo not found (404) — checked ${repo}`);
      }
      if (!res.ok && res.status !== 204) {
        throw new Error(`GitHub returned ${res.status}`);
      }
    } catch (err) {
      el.refresh.disabled = false;
      el.rescan.disabled = false;
      status(`Could not start the job: ${err.message}`, "problem");
      return;
    }

    await waitForNewData(before, mode);
  }

  async function waitForNewData(before, mode) {
    const started = Date.now();
    const expect = mode === "full" ? "a few minutes" : "a minute or two";

    while (Date.now() - started < POLL_LIMIT_MS) {
      const mins = Math.floor((Date.now() - started) / 60000);
      const secs = Math.floor(((Date.now() - started) % 60000) / 1000);
      status(
        `Running on GitHub — takes ${expect}. ` +
          `Waiting ${mins}:${String(secs).padStart(2, "0")}…`,
        "working"
      );

      await new Promise((r) => setTimeout(r, POLL_EVERY_MS));

      try {
        const stamp = await currentStamp();
        if (stamp && stamp !== before) {
          status("Updated. Reloading…", "ok");
          location.reload();
          return;
        }
      } catch {
        /* Pages redeploys mid-run; keep waiting. */
      }
    }

    el.refresh.disabled = false;
    el.rescan.disabled = false;
    status(
      "Still running after 10 minutes. Check the Actions tab on GitHub, " +
        "then reload this page.",
      "problem"
    );
  }

  function openSettings() {
    el.settings.hidden = false;
    el.toggle.setAttribute("aria-expanded", "true");
  }

  /* ---------- controls ---------- */

  function syncControls() {
    const travel = settings.maxTravel ?? defaultTravel();
    const days = settings.days ?? payload.days_ahead ?? 14;

    el.travel.max = String(Math.max(90, defaultTravel()));
    el.travel.value = String(travel);
    el.travelOut.textContent = `${travel} min`;

    el.days.value = String(days);
    el.daysOut.textContent = `${days} ${days === 1 ? "day" : "days"}`;

    el.showRecs.checked = settings.showRecs !== false;
  }

  function wire() {
    el.toggle.addEventListener("click", () => {
      const open = el.settings.hidden;
      el.settings.hidden = !open;
      el.toggle.setAttribute("aria-expanded", String(open));
    });

    el.travel.addEventListener("input", () => {
      settings.maxTravel = Number(el.travel.value);
      el.travelOut.textContent = `${el.travel.value} min`;
      saveSettings();
      render();
    });

    el.days.addEventListener("input", () => {
      const d = Number(el.days.value);
      settings.days = d;
      el.daysOut.textContent = `${d} ${d === 1 ? "day" : "days"}`;
      saveSettings();
      render();
    });

    el.showRecs.addEventListener("change", () => {
      settings.showRecs = el.showRecs.checked;
      saveSettings();
      renderRecommendations();
    });

    el.refresh.addEventListener("click", () => startRefresh("quick"));
    el.rescan.addEventListener("click", () => startRefresh("full"));

    el.tokenSave.addEventListener("click", () => {
      const value = el.token.value.trim();
      if (!value) {
        status("Paste a token first.", "problem");
        return;
      }
      setToken(value);
      status("Token saved. Tap Refresh to re-check.", "ok");
    });

    el.tokenClear.addEventListener("click", () => {
      setToken("");
      status("Token forgotten.", "");
    });

    el.reset.addEventListener("click", () => {
      settings = {};
      saveSettings();
      syncControls();
      renderCities();
      render();
    });
  }

  /* ---------- boot ---------- */

  fetch("data/matches.json", { cache: "no-store" })
    .then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    })
    .then((json) => {
      payload = json;
      syncControls();
      syncTokenState();
      renderCities();
      renderWatchlist();
      wire();
      render();
      renderStatus();
    })
    .catch((err) => {
      el.summary.textContent = "Could not load the data";
      el.results.innerHTML = "";
      el.results.append(
        node("div", "empty", [
          node("strong", null, ["No data"]),
          document.createTextNode(
            `data/matches.json could not be read (${err.message}). ` +
              "Run the job once, then reload."
          ),
        ])
      );
    });
})();
