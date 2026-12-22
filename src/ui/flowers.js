// The four flower species, drawn by hand. One description feeds both the SVG icons of the HUD and the
// canvas glyphs of the map. Origin = base of the flower head, y grows downwards.
// petals: [closed angle, open angle, inner?] in degrees, 0 = straight up.
const ring = (n) => Array.from({ length: n }, (_, i) => {
  const o = -180 + ((i + 0.5) * 360) / n;
  return [Math.round(o * 0.17), Math.round(o * 10) / 10, i % 2 === 1];
});

export const SPECIES = {
  coneflower: {
    name: 'Échinacée',
    colors: { petal: '#ee92b6', inner: '#ee92b6', heart: '#d9761f', seed: '#ffd27a', tip: '#b98a9a' },
    petal: 'M0 0C-3.6 -4 -4 -13.5 -1.3 -18.5Q0 -17 1.3 -18.5C4 -13.5 3.6 -4 0 0Z',
    petals: [[-24, -100], [24, 100], [-16, -125], [16, 125], [-9, -150], [9, 150], [0, 180]],
    heart: 'M-6 2C-7 -6 -3.5 -9.5 0 -9.5S7 -6 6 2Q0 4.5 -6 2Z',
    seeds: [[-2.6, -4], [1.4, -6], [2.8, -1.8], [-0.6, -0.8]],
  },
  poppy: {
    name: 'Coquelicot',
    colors: { petal: '#d8452f', inner: '#ee6b42', heart: '#2a2233', seed: '#d9cfa8', tip: '#d8452f' },
    petal: 'M0 1C-8 0 -13.5 -8.5 -11 -13.5C-8.5 -18 -3.5 -16.5 -.5 -15C2.5 -18 8.5 -17 10.5 -13C12.8 -8 8 0 0 1Z',
    petals: [[-5, -74], [5, 74], [-2, -24, true], [2, 27, true]],
    heart: 'M-4.6 -1.2C-4.8 -5.4 -2.4 -7.2 .2 -7.1S4.9 -5 4.6 -1.4C4.3 1.6 2 2.4 0 2.4S-4.4 1.8 -4.6 -1.2Z',
    seeds: [[-6, -4.6], [-3.2, -9], [1, -10], [4.8, -7.8], [6.4, -3.4], [0, -3]],
  },
  sunflower: {
    name: 'Tournesol',
    colors: { petal: '#f4bd33', inner: '#e59a1f', heart: '#5f3b1d', seed: '#d99a3c', tip: '#e0b23a' },
    petal: 'M0 -3C-3.5 -7.5 -3.4 -13.5 -.2 -19C3.2 -13.8 3.5 -7.5 0 -3Z',
    petals: ring(13),
    heart: 'M-6.8 -.2C-6.9 -4.2 -3.8 -6.9 .2 -6.8S6.9 -3.7 6.8 .2C6.7 4.3 3.6 6.8 -.2 6.7S-6.7 3.8 -6.8 -.2Z',
    seeds: [[-3, -2.4], [.6, -3.6], [3.4, -1], [-3.4, 1.6], [0, .4], [2.4, 2.8], [-.8, 3.6]],
  },
  waterlily: {
    name: 'Nénuphar',
    colors: { petal: '#f7eef0', inner: '#f2c9da', heart: '#f0b53c', seed: '#fff0b0', tip: '#efb9cf' },
    petal: 'M0 1C-5 -3.5 -4.8 -11.5 0 -18.5C4.8 -11.5 5 -3.5 0 1Z',
    petals: [[-9, -82], [9, 82], [-6, -55], [6, 55], [-3, -28], [3, 28], [0, 0], [-2, -42, true], [2, 42, true], [0, -13, true], [0, 15, true]],
    heart: 'M-5 1C-5.4 -2.8 -2.8 -4.4 0 -4.4S5.4 -2.8 5 1Q0 3.4 -5 1Z',
    seeds: [[-2.4, -1.6], [0, -2.6], [2.4, -1.6], [0, -.2]],
    pad: 'M1.5 9L8 3.5C14 4.5 18 7 18 10.5C18 15.5 10 18 0 18S-18 15.5 -18 10.5C-18 6 -10 3.5 -1 3.8Z',
  },
};
export const speciesId = (id) => (Object.hasOwn(SPECIES, id) ? id : 'coneflower');

