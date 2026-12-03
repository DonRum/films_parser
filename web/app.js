"use strict";
// Accessibility notes (VoiceOver / TalkBack):
// - one film = <h2>, one cinema inside it = <h3>, so the headings rotor jumps film by film;
// - every showtime link has a full spoken label (time, cinema, hall, language, sold out / past);
// - film and cinema names are marked lang="pl" so they're read with a Polish voice;
// - result changes are announced once via a separate polite status, never by re-reading the list;
// - controls are updated in place, so focus never jumps away from what the user just tapped.
const DATA_URL = "movies.json";
const DAY_SHORT = ["нд", "пн", "вт", "ср", "чт", "пт", "сб"];
const DAY_LONG = ["неділя", "понеділок", "вівторок", "середа", "четвер", "пʼятниця", "субота"];
const MONTH_GEN = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня",
  "вересня", "жовтня", "листопада", "грудня"];
const LANG = { DUB: "дубляж", NAP: "субтитри", LEK: "лектор", ORG: "оригінал" };

const $ = (s) => document.querySelector(s);
const state = {
  data: null,
  day: null, // "YYYY-MM-DD"
  query: "",
  hidden: new Set(JSON.parse(localStorage.getItem("hiddenCinemas") || "[]")),
  accessOnly: localStorage.getItem("accessOnly") === "1",
};

const pad = (n) => String(n).padStart(2, "0");
const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const longDate = (d) => `${DAY_LONG[d.getDay()]}, ${d.getDate()} ${MONTH_GEN[d.getMonth()]}`;

function plural(n, one, few, many) {
  const m10 = n % 10, m100 = n % 100;
  const w = m10 === 1 && m100 !== 11 ? one : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? few : many;
  return `${n} ${w}`;
}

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

