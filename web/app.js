"use strict";
// Accessibility notes (VoiceOver / TalkBack):
// - one film = <h2>, one cinema inside it = <h3>, so the headings rotor jumps film by film;
// - every showtime link has a full spoken label (time, cinema, hall, language, sold out / started);
// - film and cinema names are marked lang="pl" so they're read with a Polish voice;
// - result changes are announced once via a separate polite status, never by re-reading the list;
// - controls are updated in place, so focus never jumps away from what the user just tapped.
const DATA_URL = "movies.json";
const GRACE_MS = 30 * 60 * 1000; // screenings that started less than this ago stay visible (tickets often still sold)
const RELOAD_AFTER_MS = 5 * 60 * 1000; // returning to the app after this long re-fetches the schedule

const $ = (s) => document.querySelector(s);
const state = {
  data: null,
  day: null, // "YYYY-MM-DD"
  query: "",
  hidden: new Set(JSON.parse(localStorage.getItem("hiddenCinemas") || "[]")),
  accessOnly: localStorage.getItem("accessOnly") === "1",
  showPast: localStorage.getItem("showPast") === "1",
  cutoff: 0, // screenings starting before this are "past" (set when the page is loaded / refreshed)
  lang: pickLang(),
  collapsed: new Set(), // days folded in search results
};

function pickLang() {
  const saved = localStorage.getItem("lang");
  if (saved && I18N[saved]) return saved;
  for (const l of navigator.languages || [navigator.language || ""]) {
    const code = l.slice(0, 2).toLowerCase();
    if (I18N[code]) return code;
  }
  return "uk";
}
const T = () => I18N[state.lang];

