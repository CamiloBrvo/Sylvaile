// The naturalist's map: a notebook page in ink and watercolour, drawn on two canvases.
// The page and the land are painted once per data set and window size; the land sits on its own
// sheet, larger than the screen, so the mouse can zoom and drag it. Flowers, pin and player are drawn on top.
import { SPECIES, speciesId, drawFlower } from './flowers.js';

const INK = '#3b2f22';
const SEPIA = '#7b5a36';
const DISPLAY = '"IM Fell English", Georgia, serif';
const TEXT = '"Alegreya Sans", "Gill Sans", sans-serif';
const TAU = Math.PI * 2;

function seeded(seed = 7) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Irregular closed outline.
function blob(g, x, y, r, rnd, rough = 0.18, steps = 11) {
  const pts = Array.from({ length: steps }, (_, i) => {
    const a = (i / steps) * TAU, k = r * (1 + (rnd() - 0.5) * 2 * rough);
    return [x + Math.cos(a) * k, y + Math.sin(a) * k];
  });
  g.beginPath();
  const mid = (i) => [(pts[i][0] + pts[(i + 1) % steps][0]) / 2, (pts[i][1] + pts[(i + 1) % steps][1]) / 2];
  g.moveTo(...mid(steps - 1));
  for (let i = 0; i < steps; i++) g.quadraticCurveTo(...pts[i], ...mid(i));
  g.closePath();
}

// Resample a polyline and shake it a little, like a hand following it.
function wobble(pts, step, amp, rnd) {
  const out = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const [ax, ay] = pts[i], [bx, by] = pts[i + 1];
    const len = Math.hypot(bx - ax, by - ay), n = Math.max(1, Math.round(len / step));
    for (let j = 0; j < n; j++) {
      const t = j / n;
      out.push([ax + (bx - ax) * t + (rnd() - 0.5) * amp, ay + (by - ay) * t + (rnd() - 0.5) * amp]);
    }
  }
  if (pts.length) out.push(pts[pts.length - 1]);
  return out;
}
function trace(g, pts) {
  g.beginPath();
  pts.forEach(([x, y], i) => {
    if (!i) g.moveTo(x, y);
    else if (i < pts.length - 1) g.quadraticCurveTo(x, y, (x + pts[i + 1][0]) / 2, (y + pts[i + 1][1]) / 2);
    else g.lineTo(x, y);
  });
}
function segDistance(px, py, [ax, ay], [bx, by]) {
  const dx = bx - ax, dy = by - ay;
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(px - ax - dx * t, py - ay - dy * t);
}

/* ---------- page layout (css pixels) ---------- */
function layout(w, h) {
  const ph = Math.min(h * 0.94, (w * 0.95) / 1.42), pw = ph * 1.42;
  const x = (w - pw) / 2, y = (h - ph) / 2;
  const side = ph * 0.9;
  const map = { cx: x + ph * 0.05 + side / 2, cy: y + ph * 0.05 + side / 2, r: side / 2 };
  const colX = x + side + ph * 0.1;
  return { w, h, x, y, pw, ph, map, col: { x: colX, w: x + pw - colX - ph * 0.05 } };
}

