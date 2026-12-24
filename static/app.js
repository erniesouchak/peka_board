// app.js – PEKA Board frontend (dashboard a'la HA: tablice + moduły)

// Auto-reload raz po starcie żeby CSS cursor:none zadziałał przez Wayland
if (!sessionStorage.getItem('reloaded')) {
  sessionStorage.setItem('reloaded', '1');
  setTimeout(() => location.reload(), 10000);
}

// ── Utils ─────────────────────────────────────────────────────────────────────
function esc(str) {
  return String(str ?? "")
    .replace(/&/g,"&amp;").replace(/</g,"&lt;")
    .replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function addHeader(tile, icon, title) {
  const h = document.createElement("div");
  h.className = "tile-header";
  h.innerHTML = `<i class="fa-solid ${icon}"></i> <span class="hdr-title">${esc(title)}</span>`;
  tile.appendChild(h);
}

// Prawa strona nagłówka kafelka (.hdr-end): znacznik nieaktualnych danych i licznik "+N".
// Elementy powstają tylko wtedy, gdy są potrzebne — pusty kontener nie dokłada odstępu (gap).
function tileHeader(tile) {
  return tile.querySelector(":scope > .tile-header, :scope > .bollard-header");
}

function setHdrItem(tile, cls, html, title) {
  const head = tileHeader(tile);
  if (!head) return;
  let end = head.querySelector(":scope > .hdr-end");
  let it = end && end.querySelector(":scope > ." + cls);
  if (html == null) {
    if (it) it.remove();
    if (end && !end.firstElementChild) end.remove();
    return;
  }
  if (!end) {
    end = document.createElement("span");
    end.className = "hdr-end";
    head.appendChild(end);
  }
  if (!it) {
    it = document.createElement("span");
    it.className = cls;
    if (cls === "data-stale") end.prepend(it); else end.appendChild(it);
  }
  if (it.innerHTML !== html) it.innerHTML = html;
  if (title) it.title = title;
}

function addBody(tile, cls) {
  const b = document.createElement("div");
  b.className = "tile-content" + (cls ? " " + cls : "");
  tile.appendChild(b);
  return b;
}

// ── Dopasowanie list do wysokości kafelka ──────────────────────────────────────
// Listy renderują się w całości, po czym pomiar (po układzie, przed malowaniem — z rAF
// albo z ResizeObservera) ukrywa końcowe pozycje, które nie mieszczą się w treści kafelka:
// na kiosku nie ma przewijania, a na wpół widoczny wiersz wygląda jak błąd. Znaczniki w HTML:
//   data-fu="k"  element należy do pozycji k (pozycja może mieć kilka elementów, np. wiersz
//                drużyny + wiersze meczów — nigdy ich nie rozdzielamy),
//   data-fg="g"  pozycja należy do grupy g,
//   data-fh="g"  element-nagłówek grupy g (znika razem z jej ostatnią pozycją).
// Liczba ukrytych pozycji trafia do nagłówka kafelka jako "+N". Na telefonie (strona
// przewija się normalnie) nic nie jest ukrywane.
const MOBILE_MQ = window.matchMedia("(max-width: 768px)");
const fitQueue = new Set();
let fitRaf = 0;
const fitRO = new ResizeObserver(entries => entries.forEach(e => fitBody(e.target)));

// opts.rows: tryb odjazdów — wiersze rozciągają się na całą wysokość, więc liczy się
// minimalna czytelna wysokość wiersza (min-height z CSS), nie pozycja dolnej krawędzi.
function fitObserve(body, opts) {
  body._fit = opts || {};
  fitRO.observe(body);
}

function scheduleFit(body) {
  fitQueue.add(body);
  if (fitRaf) return;
  fitRaf = requestAnimationFrame(() => {
    fitRaf = 0;
    const q = [...fitQueue];
    fitQueue.clear();
    q.forEach(fitBody);
  });
}

function fitBody(body) {
  if (!body._fit || !body.isConnected) return;
  const tile = body.closest(".tile");
  body.querySelectorAll(".fit-hide, .fit-last").forEach(e => e.classList.remove("fit-hide", "fit-last"));

  const byId = new Map();
  for (const e of body.querySelectorAll("[data-fu]")) {
    let u = byId.get(e.dataset.fu);
    if (!u) byId.set(e.dataset.fu, u = { els: [], group: e.dataset.fg });
    u.els.push(e);
  }
  const units = [...byId.values()];
  let keep = units.length;

  if (units.length && !MOBILE_MQ.matches && body.clientHeight > 0) {
    if (body._fit.rows) {
      const wrap = body.querySelector(".dep-body");
      const min  = parseFloat(getComputedStyle(units[0].els[0]).minHeight) || 0;
      if (wrap && min > 0) keep = Math.min(keep, Math.floor((wrap.getBoundingClientRect().height + 0.5) / min));
    } else {
      // Granica = dolna krawędź treści kafelka (dolny padding może zostać zajęty — tak jak dotąd)
      const limit = body.getBoundingClientRect().bottom + 0.5;
      keep = 0;
      while (keep < units.length &&
             Math.max(...units[keep].els.map(e => e.getBoundingClientRect().bottom)) <= limit) keep++;
    }
  }

  const shownGroups = new Set();
  units.forEach((u, i) => {
    if (i < keep) { shownGroups.add(u.group); return; }
    u.els.forEach(e => e.classList.add("fit-hide"));
  });
  body.querySelectorAll("[data-fh]").forEach(h => {
    if (!shownGroups.has(h.dataset.fh)) h.classList.add("fit-hide");
  });
  if (keep > 0) units[keep - 1].els.at(-1).classList.add("fit-last");
  const dropped = units.length - keep;
  if (tile) setHdrItem(tile, "fit-count", dropped > 0 ? "+" + dropped : null, `Jeszcze ${dropped} poz. poza kafelkiem`);
}

function fitAll() {
  document.querySelectorAll(".board-root .tile-content").forEach(fitBody);
}
MOBILE_MQ.addEventListener("change", fitAll);
if (document.fonts) document.fonts.addEventListener("loadingdone", fitAll);

// ── Nieaktualne dane ───────────────────────────────────────────────────────────
// Znacznik "dane z 12:26" w nagłówku kafelka, gdy (a) serwer w /api/status uznał dane
// typu za stare (data_age[typ].stale) albo (b) własne odpytywanie przez tablicę zawodzi
// (endpoint widgetu lub sam /api/status) od ≥ STALE_NET_MS — wtedy czas = ostatni udany render.
const STALE_NET_MS = 3 * 60 * 1000;
const DATA_TYPES   = ["weather", "calendar", "sports", "waste", "transit"];
let dataAge        = {};   // z /api/status: { typ: {ts, stale} }
let statusFailSince = 0;   // od kiedy /api/status jest nieosiągalny (0 = osiągalny)

function noteOk(body)   { body._okAt = Date.now(); body._failSince = 0; refreshStale(); }
function noteFail(body) { if (!body._failSince) body._failSince = Date.now(); refreshStale(); }

function fmtDataTime(ms) {
  const d = new Date(ms), n = new Date();
  const p = x => String(x).padStart(2, "0");
  const hm = `${p(d.getHours())}:${p(d.getMinutes())}`;
  return d.toDateString() === n.toDateString() ? hm : `${d.getDate()}.${p(d.getMonth() + 1)} ${hm}`;
}

function refreshStale() {
  const now = Date.now();
  document.querySelectorAll(".board-root > .tile").forEach(tile => {
    const type = tile.dataset.type;
    if (!DATA_TYPES.includes(type)) return;
    const body = tile.querySelector(":scope > .tile-content");
    const age  = dataAge[type];
    let stale = false, since = Infinity;
    if (age && age.stale) {
      stale = true;
      if (age.ts) since = Math.min(since, age.ts * 1000);
    }
    const netDown = (body && body._failSince && now - body._failSince >= STALE_NET_MS) ||
                    (statusFailSince && now - statusFailSince >= STALE_NET_MS);
    if (netDown && body && body._okAt) {
      stale = true;
      since = Math.min(since, body._okAt);
    }
    const text = since === Infinity ? "dane nieaktualne" : "dane z " + fmtDataTime(since);
    setHdrItem(tile, "data-stale",
      stale ? `<i class="fa-solid fa-clock"></i> ${esc(text)}` : null,
      "Dane mogą być nieaktualne");
  });
}

// ═══════════════════════════════════════════════════════════════════════════════
// MODUŁY — każdy renderuje w przekazanym kontenerze (kafelku), zwraca {timers:[]}
// ═══════════════════════════════════════════════════════════════════════════════

// ── Zegar ──────────────────────────────────────────────────────────────────────
const DAYS_PL   = ["niedziela","poniedziałek","wtorek","środa","czwartek","piątek","sobota"];
const MONTHS_PL = ["stycznia","lutego","marca","kwietnia","maja","czerwca",
                   "lipca","sierpnia","września","października","listopada","grudnia"];

function tickClock(el) {
  const now = new Date();
  const h = String(now.getHours()).padStart(2,"0");
  const m = String(now.getMinutes()).padStart(2,"0");
  const s = String(now.getSeconds()).padStart(2,"0");
  const t = el.querySelector(".clock-time");
  const d = el.querySelector(".clock-date");
  if (t) t.textContent = `${h}:${m}:${s}`;
  if (d) d.textContent = `${DAYS_PL[now.getDay()]}, ${now.getDate()} ${MONTHS_PL[now.getMonth()]} ${now.getFullYear()}`;
}

// ── Pogoda ─────────────────────────────────────────────────────────────────────
async function fetchWeather(el) {
  try {
    const r = await fetch("/api/weather");
    if (!r.ok) throw new Error("HTTP " + r.status);
    renderWeather(el, await r.json());
    el.dataset.loaded = "1";
  } catch(e) {
    fetchFailed(el, fetchWeather, false);  // bez placeholdera — nie niszczymy szkieletu kafelka
  }
}

function renderWeather(el, data) {
  const c = data.current;
  if (!c) return;
  const icon = el.querySelector(".w-icon");
  if (icon) { icon.src = `/static/weather-icons/${c.icon}.svg`; icon.alt = c.description; }
  const temp = el.querySelector(".w-temp");
  if (temp) temp.textContent = `${c.temp}°C`;

  const det = el.querySelector(".w-details");
  if (det) det.innerHTML = `
    ${esc(c.description)}<br>
    Odczuwalna ${c.feels_like}°C &nbsp;·&nbsp; Wilgotność ${c.humidity}%<br>
    Wiatr ${c.wind_speed} m/s ${esc(c.wind_dir)}
    ${c.precip > 0 ? `&nbsp;·&nbsp; Opady ${c.precip} mm` : ""}`;

  const fcEl = el.querySelector(".weather-forecast");
  if (fcEl) fcEl.innerHTML = (data.forecast || []).map((d, i) => `
    <div class="forecast-day" data-fu="d${i}" data-fg="d">
      <span class="forecast-day-name">${esc(d.day)}</span>
      <span class="forecast-desc">${esc(d.description)}</span>
      <img src="/static/weather-icons/${esc(d.icon)}.svg" class="forecast-icon-svg" alt="${esc(d.description)}">
      <span class="forecast-temps"><span class="t-max">${d.t_max}°</span><span class="t-min"> / ${d.t_min}°</span></span>
    </div>`).join("");

  const hrEl = el.querySelector(".weather-hourly");
  if (hrEl) hrEl.innerHTML = (data.hourly || []).map((h, i) => `
    <div class="forecast-day" data-fu="h${i}" data-fg="h">
      <span class="forecast-day-name hourly-label">${esc(h.label)}</span>
      <span class="forecast-desc">${esc(h.description)}</span>
      <img src="/static/weather-icons/${esc(h.icon)}.svg" class="forecast-icon-svg" alt="${esc(h.description)}">
      <span class="forecast-temps"><span class="t-max">${h.temp}°</span></span>
    </div>`).join("");
  scheduleFit(el);
  noteOk(el);
}

// ── Kalendarz ──────────────────────────────────────────────────────────────────
// Błąd pobrania: zostaw poprawnie wyrenderowane dane, a ponowną próbę zrób po 60 s
// (najwyżej jedna oczekująca próba na element).
function fetchFailed(el, retryFn, placeholder = true) {
  noteFail(el);
  if (placeholder && el.dataset.loaded !== "1") {
    el.innerHTML = "<div class='cal-placeholder'>Błąd ładowania</div>";
  }
  if (el._retryTimer) return;
  el._retryTimer = setTimeout(() => {
    el._retryTimer = null;
    if (el.isConnected) retryFn(el);
  }, 60000);
}

async function fetchCalendar(el) {
  try {
    const r = await fetch("/api/calendar");
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = await r.json();
    if (!Array.isArray(data)) throw new Error("zła odpowiedź");
    renderCalendar(el, data);
    el.dataset.loaded = "1";
    noteOk(el);
  } catch(e) {
    fetchFailed(el, fetchCalendar);
  }
}

function renderCalendar(el, events) {
  if (!events || !events.length) {
    el.innerHTML = "<div class='cal-placeholder'>Brak nadchodzących wydarzeń</div>";
    scheduleFit(el);
    return;
  }
  el.innerHTML = events.map((ev, i) => {
    const isToday    = ev.days_until === 0;
    const isTomorrow = ev.days_until === 1;
    const isSoon     = ev.days_until >= 2 && ev.days_until <= 3;
    const labelClass = ev.is_holiday ? "holiday"
                     : isToday    ? "today"
                     : isTomorrow ? "tomorrow"
                     : isSoon     ? "soon" : "";
    const time = ev.all_day ? "" : `<span class="cal-time">${esc(ev.start_time)}</span>`;
    return `
      <div class="cal-event ${isToday ? 'cal-today' : ''}" data-fu="${i}">
        <div class="cal-date-label ${labelClass}">${esc(ev.date_label)}</div>
        <div class="cal-event-main">${time}<span class="cal-summary">${esc(ev.summary)}</span></div>
      </div>`;
  }).join("");
  scheduleFit(el);
}

// ── Wywóz odpadów ──────────────────────────────────────────────────────────────
async function fetchWaste(el) {
  try {
    const r = await fetch("/api/waste");
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = await r.json();
    if (!Array.isArray(data)) throw new Error("zła odpowiedź");
    renderWaste(el, data);
    el.dataset.loaded = "1";
    noteOk(el);
  } catch(e) {
    fetchFailed(el, fetchWaste);
  }
}

function renderWaste(el, data) {
  if (!data || !data.length) {
    el.innerHTML = "<div class='waste-ok'>✓ Brak wywozu w najbliższych dniach</div>";
    scheduleFit(el);
    return;
  }
  el.innerHTML = data.map((day, i) => `
    <div class="waste-day" data-fu="${i}">
      <span class="waste-day-label ${day.days_until === 0 ? 'today' : day.days_until === 1 ? 'tomorrow' : ''}">${esc(day.date_label)}</span>
      <span class="waste-icons">
        ${day.items.map(item =>
          `<span class="waste-item" title="${esc(item.label)}">
            <i class="fa-solid ${esc(item.icon)} waste-ico waste-ico--${esc(item.kind || "inne")}"></i><span class="waste-item-label">${esc(item.label)}</span>
          </span>`).join("")}
      </span>
    </div>`).join("");
  scheduleFit(el);
}

// ── Zdjęcia ────────────────────────────────────────────────────────────────────
// Następne zdjęcie ładuje się poza ekranem i pokazuje dopiero po pełnym pobraniu i
// zdekodowaniu (decode()), potem płynnie przenika nad poprzednim (cross-fade). Błąd ładowania
// zostawia bieżące zdjęcie — kolejna próba dopiero w następnym cyklu (jeśli nie ma jeszcze
// żadnego zdjęcia: jedna ponowna próba po 60 s).
const PHOTO_LOAD_TIMEOUT_MS = 30000;

function preloadImage(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.className = "photo-img";
    img.alt = "Zdjęcie";
    img.decoding = "async";
    const timer = setTimeout(() => { img.removeAttribute("src"); reject(new Error("timeout")); }, PHOTO_LOAD_TIMEOUT_MS);
    const ok   = () => { clearTimeout(timer); resolve(img); };
    const fail = (e) => { clearTimeout(timer); reject(e || new Error("błąd obrazu")); };
    img.src = url;
    if (img.decode) img.decode().then(ok, fail);
    else { img.onload = ok; img.onerror = fail; }
  });
}

