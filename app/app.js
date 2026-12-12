'use strict';

// ─── Estado ────────────────────────────────────────────────────────────────
// Un versículo se identifica por su índice (0 = Génesis 1:1). Todas las
// versiones y referencias comparten esa numeración.

const $ = id => document.getElementById(id);
const canvas = $('arcs');
const ctx = canvas.getContext('2d');

const PAGE = 18;          // referencias visibles al elegir un pasaje
const PAGE_MORE = 30;     // cuántas más agrega "Ver más"
const MAX_ARCS = 48;      // arcos dibujados para el pasaje activo
const NT = 39;            // índice de Mateo
const COLORS = ['#5ce0c0', '#62bcea', '#9289fa', '#ce94ee', '#ffa1bf', '#ffd288'];
const VERSION_KEY = 'entre-versiculos:version';

const state = {
  map: null,        // {names, chapters, overview, total}
  refs: null,       // [[libro, capítulo, versículo], …] derivado de map.chapters
  starts: null,     // índice del primer versículo de cada libro (+ total al final)
  lookup: null,     // "libro:cap:vers" → índice
  bibles: [],       // catálogo de versiones
  version: null,    // id de la versión elegida
  text: null,       // textos de la versión elegida
  links: null,      // [[origen, desde, hasta, votos], …]
  incident: null,   // índice → posiciones en links que lo tocan
  active: -1,
  chosen: null,
  filter: 'all',
  limit: PAGE,
  hit: [],
  generation: 0,
};

const numberFmt = new Intl.NumberFormat('es-AR');
const count = n => numberFmt.format(n);
const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim().replace(/\s+/g, ' ');

// ─── Datos ─────────────────────────────────────────────────────────────────

async function getJSON(path) {
  const r = await fetch('data/' + path);
  if (!r.ok) throw Error(path);
  return r.json();
}

function indexVerses() {
  const refs = [], starts = [];
  state.map.chapters.forEach((chapters, book) => {
    starts.push(refs.length);
    chapters.forEach((verses, c) => {
      for (let v = 1; v <= verses; v++) refs.push([book, c + 1, v]);
    });
  });
  starts.push(refs.length);
  state.refs = refs;
  state.starts = starts;
  state.lookup = new Map(refs.map(([b, c, v], i) => [b + ':' + c + ':' + v, i]));
}

function indexLinks() {
  const incident = Array.from({ length: state.refs.length }, () => []);
  state.links.forEach(([from, to, end], n) => {
    incident[from].push(n);
    for (let d = to; d <= end; d++) if (d !== from) incident[d].push(n);
  });
  state.incident = incident;
}

// Carga perezosa: referencias y texto se bajan recién al buscar un pasaje.
let pendingLinks = null;
const textCache = new Map();

function loadLinks() {
  pendingLinks ??= getJSON('links.json')
    .then(links => { state.links = links; indexLinks(); })
    .catch(e => { pendingLinks = null; throw e; });
  return pendingLinks;
}

function loadText(id) {
  if (!textCache.has(id)) {
    textCache.set(id, getJSON('bibles/' + id + '.json').catch(e => { textCache.delete(id); throw e; }));
  }
  return textCache.get(id);
}

async function ensure() {
  const [, text] = await Promise.all([loadLinks(), loadText(state.version)]);
  state.text = text;
}

// ─── Referencias en texto ──────────────────────────────────────────────────

const ALIASES = {
  gn: 0, ex: 1, lv: 2, nm: 3, dt: 4, jos: 5, jue: 6, jc: 6, '1 s': 8, '2 s': 9, '1 r': 10, '2 r': 11,
  '1 cr': 12, '2 cr': 13, esd: 14, neh: 15, est: 16, sal: 18, salmo: 18, ps: 18, pr: 19, prov: 19,
  ec: 20, ecl: 20, cnt: 21, cant: 21, 'cantar de los cantares': 21, is: 22, jr: 23, lm: 24, ez: 25,
  dn: 26, os: 27, jl: 28, am: 29, abd: 30, jon: 31, mi: 32, na: 33, hab: 34, so: 35, hag: 36,
  zac: 37, mal: 38, mt: 39, mr: 40, mc: 40, lc: 41, jn: 42, hch: 43, ro: 44, '1 co': 45, '2 co': 46,
  ga: 47, ef: 48, fil: 49, col: 50, '1 ts': 51, '2 ts': 52, '1 ti': 53, '2 ti': 54, tit: 55,
  flm: 56, heb: 57, stg: 58, sant: 58, '1 p': 59, '2 p': 60, '1 jn': 61, '2 jn': 62, '3 jn': 63,
  jud: 64, ap: 65, apoc: 65,
};