function paper(g, L, rnd) {
  const { x, y, pw, ph } = L;
  const edge = (ax, ay, bx, by) => wobble([[ax, ay], [bx, by]], ph / 40, ph * 0.006, rnd);
  const outline = [...edge(x, y, x + pw, y), ...edge(x + pw, y, x + pw, y + ph), ...edge(x + pw, y + ph, x, y + ph), ...edge(x, y + ph, x, y)];
  g.save();
  g.shadowColor = 'rgba(0,0,0,.55)'; g.shadowBlur = ph * 0.05; g.shadowOffsetY = ph * 0.015;
  g.beginPath(); outline.forEach(([px, py], i) => (i ? g.lineTo(px, py) : g.moveTo(px, py))); g.closePath();
  g.fillStyle = '#e9dfc4'; g.fill();
  g.restore();
  g.save(); g.clip();
  // damp stains and foxing
  for (let i = 0; i < 46; i++) {
    const cx = x + rnd() * pw, cy = y + rnd() * ph, r = ph * (0.04 + rnd() * 0.22);
    const s = g.createRadialGradient(cx, cy, 0, cx, cy, r);
    s.addColorStop(0, rnd() < 0.55 ? 'rgba(250,244,222,.3)' : 'rgba(168,136,86,.09)'); s.addColorStop(1, 'rgba(200,180,130,0)');
    g.fillStyle = s; g.fillRect(cx - r, cy - r, r * 2, r * 2);
  }
  // grain and fibres
  for (let i = 0; i < 2600; i++) {
    g.fillStyle = rnd() < 0.5 ? 'rgba(110,86,50,.16)' : 'rgba(255,250,230,.35)';
    g.fillRect(x + rnd() * pw, y + rnd() * ph, rnd() * 2.2 + 0.4, 0.8);
  }
  // fold of the notebook
  const fx = L.col.x - ph * 0.03;
  const fold = g.createLinearGradient(fx - ph * 0.03, 0, fx + ph * 0.03, 0);
  fold.addColorStop(0, 'rgba(120,94,56,0)'); fold.addColorStop(0.5, 'rgba(120,94,56,.2)'); fold.addColorStop(0.56, 'rgba(255,250,232,.3)'); fold.addColorStop(1, 'rgba(120,94,56,0)');
  g.fillStyle = fold; g.fillRect(fx - ph * 0.03, y, ph * 0.06, ph);
  // darkened edges
  const v = g.createRadialGradient(x + pw / 2, y + ph / 2, ph * 0.35, x + pw / 2, y + ph / 2, pw * 0.66);
  v.addColorStop(0, 'rgba(130,100,60,0)'); v.addColorStop(1, 'rgba(130,100,60,.3)');
  g.fillStyle = v; g.fillRect(x, y, pw, ph);
  g.restore();
}