function swapPhoto(el, img) {
  const imgs = [...el.querySelectorAll("img.photo-img")];
  imgs.slice(0, -1).forEach(n => n.remove());   // najwyżej dwa <img> naraz (stary + nowy)
  const prev = [...el.children];                // poprzednie zdjęcie i/lub placeholder
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.replaceChildren(img);
    return;
  }
  img.classList.add("photo-enter");
  el.appendChild(img);
  void img.offsetWidth;                         // stan początkowy (opacity 0) musi trafić do przejścia
  img.classList.remove("photo-enter");
  const finish = () => prev.forEach(n => n.remove());
  img.addEventListener("transitionend", finish, { once: true });
  setTimeout(finish, 1000);                     // zapas, gdy przejście nie wystartuje (karta w tle)
}

async function fetchPhoto(el) {
  const seq = el._photoSeq = (el._photoSeq || 0) + 1;
  try {
    const r = await fetch("/api/photo/random");
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = await r.json();
    if (!data.proxy_url) return;
    const img = await preloadImage(data.proxy_url);
    if (!el.isConnected || seq !== el._photoSeq) return;  // wyprzedzone nowszym wywołaniem
    swapPhoto(el, img);
  } catch(e) {
    if (!el.querySelector("img.photo-img") && !el._photoRetry) {
      el._photoRetry = setTimeout(() => {
        el._photoRetry = null;
        if (el.isConnected) fetchPhoto(el);
      }, 60000);
    }
  }
}