function findBook(name) {
  const names = state.map.names.map(norm);
  const exact = names.indexOf(name);
  if (exact >= 0) return exact;
  if (name in ALIASES) return ALIASES[name];
  // Prefijo sin ambigüedad: "gen", "deut", "1 cor", "filem"…
  const matches = names.flatMap((n, i) => (n.startsWith(name) ? [i] : []));
  return matches.length === 1 ? matches[0] : -1;
}

// "Juan 3:16", "1jn 4.8", "sal 23" (capítulo solo → versículo 1)
function parse(input) {
  const s = norm(input).replace(/^([123])\s*(?=\D)/, '$1 ');
  const m = s.match(/^(.+?)\.?\s*(\d+)(?:\s*[:.,]\s*(\d+))?$/);
  if (!m) return -1;
  const book = findBook(m[1]);
  return state.lookup.get(book + ':' + Number(m[2]) + ':' + Number(m[3] ?? 1)) ?? -1;
}

function label(n) {
  const [b, c, v] = state.refs[n];
  return state.map.names[b] + ' ' + c + ':' + v;
}

function rangeLabel(r) {
  if (r.b === r.e) return label(r.b);
  const a = state.refs[r.b], e = state.refs[r.e];
  const end = a[0] !== e[0] ? label(r.e) : a[1] !== e[1] ? e[1] + ':' + e[2] : e[2];
  return label(r.b) + '–' + end;
}

function verseText(from, to = from) {
  const parts = state.text.slice(from, to + 1).filter(Boolean);
  return parts.length ? parts.join(' ') : 'Este versículo no figura en esta versión.';
}

// ─── Referencias del pasaje activo ─────────────────────────────────────────

function getRefs() {
  const { active, filter, links, incident, starts } = state;
  if (active < 0) return [];
  const result = new Map();
  const activeIsOT = active < starts[NT];
  for (const i of incident[active]) {
    const [from, to, end, score] = links[i];
    const b = from === active ? to : from;
    const e = from === active ? end : from;
    const isOT = b < starts[NT];
    if (b === active) continue;
    if (filter === 'at' && !isOT) continue;
    if (filter === 'nt' && isOT) continue;
    if (filter === 'across' && activeIsOT === isOT) continue;
    const key = b + ':' + e;
    if (!result.has(key) || result.get(key).score < score) result.set(key, { b, e, score, key });
  }
  return [...result.values()].sort((x, y) => y.score - x.score || x.b - y.b || x.e - y.e);
}

// ─── Dibujo ────────────────────────────────────────────────────────────────

const total = () => state.starts[66];
const xOf = (n, width) => 10 + (width - 20) * n / (total() - 1);
const colorFor = distance => COLORS[Math.min(5, Math.floor(6 * distance / total()))];

