#!/usr/bin/env node
// check-flowers.mjs — validate public/models/flowers.glb against docs/CONTRACT.md (EXTENSION v3 / flowers.glb).
// Usage: node tools/check-flowers.mjs [path/to/flowers.glb]      Exit code 1 on any FAIL. WARN never fails the run.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const FILE = process.argv[2] ? path.resolve(process.argv[2]) : path.join(ROOT, 'public/models/flowers.glb');
const MAX_BYTES = 12 * 1024 * 1024, MAX_TEX = 2048, DEGENERATE_AREA = 1e-10;
const MIN_PAD_RADIUS = 0.18; // butterfly feet
const PAD_FLATNESS = 0.05;   // allowed height range inside the pad radius
const OBJECTIVE = {          // height = highest point of the open flower; pad = expected landing height range
  poppy: { tris: 20000, height: [1.3, 1.7], pad: [1.2, 1.5] },
  sunflower: { tris: 20000, height: [2.2, 2.7], pad: [2.2, 2.5], tilt: 15 },
  waterlily: { tris: 20000, height: [0.42, 0.65], pad: [0.25, 0.5], floats: true },
};
const DECOR = { foxglove_a: [5000, 600, 150], daisy_a: [5000, 600, 150], poppywild_a: [5000, 600, 150], forgetmenot_a: [5000, 600, 150], lilypad_a: [1500, 300] };
const DECOR_HEIGHT = { foxglove_a: 1.5, daisy_a: 0.6, poppywild_a: 0.7, forgetmenot_a: 0.3 };
const LOD_TOL = 0.15; // bounding box of a LOD against LOD0, per axis (plus 3 cm)

let fails = 0, warns = 0;
const fail = (n, m) => { fails++; console.log(`FAIL  ${n}: ${m}`); };
const warn = (n, m) => { warns++; console.log(`WARN  ${n}: ${m}`); };
if (!fs.existsSync(FILE)) { console.log('MISSING ' + FILE); process.exit(1); }
const bytes = fs.statSync(FILE).size;
if (bytes > MAX_BYTES) fail('file', `${(bytes / 1048576).toFixed(1)} MiB > 12`);
const doc = await new NodeIO().registerExtensions(ALL_EXTENSIONS).read(FILE), root = doc.getRoot();
const top = new Map(root.listScenes()[0].listChildren().map(n => [n.getName(), n]));
for (const t of root.listTextures()) { const s = t.getSize(); if (!s || Math.max(...s) > MAX_TEX) fail('texture ' + t.getName(), `size ${s}`); }
if (root.listAnimations().length || root.listCameras().length) fail('file', 'animations or cameras present');
for (const m of root.listMaterials()) if (!/^(plant_|leaf_|glow_)/.test(m.getName())) fail('material', `${m.getName()} has no v3 flower prefix`);