/* ---------- the drawn land ---------- */
function land(g, L, data) {
  const rnd = seeded(11);
  const { cx, cy, r } = L.map;
  const R = data.radius || 60;
  const k = (r * 0.94) / R;
  const P = ([x, z]) => [cx + x * k, cy + z * k];
  const u = L.ph / 600; // pen unit
  g.lineCap = 'round'; g.lineJoin = 'round';

  // forest floor washes
  g.save(); g.globalCompositeOperation = 'multiply';
  for (let i = 0; i < 3; i++) { blob(g, cx, cy, r * (0.98 - i * 0.025), rnd, 0.045, 40); g.fillStyle = 'rgba(168,184,124,.2)'; g.fill(); }
  for (let i = 0; i < 40; i++) {
    const a = rnd() * TAU, d = Math.sqrt(rnd()) * r * 0.86;
    blob(g, cx + Math.cos(a) * d, cy + Math.sin(a) * d, r * (0.05 + rnd() * 0.1), rnd, 0.3);
    g.fillStyle = rnd() < 0.7 ? 'rgba(138,164,104,.14)' : 'rgba(205,172,104,.14)'; g.fill();
  }
  g.restore();

  const stream = (data.stream || []).map(P);
  const paths = (data.paths || []).map((p) => p.map(P));
  const pool = data.pool ? [...P(data.pool), data.pool[2] * k] : null;
  const cabin = data.cabin ? P(data.cabin) : null;

  // water
  if (stream.length > 1) {
    const s = wobble(stream, 14 * u, 2.6 * u, rnd);
    g.save(); g.globalCompositeOperation = 'multiply';
    for (const [wd, c] of [[13, 'rgba(120,170,188,.34)'], [7, 'rgba(84,140,172,.4)']]) { trace(g, s); g.strokeStyle = c; g.lineWidth = wd * u; g.stroke(); }
    g.restore();
    g.strokeStyle = 'rgba(44,76,96,.8)'; g.lineWidth = 1.1 * u;
    for (const side of [-1, 1]) {
      trace(g, s.map(([x, y], i) => {
        const a = s[Math.max(0, i - 1)], b = s[Math.min(s.length - 1, i + 1)], len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
        return [x - ((b[1] - a[1]) / len) * side * 5.6 * u + (rnd() - 0.5) * u, y + ((b[0] - a[0]) / len) * side * 5.6 * u + (rnd() - 0.5) * u];
      }));
      g.stroke();
    }
  }
  if (pool) {
    const [x, y, pr] = pool, rad = Math.max(pr, 8 * u);
    g.save(); g.globalCompositeOperation = 'multiply';
    blob(g, x, y, rad, rnd, 0.1, 16); g.fillStyle = 'rgba(92,148,178,.55)'; g.fill();
    g.restore();
    g.strokeStyle = 'rgba(44,76,96,.85)'; g.lineWidth = 1.3 * u; g.stroke();
    g.lineWidth = 0.8 * u;
    for (let i = 0; i < 5; i++) {
      const px = x + (rnd() - 0.5) * rad, py = y + (rnd() - 0.5) * rad;
      g.beginPath(); g.moveTo(px - 5 * u, py); g.quadraticCurveTo(px, py - 2.5 * u, px + 5 * u, py); g.stroke();
    }
  }

  // paths
  g.strokeStyle = 'rgba(112,76,40,.9)'; g.lineWidth = 1.8 * u; g.setLineDash([6 * u, 5 * u]);
  for (const p of paths) if (p.length > 1) { trace(g, wobble(p, 16 * u, 2.4 * u, rnd)); g.stroke(); }
  g.setLineDash([]);

  // cliffs: little crags with hatching on their shaded side
  const crags = [];
  for (const c of data.cliffs || []) {
    const [x, y] = P(c);
    if (crags.every(([a, b]) => Math.hypot(a - x, b - y) > 11 * u)) crags.push([x, y]);
  }
  crags.sort((a, b) => a[1] - b[1]);
  for (const [x, y] of crags) {
    const w = (8 + rnd() * 5) * u, h = (9 + rnd() * 6) * u;
    g.beginPath(); g.moveTo(x - w, y + h * 0.4); g.lineTo(x - w * 0.4, y - h * 0.35); g.lineTo(x - w * 0.1, y - h * 0.6); g.lineTo(x + w * 0.45, y - h * 0.15); g.lineTo(x + w, y + h * 0.4);
    g.fillStyle = '#d3c6a6'; g.fill();
    g.strokeStyle = INK; g.lineWidth = 1.2 * u; g.stroke();
    g.lineWidth = 0.7 * u;
    for (let i = 1; i <= 3; i++) { g.beginPath(); g.moveTo(x - w * 0.1 + i * w * 0.22, y - h * 0.45 + i * h * 0.14); g.lineTo(x - w * 0.22 + i * w * 0.22, y + h * 0.34); g.stroke(); }
  }

  // trees, north first so that southern crowns overlap them; thinned, and kept off water, paths and cabin
  const lines = [stream, ...paths];
  const clear = (x, y, tr) => {
    for (const line of lines) for (let i = 0; i < line.length - 1; i++) if (segDistance(x, y, line[i], line[i + 1]) < 7 * u + tr * 0.5) return false;
    if (pool && Math.hypot(x - pool[0], y - pool[1]) < pool[2] + tr * 0.7) return false;
    return !cabin || Math.hypot(x - cabin[0], y - cabin[1]) > 24 * u;
  };
  const cell = 12 * u, taken = new Map();
  const trees = [];
  for (const [tx, tz, tr = 1] of [...(data.trees || [])].sort((a, b) => (b[2] || 1) - (a[2] || 1))) {
    const [x, y] = P([tx, tz]);
    const rad = Math.max(4.5 * u, Math.min(14 * u, tr * k * 1.3));
    const gx = Math.floor(x / cell), gy = Math.floor(y / cell);
    let near = false;
    for (let i = -1; i <= 1 && !near; i++) for (let j = -1; j <= 1 && !near; j++) {
      near = (taken.get(`${gx + i},${gy + j}`) || []).some(([a, b]) => Math.hypot(a - x, b - y) < cell);
    }
    if (near || !clear(x, y, rad)) continue;
    const key = `${gx},${gy}`;
    taken.set(key, [...(taken.get(key) || []), [x, y]]);
    trees.push([x, y, rad]);
  }
  trees.sort((a, b) => a[1] - b[1]);
  const greens = ['rgba(92,126,78,.62)', 'rgba(116,142,80,.6)', 'rgba(70,112,90,.6)', 'rgba(152,148,78,.52)'];
  for (const [x, y, tr] of trees) {
    g.strokeStyle = 'rgba(59,47,34,.85)'; g.lineWidth = 1 * u;
    g.beginPath(); g.moveTo(x, y + tr * 0.4); g.lineTo(x + (rnd() - 0.5) * u, y + tr * 1.35); g.stroke();
    blob(g, x + (rnd() - 0.5) * 3 * u, y + (rnd() - 0.5) * 3 * u, tr * 1.08, rnd, 0.22, 9);
    g.fillStyle = greens[(rnd() * greens.length) | 0]; g.fill();
    // scalloped crown outline, left open on the lit side
    const n = 6 + ((tr / u / 4) | 0), start = rnd() * 0.8 - 0.4;
    g.beginPath();
    for (let i = 0; i < n - 1; i++) {
      const a = start + (i / n) * TAU, b = start + ((i + 1) / n) * TAU, m = (a + b) / 2;
      if (!i) g.moveTo(x + Math.cos(a) * tr, y + Math.sin(a) * tr);
      g.quadraticCurveTo(x + Math.cos(m) * tr * 1.34, y + Math.sin(m) * tr * 1.34, x + Math.cos(b) * tr, y + Math.sin(b) * tr);
    }
    g.stroke();
  }

  if (cabin) {
    const [x, y] = cabin, s = 1.25 * u;
    g.save(); g.translate(x, y); g.scale(s, s);
    g.strokeStyle = INK; g.lineWidth = 1.2;
    const poly = (pts, fill) => { g.beginPath(); pts.forEach(([a, b], i) => (i ? g.lineTo(a, b) : g.moveTo(a, b))); g.closePath(); g.fillStyle = fill; g.fill(); g.stroke(); };
    poly([[5, -10], [5, -15], [9, -15], [9, -7]], '#b9a37c');
    poly([[-11, -2], [11, -2], [11, 10], [-11, 10]], '#d9b985');
    poly([[-15, -1], [0, -14], [15, -1]], '#a5553a');
    poly([[-3, 10], [-3, 2], [3, 2], [3, 10]], '#5f3f26');
    g.lineWidth = 0.7;
    for (const h of [1.5, 5.5]) { g.beginPath(); g.moveTo(-10, h); g.lineTo(-5, h); g.moveTo(5, h); g.lineTo(10, h); g.stroke(); }
    g.beginPath(); g.moveTo(8, -17); g.bezierCurveTo(13, -20, 5, -23, 11, -26); g.stroke();
    g.restore();
    halo(g, 'la cabane', x, y + 24 * s, `italic ${Math.round(15 * u)}px ${DISPLAY}`);
  }

}