const pad = (n) => String(n).padStart(2, "0");
const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const longDate = (d) => new Intl.DateTimeFormat(T().locale, { weekday: "long", day: "numeric", month: "long" }).format(d);
const shortDay = (d) => new Intl.DateTimeFormat(T().locale, { weekday: "short" }).format(d).replace(/\.$/, "");
const cap = (s) => s.charAt(0).toLocaleUpperCase() + s.slice(1);
const when = (iso) => new Date(iso).toLocaleString(T().locale, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

function plural(n, forms) {
  const cat = new Intl.PluralRules(T().locale).select(n);
  return `${n} ${forms[cat] ?? forms.other}`;
}
const films = (n) => plural(n, T().films);

let announceTimer;
function announce(text, delay = 600) {
  // Debounced so typing in search doesn't produce a stream of announcements.
  clearTimeout(announceTimer);
  announceTimer = setTimeout(() => {
    const el = $("#announcer");
    el.textContent = "";
    setTimeout(() => (el.textContent = text), 50);
  }, delay);
}

/* ---------- static texts ---------- */

function applyStaticTexts() {
  const t = T();
  document.documentElement.lang = state.lang;
  document.title = t.title;
  $("h1").textContent = t.title;
  $(".skip").textContent = t.skip;
  $("#searchLabel").textContent = t.searchLabel;
  $("#search").placeholder = t.searchPh;
  $("#accessLbl").textContent = t.access;
  $("#accessHint").textContent = t.accessHint;
  $("#pastLbl").textContent = t.past;
  $("#days").setAttribute("aria-label", t.days);
  $("#filterTitle").textContent = t.cinemas;
  $("#selAll").textContent = t.selectAll;
  $("#doneBtn").textContent = t.done;
  $("#langSel").value = state.lang;
  if (!state.data) $("#list").innerHTML = `<p class="empty">${esc(t.loading)}</p>`;
}

/* ---------- data ---------- */

async function load() {
  try {
    const r = await fetch(DATA_URL, { cache: "no-cache" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    state.data = await r.json();
  } catch (e) {
    if (!state.data) $("#list").innerHTML = `<p class="empty" role="alert">${esc(T().loadError(e.message))}</p>`;
    return;
  }
  state.loadedAt = Date.now();
  state.cutoff = state.loadedAt - GRACE_MS;
  for (const m of state.data.movies) for (const s of m.screenings) s.date = new Date(s.start);
  state.cinemas = Object.fromEntries(state.data.cinemas.map((c) => [c.id, c]));
  const today = dayKey(new Date());
  if (!state.day || state.day < today) state.day = today;
  renderAll();
}

function renderAll() {
  renderDays();
  renderCinemaFilter();
  render();
  renderStatus();
}

/* ---------- controls ---------- */

function renderDays() {
  const t = T();
  const today = new Date();
  const days = new Set(state.data.movies.flatMap((m) => m.screenings.map((s) => dayKey(s.date))));
  const nav = $("#days");
  nav.innerHTML = "";
  for (let i = 0; i < 14; i++) {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + i);
    const k = dayKey(d);
    if (i > 0 && !days.has(k)) continue;
    const short = i === 0 ? t.today : i === 1 ? t.tomorrow : `${shortDay(d)} ${d.getDate()}.${pad(d.getMonth() + 1)}`;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    b.dataset.day = k;
    b.textContent = short;
    b.setAttribute("aria-label", i < 2 ? `${short}, ${longDate(d)}` : longDate(d));
    b.setAttribute("aria-pressed", String(k === state.day));
    b.onclick = () => selectDay(k, d);
    nav.append(b);
  }
}

function selectDay(k, d) {
  state.day = k;
  // Update in place: rebuilding the buttons would throw VoiceOver focus to the top.
  for (const b of $("#days").children) b.setAttribute("aria-pressed", String(b.dataset.day === k));
  const n = render();
  announce(`${longDate(d)}: ${n ? films(n) : T().noShows}`, 0);
}

function renderCinemaFilter() {
  const t = T();
  const byCity = {};
  for (const c of state.data.cinemas) (byCity[c.city] ||= []).push(c);
  $("#cinemaList").innerHTML = Object.entries(byCity).map(([city, cs]) =>
    `<fieldset><legend class="city" lang="pl">${esc(city)}</legend>` + cs.map((c) =>
      `<label><input type="checkbox" value="${esc(c.id)}" ${state.hidden.has(c.id) ? "" : "checked"}> <span lang="pl">${esc(c.name)}</span></label>`
    ).join("") + `</fieldset>`).join("");
  const total = state.data.cinemas.length;
  const n = total - state.hidden.size;
  $("#filterCount").textContent = state.hidden.size ? `${n}/${total}` : "";
  $("#filterBtn").setAttribute("aria-label", state.hidden.size ? t.filterSome(n, total) : t.filterAll(total));
}

function saveFilter() {
  const before = [...state.hidden].sort().join();
  state.hidden = new Set([...$("#cinemaList").querySelectorAll("input:not(:checked)")].map((i) => i.value));
  localStorage.setItem("hiddenCinemas", JSON.stringify([...state.hidden]));
  renderCinemaFilter();
  if ([...state.hidden].sort().join() === before) return;
  const n = render();
  announce(n ? T().shown(films(n)) : T().noShowsCinemas);
}

/* ---------- list ---------- */

function langLabel(code) {
  return T().lang[code] || code;
}

function screeningLabel(s, c, now) {
  const t = T();
  const parts = [hhmm(s.date), c.name];
  if (s.hall) parts.push(s.hall);
  if (s.format && s.format !== "2D") parts.push(s.format);
  if (s.lang) parts.push(langLabel(s.lang));
  if (s.note) parts.push(s.note);
  if (s.seats_left === 0) parts.push(t.soldOut);
  else if (s.seats_left && s.seats_left <= 10) parts.push(t.seatsLeft(plural(s.seats_left, t.seats)));
  if (s.date < now) parts.push(t.startedLong);
  return parts.join(", ");
}

/** Kino Dostępne features available in the app on the given day ("YYYY-MM-DD"), or null. */
function accessOn(m, day) {
  const a = m.access;
  if (!a) return null;
  const from = dayKey(new Date(a.from)), to = dayKey(new Date(a.to));
  if (day < from || day > to) return null;
  const f = T().feat;
  return [a.ad && f.ad, a.lektor && f.lektor, a.sdh && f.sdh, a.pjm && f.pjm].filter(Boolean);
}

/** Warning text when Kino Dostępne tags may be outdated, else null. */
function accessWarning() {
  const d = state.data;
  if (!d.access_stale) return null;
  return d.access_updated ? T().accessStale(when(d.access_updated)) : T().accessNone;
}

/** Screenings of a film on one day, after cinema / past filters. */
function showsOn(m, day) {
  return m.screenings.filter((s) => dayKey(s.date) === day && !state.hidden.has(s.cinema_id)
    && (state.showPast || s.date >= state.cutoff));
}

/** Films to show on a day: [{m, shows, access}], sorted by first screening. */
function itemsFor(day, q) {
  const items = [];
  for (const m of state.data.movies) {
    if (q && !norm(`${m.title} ${m.original_title}`).includes(q)) continue;
    const access = accessOn(m, day);
    if (state.accessOnly && !access) continue;
    const shows = showsOn(m, day);
    if (shows.length) items.push({ m, shows, access });
  }
  return items.sort((a, b) => a.shows[0].date - b.shows[0].date);
}

let cardSeq = 0;
/** One film card. `h` is the heading level of the film title (cinema names get h+1). */
function movieCard({ m, shows, access }, h, now) {
  const t = T();
  const byCinema = {};
  for (const s of shows) (byCinema[s.cinema_id] ||= []).push(s);
  const sep = `<span aria-hidden="true"> · </span><span class="sr-only">, </span>`;
  const meta = [
    m.original_title && m.original_title !== m.title ? `<span lang="und">${esc(m.original_title)}</span>` : null,
    m.year ? esc(m.year) : null,
    m.duration ? `${m.duration} ${t.minutes}` : null,
    m.genres?.length ? `<span lang="pl">${esc(m.genres.slice(0, 2).join(", "))}</span>` : null,
  ].filter(Boolean).join(sep);
  const cinemas = Object.entries(byCinema).map(([cid, ss]) => {
    const c = state.cinemas[cid] || { name: cid, city: "" };
    return `<section class="cinema">
      <h${h + 1} class="cinema-name"><span lang="pl">${esc(c.name)}</span> <small lang="pl">${esc(c.city)}</small></h${h + 1}>
      <ul class="times" role="list">${ss.map((s) => {
        const soldOut = s.seats_left === 0;
        const started = s.date < now;
        const gone = s.date < state.cutoff; // only visible with "past screenings" on
        const tag = [soldOut ? t.soldOut : started && !gone ? t.started : null,
          s.format && s.format !== "2D" ? s.format : null, s.lang ? langLabel(s.lang) : null, s.note]
          .filter(Boolean).join(" · ");
        const cls = gone || soldOut ? " past" : started ? " started" : "";
        return `<li><a class="time${cls}" href="${esc(s.url || c.url)}"
          target="_blank" rel="noopener" aria-label="${esc(screeningLabel(s, c, now))}">
          <b>${hhmm(s.date)}</b>${tag ? `<small>${esc(tag)}</small>` : ""}</a></li>`;
      }).join("")}</ul></section>`;
  }).join("");
  const titleId = `t${cardSeq++}`;
  return `<article class="movie" aria-labelledby="${titleId}">
    ${m.poster ? `<img class="poster" loading="lazy" src="${esc(m.poster)}" alt="" onerror="this.outerHTML='<div class=poster></div>'">` : `<div class="poster"></div>`}
    <div><h${h} id="${titleId}" class="movie-title" lang="pl">${esc(m.title)}</h${h}>${meta ? `<p class="meta">${meta}</p>` : ""}
    ${access ? `<p class="access"><span class="access-icon" aria-hidden="true">🎧</span>
      <span><span lang="pl">Kino Dostępne</span>: ${esc(access.join(", "))}</span></p>` : ""}${cinemas}
    ${m.description ? `<details><summary>${esc(t.description)}<span class="sr-only">: <span lang="pl">${esc(m.title)}</span></span></summary>
      <p lang="pl">${esc(m.description)}</p>${m.director ? `<p>${esc(t.director)}: <span lang="pl">${esc(m.director)}</span></p>` : ""}</details>` : ""}
    </div></article>`;
}

/** All days that have any screening, from today on. */
function allDays() {
  const today = dayKey(new Date());
  return [...new Set(state.data.movies.flatMap((m) => m.screenings.map((s) => dayKey(s.date))))]
    .filter((d) => d >= today).sort();
}

/** Renders the list; returns how many films are shown (in search mode: distinct films over all days). */
function render() {
  const t = T();
  const q = norm(state.query);
  const now = new Date();
  cardSeq = 0;
  // While searching, the day picker doesn't apply: results cover every day, grouped.
  $("#days").hidden = !!q;

  const warn = state.accessOnly && accessWarning();
  const banner = warn ? `<p class="warn">${esc(warn)}</p>` : "";

  if (q) {
    const groups = allDays().map((day) => ({ day, items: itemsFor(day, q) })).filter((g) => g.items.length);
    state.lastSearch = { films: new Set(groups.flatMap((g) => g.items.map((i) => i.m.key))).size, days: groups.length };
    if (!groups.length) {
      $("#list").innerHTML = banner + `<p class="empty">${esc(t.notFound)}</p>`;
      return 0;
    }
    $("#list").innerHTML = banner + groups.map(({ day, items }) => {
      const d = new Date(`${day}T12:00:00`);
      const open = !state.collapsed.has(day);
      return `<section class="day-group">
        <h2 class="day-head"><button type="button" class="day-toggle" data-day="${day}"
          aria-expanded="${open}" aria-controls="g-${day}">
          <span class="chev" aria-hidden="true"></span>
          <span>${esc(cap(longDate(d)))}</span><span class="sr-only">, </span> <span class="day-count">${esc(films(items.length))}</span></button></h2>
        <div id="g-${day}" class="day-body"${open ? "" : " hidden"}>${items.map((it) => movieCard(it, 3, now)).join("")}</div>
      </section>`;
    }).join("");
    return state.lastSearch.films;
  }

  const items = itemsFor(state.day, "");
  if (!items.length) {
    $("#list").innerHTML = banner + `<p class="empty">${esc(state.accessOnly ? t.noAccess : t.noShows)}</p>`;
    return 0;
  }
  $("#list").innerHTML = banner + items.map((it) => movieCard(it, 2, now)).join("");
  return items.length;
}

// Collapse / expand a day in search results, in place (focus stays on the button).
$("#list").addEventListener("click", (e) => {
  const btn = e.target.closest(".day-toggle");
  if (!btn) return;
  const day = btn.dataset.day;
  const open = btn.getAttribute("aria-expanded") !== "true";
  btn.setAttribute("aria-expanded", String(open));
  document.getElementById(`g-${day}`).hidden = !open;
  if (open) state.collapsed.delete(day); else state.collapsed.add(day);
});

function renderStatus() {
  const t = T();
  const errs = state.data.errors || [];
  const names = { helios: "Helios", spektrum: "Spektrum", zak: "Klub Żak", kameralne: "Kameralne Cafe", multikino: "Multikino" };
  const cinemaErrs = errs.filter((e) => e.source !== "kinodostepne");
  const warn = accessWarning();
  $("#status").innerHTML = esc(t.updated(when(state.data.updated))) +
    (cinemaErrs.length ? `<br><span class="err">${t.failed(`<span lang="pl">${cinemaErrs.map((e) => esc(names[e.source] || e.source)).join(", ")}</span>`)}</span>` : "") +
    (warn ? `<br><span class="err">${esc(warn)}</span>` : "");
}

/* ---------- events ---------- */

$("#search").addEventListener("input", (e) => {
  state.query = e.target.value;
  if (!state.data) return;
  const n = render();
  if (!state.query) state.collapsed.clear();
  if (state.query) announce(n ? T().foundIn(films(n), plural(state.lastSearch.days, T().daysIn)) : T().notFound);
});

$("#filterBtn").onclick = () => $("#filterDlg").showModal();
$("#filterDlg").addEventListener("close", saveFilter);
$("#selAll").onclick = () => {
  $("#cinemaList").querySelectorAll("input").forEach((i) => (i.checked = true));
  announce(T().allSelected, 0);
};

const accessBtn = $("#accessBtn");
accessBtn.setAttribute("aria-pressed", String(state.accessOnly));
accessBtn.onclick = () => {
  state.accessOnly = !state.accessOnly;
  localStorage.setItem("accessOnly", state.accessOnly ? "1" : "0");
  accessBtn.setAttribute("aria-pressed", String(state.accessOnly));
  if (!state.data) return;
  const t = T();
  const n = render();
  const warn = state.accessOnly && accessWarning();
  announce((state.accessOnly ? (n ? t.accessOnlyAnn(films(n)) : t.noAccess) : t.allFilmsAnn(n)) + (warn ? `. ${warn}` : ""), 0);
};

const pastChk = $("#pastChk");
pastChk.checked = state.showPast;
pastChk.onchange = () => {
  state.showPast = pastChk.checked;
  localStorage.setItem("showPast", state.showPast ? "1" : "0");
  if (!state.data) return;
  const n = render();
  const f = n ? films(n) : T().noShows;
  announce(state.showPast ? T().pastOnAnn(f) : T().pastOffAnn(f));
};

$("#langSel").onchange = (e) => {
  state.lang = e.target.value;
  localStorage.setItem("lang", state.lang);
  applyStaticTexts();
  if (state.data) renderAll(); // the <select> itself is not rebuilt, so focus stays on it
};

// Coming back to the app after a while counts as a refresh: new data, new "past" cutoff.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && state.loadedAt && Date.now() - state.loadedAt > RELOAD_AFTER_MS) load();
});

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
applyStaticTexts();
load();