const meshes = n => { const o = []; n.traverse(c => c.getMesh() && c.getMesh().listPrimitives().forEach(p => o.push([c, p]))); return o; };
const add = (a, b, k = 1) => a.map((v, i) => v + b[i] * k);
/** every triangle is walked in each pose; returns { tris, min, max } of the base pose */
function geometry(name, node) {
  let tris = 0; const min = [1e9, 1e9, 1e9], max = [-1e9, -1e9, -1e9];
  for (const [c, p] of meshes(node)) {
    const label = `${name}/${c.getName()}`, idx = p.getIndices(), P = p.getAttribute('POSITION'), N = p.getAttribute('NORMAL'), C = p.getAttribute('COLOR_0');
    if (p.getMode() !== 4 || !idx) { fail(label, 'not indexed triangles'); continue; }
    for (const a of ['NORMAL', 'TEXCOORD_0', 'COLOR_0', '_WIND']) if (!p.getAttribute(a)) fail(label, `missing ${a}`);
    const all = [...p.listSemantics().map(s => p.getAttribute(s)), ...p.listTargets().flatMap(t => t.listSemantics().map(s => t.getAttribute(s)))];
    if (all.some(a => a.getArray().some(v => !Number.isFinite(v)))) fail(label, 'NaN or infinite value');
    const m = c.getWorldMatrix(); if (m.some((v, i) => Math.abs(v - (i % 5 ? 0 : 1)) > 1e-6)) fail(label, 'transform is not identity');
    const at = (a, i) => a.getElement(i, []); let badN = 0, low = 1, hi = 0;
    for (let i = 0; i < P.getCount(); i++) {
      const v = at(P, i); for (let k = 0; k < 3; k++) { min[k] = Math.min(min[k], v[k]); max[k] = Math.max(max[k], v[k]); }
      if (N && Math.abs(Math.hypot(...at(N, i)) - 1) > .01) badN++;
      if (C) { const q = at(C, i); low = Math.min(low, ...q.slice(0, 3)); hi = Math.max(hi, ...q.slice(0, 3)); }
      const w = p.getAttribute('_WIND')?.getScalar(i); if (w < 0 || w > 1) { fail(label, '_WIND outside 0..1'); break; }
    }
    if (badN) fail(label, `${badN} normals are not unit length`);
    if (hi > 1.001) fail(label, 'COLOR_0 above 1');
    if (!p.getMaterial().getName().startsWith('glow_') && low < .445) fail(label, `COLOR_0 down to ${low.toFixed(2)} (leaves and petals need >= 0.45)`);
    const poses = [i => at(P, i)], T = p.listTargets(), names = c.getMesh().getExtras().targetNames ?? [];
    if (T.length) { const g = s => T[names.indexOf(s)]?.getAttribute('POSITION'), cl = g('closed'), md = g('mid'); if (cl) poses.push(i => add(at(P, i), at(cl, i))); if (cl && md) poses.push(i => add(add(at(P, i), at(cl, i), .5), at(md, i))); }
    poses.forEach((f, k) => { let bad = 0; for (let i = 0; i < idx.getCount(); i += 3) { const [a, b, d] = [0, 1, 2].map(j => f(idx.getScalar(i + j))), u = add(b, a, -1), v = add(d, a, -1); if (Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2 < DEGENERATE_AREA) bad++; } if (bad) (k ? warn : fail)(label, `${bad} degenerate triangles in the ${['open', 'closed', 'mid'][k]} pose`); });
    // the engine blends the exported normals: they must still match the surface in every pose of the opening
    if (T.length === 2 && T.every(t => t.getAttribute('NORMAL'))) for (const a of [0, .25, .5, .75, 1]) {
      const f = (s, i) => { let v = at(p.getAttribute(s), i); T.forEach((t, k) => { const w = names[k] === 'closed' ? a : 4 * a * (1 - a); v = add(v, at(t.getAttribute(s), i), w); }); return v; }; let sum = 0, area = 0;
      for (let i = 0; i < idx.getCount(); i += 3) { const I = [0, 1, 2].map(j => idx.getScalar(i + j)), [A, B, D] = I.map(j => f('POSITION', j)), u = add(B, A, -1), v = add(D, A, -1), g = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], n = I.map(j => f('NORMAL', j)).reduce((x, y) => add(x, y)), l = Math.hypot(...n) || 1; sum += (g[0] * n[0] + g[1] * n[1] + g[2] * n[2]) / l; area += Math.hypot(...g); }
      if (sum / area < .9) fail(label, `blended normals leave the surface at closed = ${a}: mean cosine ${(sum / area).toFixed(2)}`);
    }
    tris += idx.getCount() / 3;
  }
  return { tris, min, max };
}
/** highest surface above (x, z) */
function heightAt(prims, x, z) {
  let h = -Infinity;
  for (const [, p] of prims) { const I = p.getIndices(), P = p.getAttribute('POSITION'); for (let i = 0; i < I.getCount(); i += 3) { const [a, b, c] = [0, 1, 2].map(j => P.getElement(I.getScalar(i + j), [])), d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2]); if (Math.abs(d) < 1e-14) continue; const u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d, v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d; if (u >= -1e-6 && v >= -1e-6 && u + v <= 1 + 1e-6) h = Math.max(h, u * a[1] + v * b[1] + (1 - u - v) * c[1]); } }
  return h;
}
const f2 = v => v.toFixed(3), known = new Set();
console.log('node                      tris / max     size x y z              pad');
const row = (n, g, b, extra = '') => console.log(`${n.padEnd(22)} ${String(g.tris).padStart(6)} / ${String(b).padEnd(6)} ${[0, 1, 2].map(i => f2(g.max[i] - g.min[i])).join(' ')}  top ${f2(g.max[1])}  ${extra}`);