function rose(g, L) {
  const { cx, cy, r } = L.map, u = L.ph / 600;
  g.save(); g.translate(cx + r * 0.86, cy - r * 0.84); g.scale(u, u);
  g.beginPath(); g.arc(0, -8, 38, 0, TAU); g.fillStyle = 'rgba(233,223,196,.82)'; g.fill();
  g.strokeStyle = INK; g.fillStyle = INK; g.lineWidth = 1;
  g.beginPath(); g.arc(0, 0, 15, 0, TAU); g.stroke();
  for (let i = 0; i < 4; i++) {
    g.save(); g.rotate((i * Math.PI) / 2);
    g.beginPath(); g.moveTo(0, -24); g.lineTo(4, -4); g.lineTo(0, 0); g.closePath(); g.fill();
    g.beginPath(); g.moveTo(0, -24); g.lineTo(-4, -4); g.lineTo(0, 0); g.closePath(); g.stroke();
    g.restore();
  }
  g.font = `20px ${DISPLAY}`; g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.fillText('N', 0, -29);
  g.restore();
}

// Ink text with a paper-coloured halo so it stays readable over the drawing.
function halo(g, text, x, y, font, color = INK, align = 'center') {
  g.save();
  g.font = font; g.textAlign = align; g.textBaseline = 'middle';
  g.lineJoin = 'round'; g.lineWidth = 3.5; g.strokeStyle = 'rgba(236,227,201,.94)';
  g.strokeText(text, x, y);
  g.fillStyle = color; g.fillText(text, x, y);
  g.restore();
}

function arrow(g, x, y, angle, u) {
  g.save(); g.translate(x, y); g.rotate(angle); g.scale(u, u);
  g.beginPath(); g.moveTo(0, -13); g.lineTo(9, 9); g.quadraticCurveTo(3, 4, 0, 4.5); g.quadraticCurveTo(-3, 4, -9, 9); g.closePath();
  g.lineJoin = 'round';
  g.strokeStyle = 'rgba(240,232,208,.95)'; g.lineWidth = 5; g.stroke();
  g.fillStyle = '#c4561f'; g.fill();
  g.strokeStyle = INK; g.lineWidth = 1.3; g.stroke();
  g.restore();
}

