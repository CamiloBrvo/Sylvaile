// Where the twelve sleeping flowers grow: drawn again for every game, always on spots the butterfly can reach and land on.
import * as THREE from 'three';
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), UP = V(0, 1, 0), DOWN = V(0, -1, 0);

export const seeded = s => () => { s = (s + 0x6d2b79f5) >>> 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

// [x, z, reach, name] : a flower is named after the closest landmark around it
const PLACES = [[4, 9, 12, 'La clairière'], [16.5, 4.2, 8, 'La stèle ancienne'], [-8.5, -9.5, 8, 'Le rocher du ruisseau'], [4, -45, 12, 'Le bassin de la cascade'], [31, -19, 11, 'L’arche des racines'],
  [37, 25, 11, 'Le grand rocher'], [-58, -22, 18, 'La grande prairie'], [66, 19, 14, 'Le jardin de la cabane'], [9, -76, 20, 'Le plateau de la source'], [66, -44, 14, 'Les rochers de l’est'], [-32, 25.5, 13, 'Le ruisseau du couchant']];
const WIND = ['du nord', 'du nord-est', 'de l’est', 'du sud-est', 'du sud', 'du sud-ouest', 'de l’ouest', 'du nord-ouest'];

export function pickSites(W, layout, seed, count = 12) {
  const rnd = seeded(seed), R = layout.radius - 7, out = [], [cx, cz] = layout.cabin, d2 = (a, x, z) => Math.hypot(a.x - x, a.z - z);
  const line = (l, x, z) => l.reduce((m, [a, b]) => Math.min(m, Math.hypot(a - x, b - z)), 1e9);
  const name = (x, z, used) => {
    const near = PLACES.map(p => [Math.hypot(p[0] - x, p[1] - z) / p[2], p[3]]).filter(p => p[0] < 1).sort((a, b) => a[0] - b[0]).map(p => p[1]); const dir = WIND[Math.round(Math.atan2(x, -z) / (Math.PI / 4) + 8) % 8];
    if (line(layout.stream, x, z) < 7) near.push('Le bord du ruisseau'); if (Math.min(...layout.paths.map(p => line(p, x, z))) < 5) near.push(`Le sentier ${dir}`); near.push(`Le bois ${dir}`, `Les fougères ${dir}`, `Le sous-bois ${dir}`, `Les mousses ${dir}`);
    return near.find(n => !used.has(n)) ?? near.at(-1); };
  const open = (p, w = 1.25) => { for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; if (W.raycast(p, V(Math.cos(a), 0, Math.sin(a)), w)) return false; } return true; };
  const flat = (x, z) => { const y = W.sample(x, z); for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) if (Math.abs(W.sample(x + a, z + b) - y) > .38) return false; return true; };
  const dry = (x, z) => { for (const [a, b] of [[0, 0], [1.2, 0], [-1.2, 0], [0, 1.2], [0, -1.2]]) if (W.water.at(x + a, z + b) > -90) return false; return true; };
  const tests = {
    ground() { const a = rnd() * 6.283, r = Math.sqrt(rnd()) * R, x = Math.cos(a) * r, z = Math.sin(a) * r; if (Math.hypot(x - cx, z - cz) < 10 || Math.hypot(x - layout.menu[0], z - layout.menu[1]) < 4 || Math.hypot(x - layout.spawn[0], z - layout.spawn[1]) < 6 || !flat(x, z) || !dry(x, z)) return null;
      const y = W.sample(x, z), h = W.raycast(V(x, y + 4.5, z), DOWN, 6); if (!h || h.kind !== 0 || !open(V(x, y + .7, z)) || !open(V(x, y + 1.9, z), 1.5)) return null; return { x, z, y: h.point.y, normal: h.normal }; },
    rock() { const L = this.rocks ??= ['rock_boulder_a', 'rock_boulder_b', 'rock_boulder_c', 'rock_boulder_d', 'rock_slab_a', 'rock_slab_b'].flatMap(n => layout.objects[n] ?? []).filter(o => Math.hypot(o[0], o[2]) < R && o[4] > .7); const o = L[Math.floor(rnd() * L.length)], x = o[0] + (rnd() - .5) * 1.4, z = o[2] + (rnd() - .5) * 1.4;
      const g = W.sample(x, z), h = W.raycast(V(x, g + 6, z), DOWN, 7); if (!h || h.kind !== W.rockKind || h.normal.y < .86 || h.point.y - g < .6 || h.point.y - g > 4) return null; const p = h.point.clone().add(V(0, .5, 0)); if (W.raycast(p, UP, 4) || !open(p.add(V(0, .9, 0)))) return null; return { x, z, y: h.point.y, normal: h.normal }; },
    water() { let x, z; if (rnd() < .6) { const [px, pz, pr] = layout.pool, a = rnd() * 6.283, r = Math.sqrt(rnd()) * pr * .75; x = px + Math.cos(a) * r; z = pz + Math.sin(a) * r; } else { const s = layout.stream[Math.floor(rnd() * layout.stream.length)]; x = s[0] + (rnd() - .5) * 3; z = s[1] + (rnd() - .5) * 3; }
      if (Math.hypot(x, z) > R || W.water.at(x, z) !== W.water.level || W.sample(x, z) > W.water.level - .12 || Math.hypot(x - layout.objects.cliff_b[0][0], z - layout.objects.cliff_b[0][2]) < 5) return null; const p = V(x, W.water.level + .3, z); if (W.raycast(p, UP, 3) || !open(p)) return null; return { x, z, y: W.water.level, normal: UP.clone() }; } };
  const bag = []; const species = () => { if (!bag.length) { bag.push('coneflower', 'poppy', 'sunflower', 'coneflower', 'poppy', 'sunflower'); for (let i = bag.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [bag[i], bag[j]] = [bag[j], bag[i]]; } } return bag.pop(); };
  /** Several valid candidates, keep the one farthest from the flowers already placed: the whole forest is worth visiting. */
  const add = (kind, sp, ok = () => true, tries = 1600) => { let best = null, bs = -1, n = 0; for (let i = 0; i < tries && n < 9; i++) { const c = tests[kind](); if (!c || !ok(c)) continue; n++; const s = Math.min(60, ...out.map(o => d2(o, c.x, c.z))) * (.75 + rnd() * .5); if (s > bs) { bs = s; best = c; } } if (best && bs > 5) out.push({ ...best, kind, species: sp }); return !!best; };
  if (W.anchor.flower) out.push({ kind: 'pot', x: W.anchor.flower.x, z: W.anchor.flower.z, y: W.anchor.flower.y, normal: UP.clone(), species: rnd() < .5 ? 'poppy' : 'coneflower' });
  add('ground', species(), c => { const D = Math.hypot(c.x - layout.spawn[0], c.z - layout.spawn[1]); return D > 9 && D < 20; }, 9000);   // a first flower close to the start
  for (let i = 0, n = 1 + (rnd() < .5); i < n; i++) add('water', 'waterlily'); for (let i = 0, n = 2 + (rnd() < .5); i < n; i++) add('rock', rnd() < .5 ? 'coneflower' : 'poppy');
  for (let guard = 0; out.length < count && guard < 60; guard++) add('ground', species());
  const used = new Set(); for (const s of out) { s.label = s.kind === 'pot' ? 'L’intérieur de la cabane' : name(s.x, s.z, used); used.add(s.label); } return out.slice(0, count);
}