for (const [n, spec] of Object.entries(OBJECTIVE)) {
  known.add(n); const node = top.get(n); if (!node) { fail(n, 'node missing'); continue; }
  const kids = node.listChildren().map(c => c.getName()).sort().join(); if (kids !== 'cone,petals,stem') fail(n, `children are [${kids}], expected cone, petals, stem`);
  const kid = k => node.listChildren().find(c => c.getName() === k), g = geometry(n, node); let info = '';
  if (g.tris > spec.tris) fail(n, `${g.tris} tris > ${spec.tris}`);
  if (g.max[1] < spec.height[0] || g.max[1] > spec.height[1]) fail(n, `top at ${f2(g.max[1])}, expected ${spec.height}`);
  for (const [c, p] of meshes(node)) if (p.getMaterial().getAlphaMode() !== 'OPAQUE') fail(`${n}/${c.getName()}`, 'objective flowers must be opaque');
  if (kid('cone')) {
    const pr = meshes(kid('cone')); if (pr.some(([, p]) => p.getMaterial().getName() !== 'glow_cone')) fail(n, 'cone material is not glow_cone');
    // pad: rays on the axis and on rings up to the feet radius; plus the top the engine reads from the bounding box
    const H = [heightAt(pr, 1e-4, 1e-4)], c = H[0]; for (const r of [.06, .12, MIN_PAD_RADIUS]) for (let i = 0; i < 16; i++) H.push(heightAt(pr, r * Math.cos(i * Math.PI / 8 + .1), r * Math.sin(i * Math.PI / 8 + .1)));
    const lo = Math.min(...H), hi = Math.max(...H); let bb = -9; for (const [, p] of pr) bb = Math.max(bb, p.getAttribute('POSITION').getMax([])[1]);
    if (!Number.isFinite(lo)) fail(n, `pad radius < ${MIN_PAD_RADIUS}: a foot ray misses the cone`); else if (hi - lo > PAD_FLATNESS) fail(n, `pad is not flat: ${f2(hi - lo)} within r ${MIN_PAD_RADIUS}`);
    if (c < spec.pad[0] || c > spec.pad[1]) fail(n, `pad centre at ${f2(c)}, expected ${spec.pad}`);
    if (bb - c > .035) fail(n, `cone bounding box top ${f2(bb)} is ${f2(bb - c)} above the pad centre: the engine would land in the air`);
    // nothing of the open flower may stand in the way above the pad
    const q = kid('petals')?.getMesh().listPrimitives()[0].getAttribute('POSITION'); let over = 0; if (q) for (let i = 0; i < q.getCount(); i++) { const v = q.getElement(i, []); if (Math.hypot(v[0], v[2]) < MIN_PAD_RADIUS && v[1] > c + .01) over++; } if (over) fail(n, `${over} open petal vertices above the pad`);
    info = `pad y ${f2(c)} (box ${f2(bb)}, range ${f2(hi - lo)})`;
  }
  const pet = kid('petals'); if (pet) {
    const names = pet.getMesh().getExtras().targetNames ?? []; if (names.join() !== 'closed,mid') fail(n, `morph targets are [${names}], expected closed, mid`);
    for (const p of pet.getMesh().listPrimitives()) {
      if (p.listTargets().some(t => !t.getAttribute('NORMAL'))) fail(n, 'morph targets without normals');
      const P = p.getAttribute('POSITION'), [cl, md] = p.listTargets().map(t => t.getAttribute('POSITION')), cone = kid('cone').getMesh().listPrimitives()[0].getAttribute('POSITION'); let coneTop = cone.getMax([])[1], budTop = -9;
      for (const a of [0, .25, .5, .75, 1]) { let y = 9; for (let i = 0; i < P.getCount(); i++) { const v = P.getElement(i, []), h = v[1] + cl.getElement(i, [])[1] * a + md.getElement(i, [])[1] * 4 * a * (1 - a); y = Math.min(y, h); if (a === 1) budTop = Math.max(budTop, h); } if (spec.floats && y < .005) fail(n, `petals under water at closed = ${a}: y ${f2(y)}`); }
      if (budTop < coneTop + .03) fail(n, `bud top ${f2(budTop)} does not cover the cone ${f2(coneTop)}`);
    }
  }
  row(n, g, spec.tris, info);
}
for (const [n, budget] of Object.entries(DECOR)) {
  let g0; budget.forEach((b, l) => {
    const name = n + (l ? `_lod${l}` : ''); known.add(name); const node = top.get(name); if (!node) return fail(name, 'node missing');
    const g = geometry(name, node); if (g.tris > b) fail(name, `${g.tris} tris > ${b}`); row(name, g, b);
    if (!l) { g0 = g; if (DECOR_HEIGHT[n] && Math.abs(g.max[1] / DECOR_HEIGHT[n] - 1) > .2) fail(name, `top ${f2(g.max[1])}, expected ~${DECOR_HEIGHT[n]}`); if (n === 'lilypad_a' && g.max[1] > .3) fail(name, 'pads do not float at the surface'); }
    else if (g0) for (let k = 0; k < 3; k++) { if (n === 'lilypad_a' && k === 1) continue; const a = g0.max[k] - g0.min[k], c = g.max[k] - g.min[k]; if (Math.abs(a - c) > a * LOD_TOL + .03) warn(name, `size ${'xyz'[k]} ${f2(c)} vs LOD0 ${f2(a)}`); }
  });
}
for (const n of top.keys()) if (!known.has(n)) warn(n, 'unknown top-level node');
console.log(`\n${path.basename(FILE)} ${(bytes / 1048576).toFixed(2)} MiB, ${fails} fail, ${warns} warn`);
process.exit(fails ? 1 : 0);