// ── Sport ──────────────────────────────────────────────────────────────────────
async function fetchSports(el) {
  try {
    const [r1, r2] = await Promise.all([fetch("/api/sports"), fetch("/api/sports/scores")]);
    if (!r1.ok) throw new Error("HTTP " + r1.status);
    renderSports(el, await r1.json(), r2.ok ? await r2.json() : {});
    el.dataset.loaded = "1";
    noteOk(el);
  } catch(e) {
    fetchFailed(el, fetchSports);
  }
}

// Pozycja (data-fu) = wiersz drużyny razem z jej wierszami meczów; grupa (data-fg/fh) = liga.
function renderSports(el, data, scores) {
  if (data.disabled) {
    el.innerHTML = "<div class='cal-placeholder'>Widget sportu wyłączony w ustawieniach</div>";
    scheduleFit(el);
    return;
  }
  let html = "", u = 0, g = 0;
  const league = (label) => { g++; html += `<div class="sport-league" data-fh="${g}">${label}</div>`; };
  const attrs  = () => `data-fu="${u}" data-fg="${g}"`;
  if (data.soccer && data.soccer.length > 0) {
    for (const s of data.soccer) {
      league(esc(s.league));
      u++;
      const rekord = s.not_found
        ? "nie znaleziono w tabeli"
        : `${s.rank}. · ${s.wins}-${s.draws}-${s.losses} · ${s.points} pkt`;
      html += `<div class="sport-row-simple" ${attrs()}>
          <span class="sport-team sport-highlight">${esc(s.team)}</span>
          <span class="sport-record">${esc(rekord)}</span>
        </div>`;
      if (s.league_key && scores[s.league_key]) html += renderGameRow(scores[s.league_key], attrs());
    }
  }
  for (const [key, label, teams, division] of [["nfl", "NFL", data.nfl, data.nfl_division],
                                               ["mlb", "MLB", data.mlb, data.mlb_division]]) {
    if (!teams || !teams.length) continue;
    league(`${label}${division ? " – " + esc(division) : ""}`);
    for (const t of teams) {
      u++;
      html += `<div class="sport-row-simple" ${attrs()}><span class="sport-team sport-highlight">${esc(t.team)}</span><span class="sport-record">${t.wins}-${t.losses}</span></div>`;
    }
    if (scores[key]) html += renderGameRow(scores[key], attrs());  // mecze należą do ostatniej drużyny
  }
  el.innerHTML = html || "<div class='cal-placeholder'>Brak danych</div>";
  scheduleFit(el);
}