export const BUD = {
  body: 'M0 -15C3 -10.5 6.8 -6.5 6 -1.5C5.4 2.5 2.6 4 0 4S-5.4 2.5 -6 -1.5C-6.8 -6.5 -3 -10.5 0 -15Z',
  tip: 'M0 -15C1.6 -12.6 3.3 -10.6 4.4 -8.6Q2.2 -10 0 -7.6Q-2.2 -10 -4.4 -8.6C-3.3 -10.6 -1.6 -12.6 0 -15Z',
  seam: 'M0 -7.6C1.3 -3.5 .8 0 0 4M-6 -1.5Q-3.5 1 -2.4 3.6M6 -1.5Q3.5 1 2.4 3.6',
};
export const STEM = 'M0 2C1.5 9 -1.5 14 0 21';

export function flowerSVG(cls = '', species = 'coneflower') {
  const id = speciesId(species);
  const s = SPECIES[id];
  const c = s.colors;
  const petals = s.petals.map(([shut, open, inner]) =>
    `<path class="petal${inner ? ' inner' : ''}" style="--c:${shut}deg;--o:${open}deg" d="${s.petal}"/>`).join('');
  return `<svg class="flower ${id} ${cls}" data-species="${id}" viewBox="-20 -19 40 41" aria-hidden="true" style="--petal:${c.petal};--inner:${c.inner};--heart:${c.heart};--seed:${c.seed};--tip:${c.tip}">
    ${s.pad ? `<path class="pad" d="${s.pad}"/>` : `<path class="stem" d="${STEM}"/>`}<g>${petals}</g>
    <g class="bud"><path class="bud-body" d="${BUD.body}"/><path class="bud-tip" d="${BUD.tip}"/><path class="bud-seam" d="${BUD.seam}"/></g>
    <path class="cone" d="${s.heart}"/>
    <g class="seeds">${s.seeds.map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".9"/>`).join('')}</g>
  </svg>`;
}

// Canvas version. state: 'awake' (open, in colour) or anything else (grey bud). u = canvas units per SVG unit.
export function drawFlower(g, species, state, x, y, u) {
  const s = SPECIES[speciesId(species)];
  const awake = state === 'awake';
  g.save();
  g.translate(x, y); g.scale(u, u); g.translate(0, 2);
  g.lineJoin = 'round'; g.lineCap = 'round';
  g.strokeStyle = '#3b2f22'; g.lineWidth = 1.1;
  const shape = (d, fill) => { const p = new Path2D(d); if (fill) { g.fillStyle = fill; g.fill(p); } g.stroke(p); };
  if (awake) {
    if (s.pad) shape(s.pad, 'rgba(96,128,84,.85)');
    for (const [, open, inner] of s.petals) {
      g.save(); g.rotate((open * Math.PI) / 180); shape(s.petal, inner ? s.colors.inner : s.colors.petal); g.restore();
    }
    shape(s.heart, s.colors.heart);
    g.fillStyle = s.colors.seed;
    for (const [sx, sy] of s.seeds) { g.beginPath(); g.arc(sx, sy, 0.9, 0, 7); g.fill(); }
  } else {
    g.translate(0, 2); g.scale(1.15, 1.15);
    g.strokeStyle = '#4c473e';
    g.stroke(new Path2D(STEM.replace('21', '14')));
    shape(BUD.body, '#aaa595');
    shape(BUD.tip, '#8d877a');
    g.stroke(new Path2D(BUD.seam));
  }
  g.restore();
}