function column(g, L) {
  const { col, y, ph } = L;
  const u = ph / 600;
  const x = col.x + 4 * u;
  let at = y + ph * 0.09;
  g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
  g.font = `italic ${Math.round(34 * u)}px ${DISPLAY}`;
  g.fillText('La vieille', x, at); g.fillText('forêt', x + 22 * u, (at += 34 * u));
  g.strokeStyle = SEPIA; g.lineWidth = 1.4 * u; g.lineCap = 'round';
  g.beginPath(); g.moveTo(x, at + 14 * u); g.bezierCurveTo(x + col.w * 0.3, at + 9 * u, x + col.w * 0.55, at + 19 * u, x + col.w * 0.86, at + 12 * u); g.stroke();

  // legend
  at = y + ph * 0.40;
  const row = (label, icon) => {
    g.save(); icon(x + 14 * u, at); g.restore();
    g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'middle';
    g.font = `${Math.round(16 * u)}px ${TEXT}`; g.fillText(label, x + 40 * u, at);
    at += 33 * u;
  };
  const line = (ix, iy, color, width, dash = []) => {
    g.strokeStyle = color; g.lineWidth = width * u; g.setLineDash(dash.map((d) => d * u));
    g.beginPath(); g.moveTo(ix - 13 * u, iy + 2 * u); g.quadraticCurveTo(ix, iy - 6 * u, ix + 13 * u, iy); g.stroke();
  };
  row('toi', (ix, iy) => arrow(g, ix, iy, 0.5, u));
  row('fleur réveillée', (ix, iy) => drawFlower(g, 'coneflower', 'awake', ix, iy, 0.62 * u));
  row('fleur aperçue', (ix, iy) => drawFlower(g, 'coneflower', 'seen', ix, iy, 0.66 * u));
  row('sentier', (ix, iy) => line(ix, iy, '#704c28', 1.8, [6, 5]));
  row('ruisseau', (ix, iy) => line(ix, iy, 'rgba(84,140,172,.85)', 6));

}

// Where the player asked to go: a ring in ink around the place, and a needle.
function pinMark(g, x, y, u) {
  g.save(); g.translate(x, y); g.scale(u, u); g.lineCap = 'round';
  g.strokeStyle = 'rgba(240,232,208,.95)'; g.lineWidth = 5; g.beginPath(); g.ellipse(0, 0, 9, 5, 0, 0, TAU); g.stroke();
  g.strokeStyle = '#a63a2a'; g.lineWidth = 1.8; g.beginPath(); g.ellipse(0, 0, 9, 5, 0, 0, TAU); g.stroke();
  g.beginPath(); g.moveTo(0, 0); g.lineTo(3, -20); g.strokeStyle = INK; g.lineWidth = 1.6; g.stroke();
  g.beginPath(); g.arc(3.6, -23, 5.4, 0, TAU); g.fillStyle = '#b8432f'; g.fill(); g.strokeStyle = INK; g.lineWidth = 1.2; g.stroke();
  g.beginPath(); g.arc(2, -24.6, 1.4, 0, TAU); g.fillStyle = 'rgba(255,240,220,.85)'; g.fill();
  g.restore();
}

const MAX_ZOOM = 4;