function renderGameRow(sc, at = "") {
  let html = "";
  const fmt = (g) => {
    if (!g) return "";
    const d  = new Date(g.date);
    const vs = g.home ? `vs ${esc(g.opp)}` : `@ ${esc(g.opp)}`;
    let scorersInline = "";
    if (g.scorers && g.scorers.length > 0) {
      scorersInline = `<span class="sport-scorers-inline">` +
        g.scorers.map(s => {
          const og = s.own_goal ? " (og)" : "";
          const cls = s.is_ours ? "sport-scorer-ours" : "sport-scorer-opp";
          return `<span class="${cls}">${esc(s.name)}${og} ${esc(s.minute)}'</span>`;
        }).join(" · ") + `</span>`;
    }
    if (g.status === "post") {
      const icon = g.won === true ? "✓" : g.won === false ? "✗" : "=";
      const cls  = g.won === true ? "sport-win" : g.won === false ? "sport-loss" : "sport-draw";
      return `<div class="sport-game-row ${cls}" ${at}>${icon} ${vs} <span class="sport-score-val">${esc(g.our_score)}–${esc(g.opp_score)}</span>${scorersInline}</div>`;
    } else if (g.status === "in") {
      const clock = g.game_clock ? ` <span class="sport-live-clock">${esc(g.game_clock)}</span>` : "";
      return `<div class="sport-game-row sport-live" ${at}><span class="sport-live-dot">●</span> LIVE${clock} ${vs} <span class="sport-score-val">${esc(g.our_score)}–${esc(g.opp_score)}</span>${scorersInline}</div>`;
    } else {
      const time = d.toLocaleString("pl-PL", {weekday:"short", day:"numeric", month:"numeric", hour:"2-digit", minute:"2-digit"});
      return `<div class="sport-game-row sport-next" ${at}>→ ${vs} ${time}</div>`;
    }
  };
  if (sc.last)  html += fmt(sc.last);
  if (sc.next)  html += fmt(sc.next);
  return html;
}