function paint() {
  if (!state.map) return;
  const rect = canvas.getBoundingClientRect();
  const w = rect.width, h = rect.height, dpr = Math.min(devicePixelRatio || 1, 2);
  if (!w || !h) return;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  ctx.scale(dpr, dpr);

  const bottom = h - 9, split = xOf(state.starts[NT], w);
  const arcHeight = (a, b) => Math.min(bottom - 8, Math.max(4, (b - a) * 0.49));
  const arc = (a, b) => {
    ctx.moveTo(a, bottom);
    ctx.quadraticCurveTo((a + b) / 2, bottom - 2 * arcHeight(a, b), b, bottom);
  };

  // Fondo AT / NT, eje y marcas de libros
  ctx.fillStyle = '#1d2033'; ctx.fillRect(10, 3, split - 10, bottom - 3);
  ctx.fillStyle = '#1e1e33'; ctx.fillRect(split, 3, w - split - 10, bottom - 3);
  ctx.strokeStyle = '#545976'; ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(10, bottom); ctx.lineTo(w - 10, bottom);
  ctx.moveTo(split, 7); ctx.lineTo(split, bottom);
  ctx.stroke();
  for (let i = 0; i < 66; i++) {
    ctx.fillStyle = i < NT ? '#777e9a' : '#b0a2d6';
    ctx.fillRect(xOf(state.starts[i], w), bottom - 4, 1, 8);
  }

  // Vista general: un trazo por color para que sea rápido
  const batches = COLORS.map(() => []);
  for (const [a, b] of state.map.overview) {
    const x = xOf(a, w), y = xOf(b, w);
    if (y - x >= 1.2) batches[Math.min(5, Math.floor(6 * (b - a) / total()))].push([x, y]);
  }
  ctx.lineWidth = 0.65;
  batches.forEach((pairs, i) => {
    ctx.strokeStyle = COLORS[i] + (state.active < 0 ? '23' : '0c');
    ctx.beginPath();
    pairs.forEach(([x, y]) => arc(x, y));
    ctx.stroke();
  });

  state.hit = [];
  if (state.active < 0) return;

  // Pasaje activo: sus referencias más votadas, y la elegida encima
  const { active, chosen } = state;
  const refs = getRefs().slice(0, MAX_ARCS).filter(r => r.key !== chosen?.key);
  if (chosen) refs.push(chosen);
  for (const ref of refs) {
    const x1 = xOf(active, w), x2 = xOf(ref.b, w);
    const a = Math.min(x1, x2), b = Math.max(x1, x2), selected = ref.key === chosen?.key;
    ctx.strokeStyle = selected ? '#fff0c9' : colorFor(Math.abs(ref.b - active)) + '9a';
    ctx.lineWidth = selected ? 2.3 : 1.15;
    ctx.beginPath(); arc(a, b); ctx.stroke();
    state.hit.push({ a, b, high: arcHeight(a, b), bottom, ref });
  }
  dot(xOf(active, w), bottom, 4, '#ffda9b');
  if (chosen) dot(xOf(chosen.b, w), bottom, 3, '#fff0c9');
}

function dot(x, y, r, color) {
  ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
}

// Devuelve la referencia cuyo arco pasa más cerca del clic (o null)
function arcAt(x, y) {
  let best = null, distance = 15;
  for (const h of state.hit) {
    if (h.b - h.a < 1 || x < h.a - 6 || x > h.b + 6) continue;
    const t = Math.max(0, Math.min(1, (x - h.a) / (h.b - h.a)));
    const d = Math.abs(y - (h.bottom - 4 * h.high * t * (1 - t)));
    if (d < distance) { distance = d; best = h.ref; }
  }
  return best;
}

// ─── Lector ────────────────────────────────────────────────────────────────

function showError(msg) {
  $('error').textContent = msg;
  $('error').hidden = !msg;
}

function idleCount() {
  $('count').textContent = state.active >= 0
    ? count(getRefs().length) + ' referencias para ' + label(state.active)
    : count(state.map.total) + ' referencias para explorar';
}

function compare(ref) {
  state.chosen = ref;
  $('target').textContent = ref ? rangeLabel(ref) : 'Sin coincidencias';
  $('ttext').textContent = ref ? verseText(ref.b, ref.e) : 'Probá otro filtro o buscá un pasaje distinto.';
  $('follow').hidden = !ref;
  for (const btn of $('refs').children) btn.setAttribute('aria-pressed', String(btn.dataset.key === ref?.key));
  paint();
}

function drawReader(preferred = null) {
  const { active, limit } = state;
  const refs = getRefs();
  $('origin').textContent = label(active);
  $('otext').textContent = verseText(active);
  $('prev').disabled = active === 0;
  $('next').disabled = active === state.refs.length - 1;
  $('nrefs').textContent = '(' + count(refs.length) + ')';
  $('refs').replaceChildren(...refs.slice(0, limit).map(r => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = rangeLabel(r);
    b.dataset.key = r.key;
    b.addEventListener('click', () => compare(r));
    return b;
  }));
  $('more').hidden = refs.length <= limit;
  idleCount();
  compare(refs.find(r => r.key === preferred) || refs[0] || null);
}

function focus(n, { scroll = false } = {}) {
  if (!state.refs[n]) return;
  Object.assign(state, { active: n, filter: 'all', limit: PAGE });
  $('filter').value = 'all';
  $('q').value = label(n);
  $('reader').hidden = false;
  $('reset').hidden = false;
  $('mode').textContent = 'PASAJE SELECCIONADO';
  $('maptitle').textContent = label(n);
  showError('');
  history.replaceState(null, '', '#' + encodeURIComponent(label(n)));
  drawReader();
  if (scroll) $('maptitle').scrollIntoView({ block: 'start', behavior: 'instant' });
}