async function load() {
  try {
    const r = await fetch(DATA_URL, { cache: "no-cache" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    state.data = await r.json();
  } catch (e) {
    $("#list").innerHTML = `<p class="empty" role="alert">Не вдалося завантажити розклад. ${esc(e.message)}</p>`;
    return;
  }
  for (const m of state.data.movies) for (const s of m.screenings) s.date = new Date(s.start);
  state.cinemas = Object.fromEntries(state.data.cinemas.map((c) => [c.id, c]));
  state.day = dayKey(new Date());
  renderDays();
  renderCinemaFilter();
  render();
  renderStatus();
}

function renderDays() {
  const today = new Date();
  const days = new Set(state.data.movies.flatMap((m) => m.screenings.map((s) => dayKey(s.date))));
  const nav = $("#days");
  nav.innerHTML = "";
  for (let i = 0; i < 14; i++) {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + i);
    const k = dayKey(d);
    if (i > 0 && !days.has(k)) continue;
    const short = i === 0 ? "Сьогодні" : i === 1 ? "Завтра" : `${DAY_SHORT[d.getDay()]} ${d.getDate()}.${pad(d.getMonth() + 1)}`;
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
  announce(`${longDate(d)}: ${n ? plural(n, "фільм", "фільми", "фільмів") : "сеансів немає"}`, 0);
}

function renderCinemaFilter() {
  const byCity = {};
  for (const c of state.data.cinemas) (byCity[c.city] ||= []).push(c);
  $("#cinemaList").innerHTML = Object.entries(byCity).map(([city, cs]) =>
    `<fieldset><legend class="city">${esc(city)}</legend>` + cs.map((c) =>
      `<label><input type="checkbox" value="${esc(c.id)}" ${state.hidden.has(c.id) ? "" : "checked"}> <span lang="pl">${esc(c.name)}</span></label>`
    ).join("") + `</fieldset>`).join("");
  const total = state.data.cinemas.length;
  const n = total - state.hidden.size;
  $("#filterCount").textContent = state.hidden.size ? `${n}/${total}` : "";
  $("#filterBtn").setAttribute("aria-label", state.hidden.size
    ? `Кінотеатри: вибрано ${n} з ${total}` : `Кінотеатри: усі ${total}`);
}

function saveFilter() {
  const before = [...state.hidden].sort().join();
  state.hidden = new Set([...$("#cinemaList").querySelectorAll("input:not(:checked)")].map((i) => i.value));
  localStorage.setItem("hiddenCinemas", JSON.stringify([...state.hidden]));
  renderCinemaFilter();
  if ([...state.hidden].sort().join() === before) return;
  const n = render();
  announce(n ? `Показано ${plural(n, "фільм", "фільми", "фільмів")}` : "За цими кінотеатрами сеансів немає");
}

function screeningLabel(s, c, now) {
  const parts = [hhmm(s.date), c.name];
  if (s.hall) parts.push(s.hall);
  if (s.format && s.format !== "2D") parts.push(s.format);
  if (LANG[s.lang] || s.lang) parts.push(LANG[s.lang] || s.lang);
  if (s.note) parts.push(s.note);
  if (s.seats_left === 0) parts.push("квитків немає");
  else if (s.seats_left && s.seats_left <= 10) parts.push(`лишилось ${plural(s.seats_left, "місце", "місця", "місць")}`);
  if (s.date < now) parts.push("сеанс уже почався");
  return parts.join(", ");
}

/** Renders the list and returns how many films are shown. */
/** Kino Dostępne features available in the app on the given day ("YYYY-MM-DD"), or null. */
function accessOn(m, day) {
  const a = m.access;
  if (!a) return null;
  const from = dayKey(new Date(a.from)), to = dayKey(new Date(a.to));
  if (day < from || day > to) return null;
  return [a.ad && "аудіодескрипція", a.lektor && "лектор", a.sdh && "субтитри для глухих",
    a.pjm && "жестова мова"].filter(Boolean);
}

/** Warning text when Kino Dostępne tags may be outdated, else null. */
function accessWarning() {
  const d = state.data;
  if (!d.access_stale) return null;
  if (!d.access_updated) return "Дані Kino Dostępne зараз недоступні, тому мітки доступності не показано.";
  const when = new Date(d.access_updated).toLocaleString("uk-UA", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  return `Не вдалося оновити дані Kino Dostępne. Мітки доступності станом на ${when}, можуть бути неактуальні.`;
}

function render() {
  const q = norm(state.query);
  const now = new Date();
  const items = [];
  for (const m of state.data.movies) {
    if (q && !norm(`${m.title} ${m.original_title}`).includes(q)) continue;
    const shows = m.screenings.filter((s) => dayKey(s.date) === state.day && !state.hidden.has(s.cinema_id));
    const access = accessOn(m, state.day);
    if (state.accessOnly && !access) continue;
    if (shows.length) items.push({ m, shows, access });
  }
  items.sort((a, b) => a.shows[0].date - b.shows[0].date);

  const warn = state.accessOnly && accessWarning();
  const banner = warn ? `<p class="warn">${esc(warn)}</p>` : "";
  if (!items.length) {
    $("#list").innerHTML = banner + `<p class="empty">${q ? "Нічого не знайдено"
      : state.accessOnly ? "Цього дня немає сеансів з доступністю" : "Цього дня сеансів немає"}</p>`;
    return 0;
  }
  const sep = `<span aria-hidden="true"> · </span><span class="sr-only">, </span>`;
  $("#list").innerHTML = banner + items.map(({ m, shows, access }, idx) => {
    const byCinema = {};
    for (const s of shows) (byCinema[s.cinema_id] ||= []).push(s);
    const meta = [
      m.original_title && m.original_title !== m.title ? `<span lang="und">${esc(m.original_title)}</span>` : null,
      m.year ? esc(m.year) : null,
      m.duration ? `${m.duration} хв` : null,
      m.genres?.length ? `<span lang="pl">${esc(m.genres.slice(0, 2).join(", "))}</span>` : null,
    ].filter(Boolean).join(sep);
    const cinemas = Object.entries(byCinema).map(([cid, ss]) => {
      const c = state.cinemas[cid] || { name: cid, city: "" };
      return `<section class="cinema">
        <h3 class="cinema-name"><span lang="pl">${esc(c.name)}</span> <small>${esc(c.city)}</small></h3>
        <ul class="times" role="list">${ss.map((s) => {
          const soldOut = s.seats_left === 0;
          const tag = [soldOut ? "немає квитків" : null, s.format && s.format !== "2D" ? s.format : null,
            LANG[s.lang] || s.lang, s.note].filter(Boolean).join(" · ");
          return `<li><a class="time${s.date < now || soldOut ? " past" : ""}" href="${esc(s.url || c.url)}"
            target="_blank" rel="noopener" aria-label="${esc(screeningLabel(s, c, now))}">
            <b>${hhmm(s.date)}</b>${tag ? `<small>${esc(tag)}</small>` : ""}</a></li>`;
        }).join("")}</ul></section>`;
    }).join("");
    const titleId = `t${idx}`;
    return `<article class="movie" aria-labelledby="${titleId}">
      ${m.poster ? `<img class="poster" loading="lazy" src="${esc(m.poster)}" alt="" onerror="this.outerHTML='<div class=poster></div>'">` : `<div class="poster"></div>`}
      <div><h2 id="${titleId}" lang="pl">${esc(m.title)}</h2>${meta ? `<p class="meta">${meta}</p>` : ""}
      ${access ? `<p class="access"><span class="access-icon" aria-hidden="true">🎧</span>
        <span><span lang="pl">Kino Dostępne</span>: ${esc(access.join(", "))}</span></p>` : ""}${cinemas}
      ${m.description ? `<details><summary>Опис<span class="sr-only">: <span lang="pl">${esc(m.title)}</span></span></summary>
        <p lang="pl">${esc(m.description)}</p>${m.director ? `<p>Режисер: <span lang="pl">${esc(m.director)}</span></p>` : ""}</details>` : ""}
      </div></article>`;
  }).join("");
  return items.length;
}

function renderStatus() {
  const u = new Date(state.data.updated);
  const errs = state.data.errors || [];
  const names = { helios: "Helios", spektrum: "Spektrum", zak: "Klub Żak", kameralne: "Kameralne Cafe", multikino: "Multikino", kinodostepne: "Kino Dostępne" };
  const cinemaErrs = errs.filter((e) => e.source !== "kinodostepne");
  const warn = accessWarning();
  $("#status").innerHTML = `Розклад оновлено ${u.toLocaleString("uk-UA", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}` +
    (cinemaErrs.length ? `<br><span class="err">Не вдалося оновити: <span lang="pl">${cinemaErrs.map((e) => esc(names[e.source] || e.source)).join(", ")}</span>. Показано попередні дані.</span>` : "") +
    (warn ? `<br><span class="err">${esc(warn)}</span>` : "");
}

$("#search").addEventListener("input", (e) => {
  state.query = e.target.value;
  const n = render();
  if (state.query) announce(n ? `Знайдено ${plural(n, "фільм", "фільми", "фільмів")}` : "Нічого не знайдено");
});
$("#filterBtn").onclick = () => $("#filterDlg").showModal();
const accessBtn = $("#accessBtn");
accessBtn.setAttribute("aria-pressed", String(state.accessOnly));
accessBtn.onclick = () => {
  state.accessOnly = !state.accessOnly;
  localStorage.setItem("accessOnly", state.accessOnly ? "1" : "0");
  accessBtn.setAttribute("aria-pressed", String(state.accessOnly));
  if (!state.data) return;
  const n = render();
  announce((state.accessOnly
    ? (n ? `Лише з доступністю: ${plural(n, "фільм", "фільми", "фільмів")}` : "Цього дня немає сеансів з доступністю")
    : `Показано всі фільми: ${n}`) + (state.accessOnly && accessWarning() ? `. ${accessWarning()}` : ""), 0);
};
$("#filterDlg").addEventListener("close", saveFilter);
$("#selAll").onclick = () => {
  $("#cinemaList").querySelectorAll("input").forEach((i) => (i.checked = true));
  announce("Вибрано всі кінотеатри", 0);
};

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
load();