// ── Rozkład jazdy — jeden przystanek = jedna encja ──────────────────────────────
async function fetchStop(body, head, cfg) {
  try {
    const rows = Math.max(1, Math.min(5, cfg.rows || 3));
    const r = await fetch(`/api/departures/${encodeURIComponent(cfg.symbol)}?rows=${rows}`);
    if (!r.ok) {
      body.innerHTML = `<div class="dep-empty">⚠ Błąd ładowania</div>`;
      noteFail(body);
      return;
    }
    renderStop(body, head, await r.json(), rows);
    noteOk(body);
  } catch(e) {
    body.innerHTML = `<div class="dep-empty">⚠ Błąd połączenia</div>`;
    noteFail(body);
  }
}

// maxRows = liczba wierszy z konfiguracji widgetu (górny limit); mniej, jeśli kafelek jest za niski
function renderStop(body, head, group, maxRows) {
  const deps = group.departures || [];
  const hasAnyRt = deps.some(d => d.realtime);
  const badge = head.querySelector(".bollard-rt-badge");
  if (deps.length > 0 && !hasAnyRt) {
    if (!badge) {
      const b = document.createElement("span");
      b.className = "bollard-rt-badge";
      b.textContent = "brak RT";
      head.insertBefore(b, head.querySelector(":scope > .hdr-end"));  // prawa strona nagłówka zostaje na końcu
    }
  } else if (badge) {
    badge.remove();
  }

  body.innerHTML = "";
  if (group.error) {
    body.innerHTML = `<div class="dep-empty">⚠ ${esc(group.error)}</div>`;
    scheduleFit(body);
    return;
  }
  if (!deps.length) {
    body.innerHTML = `<div class="dep-empty">Brak odjazdów w najbliższym czasie.</div>`;
    scheduleFit(body);
    return;
  }

  const hdr = document.createElement("div");
  hdr.className = "dep-header";
  hdr.innerHTML = `
    <div class="dep-grid">
      <span>Linia</span>
      <span>Rozk.</span>
      <span class="dep-h-dir">Kierunek</span>
      <span class="dep-h-cur">Gdzie jest</span>
      <span>Za</span>
      <span>Rzecz.</span>
      <span>Opóźn.</span>
      <span>Pojazd</span>
    </div>`;
  body.appendChild(hdr);

  const rowsWrap = document.createElement("div");
  rowsWrap.className = "dep-body";
  let n = 0;
  for (const dep of deps) {
    if (n >= (maxRows || deps.length)) break;
    const row = buildDepRow(dep);
    if (!row) continue;
    row.dataset.fu = n++;
    rowsWrap.appendChild(row);
  }
  body.appendChild(rowsWrap);
  scheduleFit(body);
}

