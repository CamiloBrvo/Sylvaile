// The naturalist's map: a notebook page in ink and watercolour, drawn on two canvases.
// The page (paper, forest, water, paths) is painted once per data set and window size;
// only the flowers and the player are redrawn, and only when they move.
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

  // compass rose
  g.save(); g.translate(cx + r * 0.86, cy - r * 0.84); g.scale(u, u);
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
  at = y + ph * 0.45;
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

  g.fillStyle = SEPIA; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
  g.font = `italic ${Math.round(18 * u)}px ${DISPLAY}`;
  g.fillText('Tab : fermer', x, y + ph * 0.93);
}

export function createMap(parent) {
  const el = document.createElement('div');
  el.className = 'map';
  el.setAttribute('role', 'img');
  el.setAttribute('aria-label', 'Carte de la forêt. Tab : fermer.');
  el.setAttribute('aria-hidden', 'true');
  const base = document.createElement('canvas');
  const live = document.createElement('canvas');
  el.append(base, live);
  parent.appendChild(el);

  let data = null;
  let state = { player: null, flowers: [] };
  let L = null;
  let open = false;
  let dirty = true;    // the page needs repainting
  let signature = '';
  let paintTimer = 0;

  function paint() {
    const w = innerWidth, h = innerHeight;
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    if (!dirty && L && L.w === w && L.h === h && L.dpr === dpr) return;
    L = { ...layout(w, h), dpr };
    for (const c of [base, live]) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    const g = base.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    paper(g, L, seeded(3));
    if (data) land(g, L, data);
    column(g, L);
    dirty = false;
    signature = '';
  }

  function drawLive() {
    if (!open || !L) return;
    const { flowers = [], player } = state;
    const { cx, cy, r } = L.map;
    const u = L.ph / 600;
    const k = (r * 0.94) / (data?.radius || 60);
    const at = (x, z) => [cx + x * k, cy + z * k];
    const shown = flowers.filter((f) => f.state === 'awake' || f.state === 'seen');
    const me = player ? at(player.x, player.z) : null;
    const next = `${shown.map((f) => `${f.state}${f.species}${f.label}${Math.round(f.x)},${Math.round(f.z)}`).join('|')}#${flowers.length}#${me ? `${Math.round(me[0] * 2)},${Math.round(me[1] * 2)},${Math.round(player.yaw * 40)}` : ''}`;
    if (next === signature) return;
    signature = next;
    const g = live.getContext('2d');
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, live.width, live.height);
    g.setTransform(L.dpr, 0, 0, L.dpr, 0, 0);

    const spots = shown.map((f) => ({ f, p: at(f.x, f.z) }));
    for (const { p: [x, y] } of spots) { // a patch of bare paper under each flower
      const glow = g.createRadialGradient(x, y, 0, x, y, 22 * u);
      glow.addColorStop(0.35, 'rgba(240,232,208,.95)'); glow.addColorStop(1, 'rgba(240,232,208,0)');
      g.fillStyle = glow; g.fillRect(x - 22 * u, y - 22 * u, 44 * u, 44 * u);
    }
    for (const { f, p } of spots) drawFlower(g, speciesId(f.species), f.state, p[0], p[1], 0.82 * u);

    // Labels of awake flowers: first free side among below, above, right, left.
    const size = Math.round(14.5 * u);
    const font = `italic ${size}px ${DISPLAY}`;
    const boxes = spots.map(({ p }) => [p[0] - 14 * u, p[1] - 14 * u, p[0] + 14 * u, p[1] + 16 * u]);
    const cost = (b) => boxes.reduce((s, o) => s + Math.max(0, Math.min(b[2], o[2]) - Math.max(b[0], o[0])) * Math.max(0, Math.min(b[3], o[3]) - Math.max(b[1], o[1])), 0);
    g.font = font;
    for (const { f, p: [x, y] } of spots) {
      if (f.state !== 'awake') continue;
      const text = f.label || SPECIES[speciesId(f.species)].name;
      const w = g.measureText(text).width;
      const options = [[x, y + 24 * u], [x, y - 23 * u], [x + 17 * u + w / 2, y], [x - 17 * u - w / 2, y], [x, y + 39 * u], [x, y - 38 * u]]
        .map(([tx, ty]) => ({ tx, ty, b: [tx - w / 2, ty - size / 2, tx + w / 2, ty + size / 2] }));
      const best = options.reduce((a, o) => (cost(o.b) < cost(a.b) ? o : a));
      boxes.push(best.b);
      halo(g, text, best.tx, best.ty, font);
    }
    if (me) arrow(g, me[0], me[1], Math.PI - (player.yaw || 0), 1.15 * u);

    if (flowers.length) {
      const awake = flowers.filter((f) => f.state === 'awake').length;
      const tx = L.col.x + 4 * u, ty = L.y + L.ph * 0.29;
      g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
      g.font = `${Math.round(17 * u)}px ${TEXT}`;
      g.fillText(`${awake} fleur${awake > 1 ? 's' : ''} réveillée${awake > 1 ? 's' : ''}`, tx, ty);
      g.fillStyle = SEPIA;
      g.fillText(`sur ${flowers.length}`, tx, ty + 23 * u);
    }
  }

  const refresh = () => { paint(); drawLive(); };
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
      el.setAttribute('aria-hidden', String(!on));
      if (on) { signature = ''; refresh(); }
    },
    update(s) { if (s) state = s; drawLive(); },
    get open() { return open; },
    dispose() { removeEventListener('resize', onResize); clearTimeout(paintTimer); el.remove(); },
  };
}