function reset() {
  ++state.generation;
  Object.assign(state, { active: -1, chosen: null, hit: [] });
  $('reader').hidden = true;
  $('reset').hidden = true;
  $('mode').textContent = 'VISTA GENERAL';
  $('maptitle').textContent = 'Referencias a lo largo de la Biblia';
  $('q').value = '';
  showError('');
  idleCount();
  history.replaceState(null, '', location.pathname + location.search);
  paint();
}

// Corre `then` con los datos cargados, salvo que otra acción lo haya reemplazado
async function withData(then) {
  const ticket = ++state.generation;
  try {
    if (!state.text) $('count').textContent = 'Cargando los pasajes…';
    await ensure();
    if (ticket === state.generation) then();
  } catch {
    if (ticket === state.generation) showError('No se pudieron cargar los datos. Volvé a intentarlo.');
  }
}

function search(input, scroll = true) {
  return withData(() => {
    const n = parse(input);
    if (n < 0) {
      showError('No encontré esa referencia. Probá con libro, capítulo y versículo, como Juan 3:16.');
      idleCount();
      return;
    }
    focus(n, { scroll });
  });
}

// ─── Versiones ─────────────────────────────────────────────────────────────

function setupVersions() {
  const saved = localStorage.getItem(VERSION_KEY);
  state.version = state.bibles.some(b => b.id === saved) ? saved : state.bibles[0].id;

  $('version').replaceChildren(...state.bibles.map(b => new Option(b.name + ' (' + b.short + ')', b.id)));
  $('version').value = state.version;

  $('credits').replaceChildren(...state.bibles.map(b => {
    const li = document.createElement('li');
    const name = Object.assign(document.createElement('a'), { href: b.source, textContent: b.name });
    const license = b.license_url
      ? Object.assign(document.createElement('a'), { href: b.license_url, textContent: b.license })
      : document.createTextNode(b.license);
    li.append(name, ' — ' + b.credit + ' (', license, ').');
    return li;
  }));
}

async function changeVersion(id) {
  state.version = id;
  localStorage.setItem(VERSION_KEY, id);
  if (state.active < 0) { state.text = null; return; }
  const ticket = ++state.generation;
  try {
    const text = await loadText(id);
    if (ticket !== state.generation) return;
    state.text = text;
    $('otext').textContent = verseText(state.active);
    compare(state.chosen);
  } catch {
    showError('No se pudo cargar esa versión. Volvé a intentarlo.');
  }
}

// ─── Eventos ───────────────────────────────────────────────────────────────

$('search').addEventListener('submit', e => { e.preventDefault(); search($('q').value); });
for (const b of document.querySelectorAll('[data-ref]')) b.addEventListener('click', () => search(b.dataset.ref));
$('reset').addEventListener('click', reset);
$('version').addEventListener('change', e => changeVersion(e.target.value));
$('filter').addEventListener('change', e => {
  Object.assign(state, { filter: e.target.value, limit: PAGE });
  drawReader(state.chosen?.key);
});
$('more').addEventListener('click', () => {
  const old = state.limit;
  state.limit += PAGE_MORE;
  drawReader(state.chosen?.key);
  $('refs').children[old]?.focus();
});
$('prev').addEventListener('click', () => focus(state.active - 1));
$('next').addEventListener('click', () => focus(state.active + 1));
$('follow').addEventListener('click', () => { if (state.chosen) focus(state.chosen.b); });

canvas.addEventListener('click', e => {
  if (!state.map) return;
  const rect = canvas.getBoundingClientRect();
  const x = e.clientX - rect.left, y = e.clientY - rect.top;
  const ref = state.active >= 0 && arcAt(x, y);
  if (ref) return compare(ref);
  if (y < rect.height - 38) return;   // solo la franja del eje elige un versículo
  const n = Math.round((x - 10) / (rect.width - 20) * (state.refs.length - 1));
  withData(() => focus(Math.max(0, Math.min(state.refs.length - 1, n))));
});

new ResizeObserver(paint).observe(canvas);

// ─── Inicio ────────────────────────────────────────────────────────────────

Promise.all([getJSON('map.json'), getJSON('bibles.json')])
  .then(([map, bibles]) => {
    state.map = map;
    state.bibles = bibles;
    indexVerses();
    setupVersions();
    idleCount();
    paint();
    const hash = decodeURIComponent(location.hash.slice(1));
    if (hash && hash !== 'fuentes') search(hash, false);
  })
  .catch(() => {
    showError('No se pudo cargar el mapa. Recargá la página para intentar de nuevo.');
    $('count').textContent = 'Mapa no disponible';
  });