function buildDepRow(dep) {
  const min = dep.minutes;
  if (min < 0) return null;

  let minText, minClass;
  if (dep.on_stop_point) { minText = "STOI"; minClass = "onboard"; }
  else if (min === 0)    { minText = "<1 min"; minClass = "arriving"; }
  else { minText = `${min} min`; minClass = dep.realtime ? "realtime" : "scheduled"; }

  const schedRaw = dep.scheduled_departure_str || "—";
  let schedStr = schedRaw;
  if (schedRaw !== "—") {
    const h = parseInt(schedRaw.split(":")[0], 10);
    if (h >= 24) {
      const hFixed = String(h - 24).padStart(2, "0");
      schedStr = `${hFixed}:${schedRaw.split(":")[1]}`;
    }
  }

  let realStr = "—", realClass = "";
  if (dep.realtime && min >= 0) {
    const realTime = new Date(Date.now() + min * 60000);
    realStr = String(realTime.getHours()).padStart(2,"0") + ":" +
              String(realTime.getMinutes()).padStart(2,"0");
    realClass = "realtime";
  }

  let delayText = "", delayClass = "nodata";
  if (dep.delay_seconds !== null && dep.delay_seconds !== undefined) {
    const dm = Math.round(dep.delay_seconds / 60);
    if (dm === 0)    { delayText = "na czas"; delayClass = "ontime"; }
    else if (dm > 0) { delayText = `+${dm}'`; delayClass = "late"; }
    else             { delayText = `${dm}'`;  delayClass = "early"; }
  }

  const vid    = dep.vehicle_id    || "";
  const vlabel = dep.vehicle_label || "";
  const isLive = dep.realtime && vid;
  const vehNumClass = isLive ? "live" : "nodata";
  const vehDisplay  = vid || "—";

  const vi = dep.vehicle_info || {};
  const lf = vi.low_floor_level !== undefined ? vi.low_floor_level : (vi.low_floor ? 1 : 0);
  const lfClass = lf === 1 ? "full" : lf === 2 ? "partial" : "none";
  const lfTitle = lf === 1 ? "Niska podłoga" : lf === 2 ? "Niska podłoga (częściowa)" : "Brak niskiej podłogi";
  const acClass = vi.air_conditioner ? "active" : "none";
  const acTitle = vi.air_conditioner ? "Klimatyzacja" : "Brak klimatyzacji";

  const vehCell = `
    <div class="dep-veh-cell">
      <span class="dep-veh-num ${vehNumClass}">${esc(vehDisplay)}</span>
      <span class="dep-veh-label">${esc(vlabel)}</span>
      <i class="fa-solid fa-wheelchair icon-wheelchair ${lfClass}" title="${lfTitle}"></i>
      <i class="fa-solid fa-snowflake icon-ac ${acClass}" title="${acTitle}"></i>
    </div>`;

  const currentStop  = dep.current_stop || "";
  const currentClass = dep.realtime && currentStop ? "live" : "";

  const row = document.createElement("div");
  row.className = "dep-row";
  row.innerHTML = `
    <div class="dep-grid">
      <div class="dep-line">${esc(dep.line)}</div>
      <div class="dep-sched">${esc(schedStr)}</div>
      <div class="dep-direction">${esc(dep.direction)}</div>
      <div class="dep-current ${currentClass}">${esc(currentStop) || "—"}</div>
      <div class="dep-minutes ${minClass}">${minText}</div>
      <div class="dep-real ${realClass}">${realStr}</div>
      <div class="dep-delay ${delayClass}">${delayText}</div>
      ${vehCell}
    </div>`;
  return row;
}

// ═══════════════════════════════════════════════════════════════════════════════
// REJESTR MODUŁÓW
// ═══════════════════════════════════════════════════════════════════════════════

let _photoIntervalMin = 5;