/** @param on.select called with {x, z} or {index} when a place is clicked, null when the pin is taken away; on.close asks to fold the map */
export function createMap(parent, on = {}) {
  const el = document.createElement('div');
  el.className = 'map';
  el.setAttribute('role', 'dialog');
  el.setAttribute('aria-label', 'Carte de la forêt');
  el.setAttribute('aria-hidden', 'true');
  el.inert = true;
  const base = document.createElement('canvas');
  const live = document.createElement('canvas');
  const tools = document.createElement('div');
  tools.className = 'map-tools';
  tools.innerHTML = `
    <p>Molette pour zoomer, glisser pour déplacer. Clique une fleur ou un endroit pour t’y faire guider.</p>
    <div><button type="button" data-map="in" aria-label="Zoomer">+</button><button type="button" data-map="out" aria-label="Dézoomer">−</button><button type="button" data-map="me">Me trouver</button></div>
    <button type="button" data-map="close">Fermer <kbd>Tab</kbd></button>`;
  const tip = document.createElement('div');
  tip.className = 'map-tip';
  el.append(base, live, tools, tip);
  parent.appendChild(el);

  let data = null;
  let state = { player: null, flowers: [] };
  let L = null;
  let sheet = null;    // the land, painted at twice the screen size
  let open = false;
  let dirty = true;    // the page needs repainting
  let signature = '';
  let paintTimer = 0;
  const view = { z: 1, x: 0, y: 0, tz: 1, tx: 0, ty: 0 };   // current and wanted zoom and centre (page pixels from the middle of the land)
  let hover = null, drag = null, raf = 0;

  function paint() {
    const w = innerWidth, h = innerHeight;
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    if (!dirty && L && L.w === w && L.h === h && L.dpr === dpr) return;
    L = { ...layout(w, h), dpr };
    for (const c of [base, live]) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    const g = base.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    paper(g, L, seeded(3));
    column(g, L);
    if (data) {
      const side = L.map.r * 2, k = Math.min(dpr * 2, 2600 / side);
      sheet = document.createElement('canvas'); sheet.width = sheet.height = Math.round(side * k);
      const t = sheet.getContext('2d'); t.setTransform(k, 0, 0, k, 0, 0);
      land(t, { ph: L.ph, map: { cx: L.map.r, cy: L.map.r, r: L.map.r } }, data);
    }
    const u = L.ph / 600;
    Object.assign(tools.style, { left: `${L.col.x + 4 * u}px`, top: `${L.y + L.ph * 0.68}px`, width: `${L.col.w}px`, fontSize: `${15 * u}px` });
    dirty = false;
    signature = '';
  }

  const scale = () => (L.map.r * 0.94) / (data?.radius || 60);
  const toPage = (x, z) => [L.map.cx + (x * scale() - view.x) * view.z, L.map.cy + (z * scale() - view.y) * view.z];
  const toWorld = (px, py) => [((px - L.map.cx) / view.z + view.x) / scale(), ((py - L.map.cy) / view.z + view.y) / scale()];
  const clampView = () => { view.tz = Math.max(1, Math.min(MAX_ZOOM, view.tz)); const m = L.map.r * (1 - 1 / view.tz); view.tx = Math.max(-m, Math.min(m, view.tx)); view.ty = Math.max(-m, Math.min(m, view.ty)); };
  const visible = () => (state.flowers || []).map((f, index) => ({ ...f, index })).filter((f) => f.state === 'awake' || f.state === 'seen');
  const inside = (px, py) => Math.abs(px - L.map.cx) < L.map.r && Math.abs(py - L.map.cy) < L.map.r;

  function drawLive() {
    if (!open || !L) return;
    const { flowers = [], player, pin } = state;
    const { cx, cy, r } = L.map;
    const u = L.ph / 600;
    const shown = visible();
    const me = player ? toPage(player.x, player.z) : null;
    const next = `${shown.map((f) => `${f.state}${f.species}${f.label}${Math.round(f.x)},${Math.round(f.z)}`).join('|')}#${flowers.length}#${me ? `${Math.round(me[0] * 2)},${Math.round(me[1] * 2)},${Math.round(player.yaw * 40)}` : ''}#${view.z.toFixed(3)},${view.x.toFixed(1)},${view.y.toFixed(1)}#${pin ? `${pin.x},${pin.z}` : ''}#${hover?.index}`;
    if (next === signature) return;
    signature = next;
    const g = live.getContext('2d');
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, live.width, live.height);
    g.setTransform(L.dpr, 0, 0, L.dpr, 0, 0);
    g.save();
    g.beginPath(); g.rect(cx - r, cy - r, r * 2, r * 2); g.clip();
    if (sheet) { const s = r * 2 * view.z; g.imageSmoothingQuality = 'high'; g.drawImage(sheet, cx - r * view.z - view.x * view.z, cy - r * view.z - view.y * view.z, s, s); }
    const grow = 1 + (view.z - 1) * 0.16;   // symbols grow a little, never as much as the land

    const spots = shown.map((f) => ({ f, p: toPage(f.x, f.z) }));
    for (const { p: [x, y] } of spots) { // a patch of bare paper under each flower
      const q = 22 * u * grow, glow = g.createRadialGradient(x, y, 0, x, y, q);
      glow.addColorStop(0.35, 'rgba(240,232,208,.95)'); glow.addColorStop(1, 'rgba(240,232,208,0)');
      g.fillStyle = glow; g.fillRect(x - q, y - q, q * 2, q * 2);
    }
    for (const { f, p } of spots) {
      if (hover?.index === f.index) { g.strokeStyle = '#a63a2a'; g.lineWidth = 1.6 * u; g.beginPath(); g.arc(p[0], p[1], 17 * u * grow, 0, TAU); g.stroke(); }
      drawFlower(g, speciesId(f.species), f.state, p[0], p[1], 0.82 * u * grow);
    }

    // Labels of awake flowers: first free side among below, above, right, left.
    const size = Math.round(14.5 * u);
    const font = `italic ${size}px ${DISPLAY}`;
    const o = 14 * u * grow;
    const boxes = spots.map(({ p }) => [p[0] - o, p[1] - o, p[0] + o, p[1] + o + 2 * u]);
    const cost = (b) => boxes.reduce((s, q) => s + Math.max(0, Math.min(b[2], q[2]) - Math.max(b[0], q[0])) * Math.max(0, Math.min(b[3], q[3]) - Math.max(b[1], q[1])), 0)
      + 40 * (Math.max(0, cx - r - b[0]) + Math.max(0, b[2] - cx - r));
    g.font = font;
    for (const { f, p: [x, y] } of spots) {
      if (f.state !== 'awake') continue;
      const text = f.label || SPECIES[speciesId(f.species)].name;
      const w = g.measureText(text).width;
      const options = [[x, y + o + 10 * u], [x, y - o - 9 * u], [x + o + 3 * u + w / 2, y], [x - o - 3 * u - w / 2, y], [x, y + o + 25 * u], [x, y - o - 24 * u]]
        .map(([tx, ty]) => ({ tx, ty, b: [tx - w / 2, ty - size / 2, tx + w / 2, ty + size / 2] }));
      const best = options.reduce((a, q) => (cost(q.b) < cost(a.b) ? q : a));
      boxes.push(best.b);
      halo(g, text, best.tx, best.ty, font);
    }
    if (pin) pinMark(g, ...toPage(pin.x, pin.z), 1.1 * u);
    if (me) arrow(g, me[0], me[1], Math.PI - (player.yaw || 0), 1.15 * u);
    if (view.z < 1.05) rose(g, L);
    g.restore();

    if (flowers.length) {
      const awake = flowers.filter((f) => f.state === 'awake').length;
      const tx = L.col.x + 4 * u, ty = L.y + L.ph * 0.27;
      g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
      g.font = `${Math.round(17 * u)}px ${TEXT}`;
      g.fillText(`${awake} fleur${awake > 1 ? 's' : ''} réveillée${awake > 1 ? 's' : ''}`, tx, ty);
      g.fillStyle = SEPIA;
      g.fillText(`sur ${flowers.length}`, tx, ty + 23 * u);
    }
  }

  /* ---------- mouse ---------- */
  function animate() {
    raf = 0; if (!open) return;
    const ease = drag ? 1 : 0.24; let moving = false;
    for (const [a, b] of [['z', 'tz'], ['x', 'tx'], ['y', 'ty']]) { const d = view[b] - view[a]; view[a] = Math.abs(d) < 0.002 ? view[b] : view[a] + d * ease; moving ||= view[a] !== view[b]; }
    drawLive(); if (moving) raf = requestAnimationFrame(animate);
  }
  const wake = () => { raf ||= requestAnimationFrame(animate); };
  function zoom(f, px = L.map.cx, py = L.map.cy) { // the point under the mouse stays under the mouse
    const dx = px - L.map.cx, dy = py - L.map.cy, wx = view.tx + dx / view.tz, wy = view.ty + dy / view.tz;
    view.tz = Math.max(1, Math.min(MAX_ZOOM, view.tz * f)); view.tx = wx - dx / view.tz; view.ty = wy - dy / view.tz; clampView(); wake();
  }
  function flowerAt(px, py) {
    let best = null, bd = 18 * (L.ph / 600) * (1 + (view.z - 1) * 0.16);
    if (inside(px, py)) for (const f of visible()) { const [x, y] = toPage(f.x, f.z), d = Math.hypot(x - px, y - py); if (d < bd) { bd = d; best = f; } }
    return best;
  }
  function point(e) {
    hover = drag?.moved ? null : flowerAt(e.clientX, e.clientY);
    const on = inside(e.clientX, e.clientY);
    live.style.cursor = drag?.moved ? 'grabbing' : hover ? 'pointer' : on ? 'crosshair' : 'default';
    tip.classList.toggle('is-on', !!hover);
    if (hover) {
      const p = state.player, m = p ? Math.round(Math.hypot(hover.x - p.x, hover.z - p.z)) : 0;
      tip.innerHTML = '<strong></strong><span></span>';
      tip.firstChild.textContent = SPECIES[speciesId(hover.species)].name; tip.lastChild.textContent = `${hover.label}, ${hover.state === 'awake' ? 'réveillée' : 'endormie'}, à ${m} m`;
      const [x, y] = toPage(hover.x, hover.z); tip.style.left = `${Math.min(Math.max(x, 120), innerWidth - 120)}px`; tip.style.top = `${y - 26 * (L.ph / 600)}px`;
    }
    wake();
  }
  live.addEventListener('wheel', (e) => { e.preventDefault(); if (inside(e.clientX, e.clientY)) { zoom(Math.exp(-Math.max(-120, Math.min(120, e.deltaY * (e.deltaMode ? 30 : 1))) * 0.0035), e.clientX, e.clientY); tip.classList.remove('is-on'); } }, { passive: false });
  live.addEventListener('pointerdown', (e) => { if (e.button || !inside(e.clientX, e.clientY)) return; drag = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty, moved: false }; try { live.setPointerCapture(e.pointerId); } catch { /* synthetic event */ } });
  live.addEventListener('pointermove', (e) => {
    if (drag) { const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (drag.moved || Math.hypot(dx, dy) > 5) { drag.moved = true; view.tx = drag.tx - dx / view.tz; view.ty = drag.ty - dy / view.tz; clampView(); } }
    point(e);
  });
  live.addEventListener('pointerup', (e) => {
    const d = drag; drag = null; if (!d || d.moved) { point(e); return; }
    const f = flowerAt(e.clientX, e.clientY), pin = state.pin && toPage(state.pin.x, state.pin.z);
    if (pin && Math.hypot(pin[0] - e.clientX, pin[1] - 10 - e.clientY) < 20) { on.select?.(null); return; }
    if (f) { if (f.state !== 'awake') on.select?.({ index: f.index }); return; }
    const [x, z] = toWorld(e.clientX, e.clientY); if (Math.hypot(x, z) < (data?.radius || 60) - 2) on.select?.({ x, z });
  });
  live.addEventListener('pointercancel', () => { drag = null; });
  live.addEventListener('pointerleave', () => { hover = null; tip.classList.remove('is-on'); wake(); });
  tools.addEventListener('click', (e) => {
    const act = e.target.closest('[data-map]')?.dataset.map; if (!act) return; e.target.closest('button').blur();
    if (act === 'in') zoom(1.6); else if (act === 'out') zoom(1 / 1.6); else if (act === 'close') on.close?.();
    else if (state.player) { view.tz = Math.max(view.tz, 2.2); view.tx = state.player.x * scale(); view.ty = state.player.z * scale(); clampView(); wake(); }
  });

  const refresh = () => { paint(); clampView(); drawLive(); };
  // Paint ahead of time (while loading) so that the first opening does not stutter.
  const schedule = () => { clearTimeout(paintTimer); paintTimer = setTimeout(() => (open ? refresh() : paint()), open ? 0 : 60); };
  const onResize = () => { if (open) refresh(); };
  addEventListener('resize', onResize);
  // Canvas text needs the fonts to be in memory.
  Promise.all([document.fonts?.load(`italic 20px ${DISPLAY}`), document.fonts?.load(`20px ${DISPLAY}`), document.fonts?.load(`16px ${TEXT}`)])
    .then(() => { dirty = true; if (data || open) schedule(); }).catch(() => {});

  return {
    setData(d) { data = d; dirty = true; schedule(); },
    show(on) {
      if (on === open) return;
      open = on;
      el.classList.toggle('is-open', on);
      el.inert = !on;
      el.setAttribute('aria-hidden', String(!on));
      if (on) { signature = ''; hover = drag = null; tip.classList.remove('is-on'); Object.assign(view, { z: 1, x: 0, y: 0, tz: 1, tx: 0, ty: 0 }); refresh(); }
    },
    update(s) { if (s) state = s; if (!raf) drawLive(); },
    get open() { return open; },
    get view() { return { ...view, toPage }; },
    dispose() { removeEventListener('resize', onResize); clearTimeout(paintTimer); cancelAnimationFrame(raf); el.remove(); },
  };
}
