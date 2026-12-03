"use strict";
const DATA_URL = "movies.json";
const DAY_NAMES = ["нд", "пн", "вт", "ср", "чт", "пт", "сб"];
const LANG = { DUB: "дубляж", NAP: "субтитри", LEK: "лектор", ORG: "оригінал" };

const $ = (s) => document.querySelector(s);
const state = {
  data: null,
  day: null, // "YYYY-MM-DD"
  query: "",
  hidden: new Set(JSON.parse(localStorage.getItem("hiddenCinemas") || "[]")),
};

const pad = (n) => String(n).padStart(2, "0");
const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

async function load() {
  try {
    const r = await fetch(DATA_URL, { cache: "no-cache" });
    if (!r.ok) throw new Error(r.status);
    state.data = await r.json();
  } catch (e) {
    $("#list").innerHTML = `<p class="empty">Не вдалося завантажити розклад 😕<br><small>${esc(e.message)}</small></p>`;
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
    const label = i === 0 ? "Сьогодні" : i === 1 ? "Завтра" : `${DAY_NAMES[d.getDay()]} ${d.getDate()}.${pad(d.getMonth() + 1)}`;
    const b = document.createElement("button");
    b.className = "chip";
    b.textContent = label;
    b.setAttribute("aria-pressed", k === state.day);
    b.onclick = () => { state.day = k; renderDays(); render(); window.scrollTo(0, 0); };
    nav.append(b);
  }
}

function renderCinemaFilter() {
  const byCity = {};
  for (const c of state.data.cinemas) (byCity[c.city] ||= []).push(c);
  $("#cinemaList").innerHTML = Object.entries(byCity).map(([city, cs]) =>
    `<div class="city">${esc(city)}</div>` + cs.map((c) =>
      `<label><input type="checkbox" value="${esc(c.id)}" ${state.hidden.has(c.id) ? "" : "checked"}> ${esc(c.name)}</label>`
    ).join("")).join("");
  const n = state.data.cinemas.length - state.hidden.size;
  $("#filterCount").textContent = state.hidden.size ? `${n}/${state.data.cinemas.length}` : "";
}

function saveFilter() {
  state.hidden = new Set([...$("#cinemaList").querySelectorAll("input:not(:checked)")].map((i) => i.value));
  localStorage.setItem("hiddenCinemas", JSON.stringify([...state.hidden]));
  renderCinemaFilter();
  render();
}

function render() {
  const q = norm(state.query);
  const now = new Date();
  const items = [];
  for (const m of state.data.movies) {
    if (q && !norm(`${m.title} ${m.original_title}`).includes(q)) continue;
    const shows = m.screenings.filter((s) => dayKey(s.date) === state.day && !state.hidden.has(s.cinema_id));
    if (shows.length) items.push({ m, shows });
  }
  items.sort((a, b) => a.shows[0].date - b.shows[0].date);

  if (!items.length) {
    $("#list").innerHTML = `<p class="empty">${q ? "Нічого не знайдено" : "Цього дня сеансів немає"}</p>`;
    return;
  }
  $("#list").innerHTML = items.map(({ m, shows }) => {
    const byCinema = {};
    for (const s of shows) (byCinema[s.cinema_id] ||= []).push(s);
    const meta = [m.original_title && m.original_title !== m.title ? m.original_title : null, m.year,
      m.duration ? `${m.duration} хв` : null, m.genres?.slice(0, 2).join(", ")].filter(Boolean).join(" · ");
    const cinemas = Object.entries(byCinema).map(([cid, ss]) => {
      const c = state.cinemas[cid] || { name: cid, city: "" };
      return `<div class="cinema"><div class="cinema-name">${esc(c.name)} <small>${esc(c.city)}</small></div>
        <div class="times">${ss.map((s) => {
          const soldOut = s.seats_left === 0;
          const tag = [soldOut ? "немає квитків" : null, s.format && s.format !== "2D" ? s.format : null,
            LANG[s.lang] || s.lang, s.note].filter(Boolean).join(" · ");
          return `<a class="time${s.date < now || soldOut ? " past" : ""}" href="${esc(s.url || c.url)}" target="_blank" rel="noopener"
            title="${esc(s.hall || "")}"><b>${hhmm(s.date)}</b>${tag ? `<small>${esc(tag)}</small>` : ""}</a>`;
        }).join("")}</div></div>`;
    }).join("");
    return `<article class="movie">
      ${m.poster ? `<img class="poster" loading="lazy" src="${esc(m.poster)}" alt="" onerror="this.outerHTML='<div class=poster></div>'">` : `<div class="poster"></div>`}
      <div><h3>${esc(m.title)}</h3><div class="meta">${esc(meta)}</div>${cinemas}
      ${m.description ? `<details><summary>Опис</summary>${esc(m.description)}${m.director ? `<p>Реж.: ${esc(m.director)}</p>` : ""}</details>` : ""}
      </div></article>`;
  }).join("");
}

function renderStatus() {
  const u = new Date(state.data.updated);
  const errs = state.data.errors || [];
  $("#status").innerHTML = `Оновлено ${u.toLocaleString("uk-UA", { dateStyle: "short", timeStyle: "short" })}` +
    (errs.length ? `<br><span class="err">Не вдалося оновити: ${errs.map((e) => esc(e.source)).join(", ")}</span>` : "");
}

$("#search").addEventListener("input", (e) => { state.query = e.target.value; render(); });
$("#filterBtn").onclick = () => $("#filterDlg").showModal();
$("#filterDlg").addEventListener("close", saveFilter);
$("#selAll").onclick = () => $("#cinemaList").querySelectorAll("input").forEach((i) => (i.checked = true));

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
load();