const MODULES = {
  clock: {
    mount(tile, cfg) {
      const body = addBody(tile, "clock-body");
      body.innerHTML = `
        <div class="clock-time">--:--:--</div>
        <div class="clock-date">-----------</div>`;
      tickClock(body);
      return { timers: [setInterval(() => tickClock(body), 1000)] };
    }
  },
  weather: {
    mount(tile, cfg) {
      addHeader(tile, "fa-cloud-sun", "Pogoda");
      const body = addBody(tile, "weather-tile-body");
      body.innerHTML = `
        <div class="weather-split">
          <div class="weather-left">
            <div class="weather-main">
              <img class="w-icon weather-icon-svg" src="/static/weather-icons/day.svg" alt="Pogoda">
              <span class="w-temp weather-temp">--°</span>
            </div>
            <div class="w-details weather-details"></div>
          </div>
          <div class="weather-right">
            <div class="weather-hourly" data-fh="h"></div>
            <div class="weather-hourly-sep" data-fh="d"></div>
            <div class="weather-forecast" data-fh="d"></div>
          </div>
        </div>`;
      fitObserve(body);
      fetchWeather(body);
      return { timers: [setInterval(() => fetchWeather(body), 30 * 60 * 1000)] };
    }
  },
  calendar: {
    mount(tile, cfg) {
      addHeader(tile, "fa-calendar-days", "Kalendarz");
      const body = addBody(tile, "calendar-body");
      body.innerHTML = `<div class="cal-placeholder">Ładowanie…</div>`;
      fitObserve(body);
      fetchCalendar(body);
      return { timers: [setInterval(() => fetchCalendar(body), 3600000)] };
    }
  },
  waste: {
    mount(tile, cfg) {
      addHeader(tile, "fa-trash", "Wywóz odpadów");
      const body = addBody(tile, "waste-body");
      body.innerHTML = `<div class="cal-placeholder">Ładowanie…</div>`;
      fitObserve(body);
      fetchWaste(body);
      return { timers: [setInterval(() => fetchWaste(body), 3600000)] };
    }
  },
  photos: {
    mount(tile, cfg) {
      const body = addBody(tile, "photo-body");
      body.innerHTML = `<div class="cal-placeholder"><i class="fa-solid fa-image photo-placeholder-icon"></i></div>`;
      fetchPhoto(body);
      const mins = Math.max(2, Math.min(60, _photoIntervalMin || 5));
      return { timers: [setInterval(() => fetchPhoto(body), mins * 60 * 1000)] };
    }
  },
  sports: {
    mount(tile, cfg) {
      addHeader(tile, "fa-trophy", "Sport");
      const body = addBody(tile, "sports-body");
      body.innerHTML = `<div class="cal-placeholder">Ładowanie…</div>`;
      fitObserve(body);
      fetchSports(body);
      return { timers: [setInterval(() => fetchSports(body), 60000)] };
    }
  },
  transit: {
    mount(tile, cfg) {
      tile.classList.add("tile-transit");
      const head = document.createElement("div");
      head.className = "bollard-header";
      head.innerHTML = `<span class="bollard-label">${esc(cfg.label || "")}</span>
                        <span class="bollard-symbol">${esc(cfg.symbol || "")}</span>`;
      tile.appendChild(head);
      const body = addBody(tile, "dep-wrap");
      if (!cfg.symbol) {
        body.innerHTML = `<div class="dep-empty">Brak wybranego słupka.</div>`;
        return { timers: [] };
      }
      fitObserve(body, { rows: true });
      const load = () => fetchStop(body, head, cfg);
      load();
      return { timers: [setInterval(load, 60000)] };
    }
  },
};

// ═══════════════════════════════════════════════════════════════════════════════
// RENDERER TABLICY + PRZEŁĄCZANIE
// ═══════════════════════════════════════════════════════════════════════════════

let boardsData   = null;
let activeIndex  = 0;
let activeMounts = [];
let rendered     = false;

function teardown() {
  activeMounts.forEach(m => (m.timers || []).forEach(clearInterval));
  activeMounts = [];
  fitRO.disconnect();
  fitQueue.clear();
}

async function loadBoards() {
  try {
    const r = await fetch("/api/boards");
    if (!r.ok) return false;
    const data = await r.json();
    if (!data || typeof data !== "object" || !Array.isArray(data.boards)) return false;
    boardsData = data;
    return true;
  } catch(e) {
    return false;
  }
}

function renderActiveBoard() {
  teardown();
  const root = document.getElementById("board-root");
  if (!root) return;
  root.innerHTML = "";

  const boards = (boardsData && boardsData.boards) || [];
  if (!boards.length) {
    root.classList.add("board-empty-mode");
    root.innerHTML = `<div class="board-empty">Brak skonfigurowanych tablic. Wejdź w <a href="/config-page">Konfigurację</a>.</div>`;
    updateBoardIndicator();
    rendered = true;
    return;
  }
  root.classList.remove("board-empty-mode");
  if (activeIndex < 0 || activeIndex >= boards.length) activeIndex = 0;

  const board = boards[activeIndex];
  // Wysokość wierszy = auto-fit przez CSS (grid-template-rows: repeat(16, 1fr)).

  for (const w of (board.widgets || [])) {
    const mod = MODULES[w.type];
    if (!mod) continue;
    const tile = document.createElement("div");
    tile.className = "tile tile-" + w.type;
    tile.dataset.type = w.type;
    tile.style.setProperty("--x", (w.x || 0) + 1);
    tile.style.setProperty("--y", (w.y || 0) + 1);
    tile.style.setProperty("--w", w.w || 3);
    tile.style.setProperty("--h", w.h || 3);
    root.appendChild(tile);
    try {
      activeMounts.push(mod.mount(tile, w.config || {}) || { timers: [] });
    } catch(e) {
      console.error("Błąd montowania modułu", w.type, e);
    }
  }
  updateBoardIndicator();
  refreshStale();
  rendered = true;
}

function updateBoardIndicator() {
  const el = document.getElementById("sb-board");
  if (!el) return;
  const boards = (boardsData && boardsData.boards) || [];
  if (!boards.length) { el.textContent = ""; return; }
  const name = boards[activeIndex] ? (boards[activeIndex].name || `Tablica ${activeIndex + 1}`) : "";
  el.textContent = `Tablica ${activeIndex + 1}/${boards.length} · ${name}`;
}

async function switchBoard(payload) {
  // Serwer rozgłosi zmianę przez SSE → wszystkie kioski (i ten) się odświeżą.
  try {
    await fetch("/api/active-board", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch(e) {}
}

// Keypad USB (widziany jako klawiatura) — 6 klawiszy A–F + pokrętło wysyłające klawisze:
//   A/B/C   → bezpośredni wybór Tablicy 1/2/3 (D/E/F wolne na przyszłość)
//   pokrętło: obrót w lewo = serie "1" → poprzednia; w prawo = serie "3" → następna
//             klik = "2" → powrót do Tablicy 1
//   zapas:   strzałki / PageUp-Down = poprzednia/następna
document.addEventListener("keydown", (e) => {
  if (e.repeat) return;  // pomiń auto-powtarzanie przy przytrzymaniu klawisza
  if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
  const k = (e.key || "").toLowerCase();
  if      (k === "a") switchBoard({ index: 0 });
  else if (k === "b") switchBoard({ index: 1 });
  else if (k === "c") switchBoard({ index: 2 });
  else if (k === "1" || k === "arrowleft"  || k === "pageup")   switchBoard({ delta: -1 });
  else if (k === "3" || k === "arrowright" || k === "pagedown") switchBoard({ delta: 1 });
  else if (k === "2") switchBoard({ index: 0 });
});

// SSE — zmiany aktywnej tablicy oraz zapisy układu z edytora
function initBoardStream() {
  const es = new EventSource("/api/board-stream");
  es.onmessage = async (e) => {
    let ev; try { ev = JSON.parse(e.data); } catch(_) { return; }
    if (ev.type === "reload") {
      if (!(await loadBoards())) return;  // zostaw bieżącą tablicę
      activeIndex = boardsData.active || 0;
      renderActiveBoard();
    } else if (ev.type === "active") {
      if (!boardsData && !(await loadBoards())) return;
      if (rendered && ev.active === activeIndex) return;  // bez zbędnego przerysowania
      activeIndex = ev.active || 0;
      renderActiveBoard();
    }
  };
}

// ── Pasek statusu (globalny, niezależny od widgetów transit) ────────────────────
async function fetchStatus() {
  try {
    const r = await fetch("/api/status");
    if (!r.ok) throw new Error("HTTP " + r.status);
    const status = await r.json();
    statusFailSince = 0;
    dataAge = (status && status.data_age) || {};
    const g = document.getElementById("sb-gtfs");
    const rt = document.getElementById("sb-rt");
    if (g)  g.textContent  = `GTFS: ${status.gtfs_valid_from || "—"} – ${status.gtfs_valid_until}`;
    if (rt) rt.textContent = status.rt_error ? `RT: ⚠ ${status.rt_error}` : `RT: ${status.rt_last_update}`;
  } catch(e) {
    if (!statusFailSince) statusFailSince = Date.now();
  }
  refreshStale();
}

// ── Przeładowanie po wdrożeniu ─────────────────────────────────────────────────
let appVersion = null;

// Nowa wersja = serwer uruchomiony ponownie. Błąd lub status inny niż 200 pomijamy
// (np. trwa restart usługi) i próbujemy w następnym cyklu.
async function checkVersion() {
  try {
    const r = await fetch("/api/version", { cache: "no-store" });
    if (r.status !== 200) return;
    const { version } = await r.json();
    if (!version) return;
    if (appVersion === null) appVersion = version;
    else if (version !== appVersion) location.reload();
  } catch(e) {}
}

// ── Start ───────────────────────────────────────────────────────────────────────
(async function init() {
  checkVersion();  // bez await: wersja zapamiętana jak najbliżej wczytania strony
  try {
    const cfg = await (await fetch("/api/board-config")).json();
    _photoIntervalMin = cfg.photo_interval_min || 5;
  } catch(e) {}
  // Najpierw tablice, potem strumień SSE — pierwszy event "active" trafia wtedy
  // na już narysowaną tablicę i nie powoduje drugiego renderu.
  const loaded = await loadBoards();
  if (loaded) {
    activeIndex = boardsData.active || 0;
    renderActiveBoard();
  }
  initBoardStream();
  fetchStatus();
  setInterval(() => { fetchStatus(); checkVersion(); }, 60000);
  if (loaded) return;
  // Pierwsze wczytanie się nie udało — ponawiaj co 10 s (bez komunikatu "Brak tablic")
  while (!boardsData) {
    await new Promise(res => setTimeout(res, 10000));
    if (boardsData) break;  // w międzyczasie załadował je (i narysował) strumień SSE
    if (await loadBoards()) {
      activeIndex = boardsData.active || 0;
      renderActiveBoard();
    }
  }
})();
