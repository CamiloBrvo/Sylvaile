// Per-instance LOD, frustum and distance culling with dithered cross-fades. One pool per object type.
import * as THREE from 'three';

const RANGE = [ [/^cabin/, 30, 1e9, 1e9], [/^(daisy|poppywild|foxglove)/, 4.5, 15, 62], [/^forgetmenot/, 4, 12, 44], [/^lilypad/, 6, 50, 50], // [name test, LOD0 until, LOD1 until, hidden beyond]
  [/^tree_giant/, 17, 46, 1e9], [/^tree_mid/, 13, 38, 1e9], [/^pine/, 11, 32, 1e9], [/^sapling/, 8, 24, 110], [/^cliff/, 26, 1e9, 1e9],
  [/^(stump|log|root_arch)/, 12, 1e9, 1e9], [/^rock_boulder/, 11, 32, 1e9], [/^rock_slab/, 10, 28, 1e9], [/^(stele|cairn|lantern)/, 13, 1e9, 1e9],
  [/^rock_small/, 5, 60, 60], [/^fern/, 6, 20, 72], [/^bush/, 7, 24, 95], [/^lupine/, 4.5, 14, 64], [/^whiteflower/, 4.5, 14, 50], [/^bluebell/, 4, 13, 46],
  [/^ivy/, 7, 70, 70], [/^(broadleaf|clover)/, 4, 34, 34], [/^(mossclump|mushroom_a)/, 4, 36, 36], [/^mushroom_shelf/, 6, 60, 60], [/^(twigs|leaflitter|pebbles)/, 5, 38, 38]];
const NO_SHADOW = /^(whiteflower|broadleaf|rock_small|mushroom|clover|mossclump|twigs|leaflitter|pebbles|bluebell|daisy|poppywild|forgetmenot|lilypad)/;

export class Pool {
  constructor(name, lods, list, matrix, scene) {
    this.name = name; this.n = list.length; const [, a, b, far] = RANGE.find(([r]) => r.test(name)) ?? [0, 10, 30, 1e9]; this.a = a; this.b = lods.length > 2 ? b : 1e9; this.far = far; if (lods.length < 2) this.a = 1e9;
    const box = new THREE.Box3(), sp = new THREE.Sphere(), n = this.n; lods[0].forEach(p => { p.geometry.computeBoundingBox(); box.union(p.geometry.boundingBox); }); box.getBoundingSphere(sp);
    this.mat = new Float32Array(n * 16); this.sph = new Float32Array(n * 4); this.col = new Float32Array(n * 3); const m = new THREE.Matrix4(), s = new THREE.Sphere(), h = i => (Math.sin(i * 91.7 + name.length * 13.1) * 43758.5453 % 1 + 1) % 1;
    list.forEach((o, i) => { matrix(o, m).toArray(this.mat, i * 16); s.copy(sp).applyMatrix4(m); this.sph.set([s.center.x, s.center.y, s.center.z, s.radius], i * 4); const v = .88 + .22 * h(i), w = (h(i + 500) - .5) * .09; this.col.set([v * (1 + w), v, v * (1 - w)], i * 3); });
    this.lods = lods.map(parts => { const fade = new THREE.InstancedBufferAttribute(new Float32Array(n).fill(1), 1); fade.setUsage(THREE.DynamicDrawUsage); const im0 = new THREE.InstancedBufferAttribute(new Float32Array(this.mat), 16), ic = new THREE.InstancedBufferAttribute(new Float32Array(this.col), 3); im0.setUsage(THREE.DynamicDrawUsage); ic.setUsage(THREE.DynamicDrawUsage);
      const meshes = parts.map(p => { const g = p.geometry.clone(); g.setAttribute('aFade', fade); const im = new THREE.InstancedMesh(g, p.material, n); im.instanceMatrix = im0; im.instanceColor = ic; im.frustumCulled = false; im.castShadow = !NO_SHADOW.test(name); im.receiveShadow = true; scene.add(im); return im; });
      return { meshes, fade, im: im0, ic, count: n }; });
  }
  push(l, i, f) { const L = this.lods[l], k = L.count++; L.im.array.set(this.mat.subarray(i * 16, i * 16 + 16), k * 16); L.ic.array.set(this.col.subarray(i * 3, i * 3 + 3), k * 3); L.fade.array[k] = f; }
  flush() { for (const L of this.lods) { for (const m of L.meshes) { m.count = L.count; m.visible = L.count > 0; } for (const [b, s] of [[L.im, 16], [L.ic, 3], [L.fade, 1]]) { b.clearUpdateRanges(); if (L.count) { b.addUpdateRange(0, L.count * s); b.needsUpdate = true; } } } }
  all(l = 0) { this.lods.forEach(L => L.count = 0); for (let i = 0; i < this.n; i++) this.push(Math.min(l, this.lods.length - 1), i, 1); this.flush(); }
  update(cx, cy, cz, P, k) {
    for (const L of this.lods) L.count = 0; const S = this.sph, a = this.a * k, b = this.b * k, far = this.far * k;
    for (let i = 0; i < this.n; i++) { const j = i * 4, x = S[j], y = S[j + 1], z = S[j + 2], r = S[j + 3]; const d = Math.max(0, Math.hypot(x - cx, y - cy, z - cz) - r); if (d > far) continue;
      let out = false; for (let q = 0; q < 24 && !out; q += 4) out = P[q] * x + P[q + 1] * y + P[q + 2] * z + P[q + 3] < -r; if (out) continue;
      const hide = far < 1e8 ? Math.min(1, (far - d) / (far * .14)) : 1;
      if (d < a) this.fadePush(0, i, d, a, hide); else if (d < b) this.fadePush(1, i, d, b, hide); else this.push(2, i, hide); }
    this.flush();
  }
  fadePush(l, i, d, lim, hide) { const w = lim * .14, t = (lim - d) / w; if (t >= 1 || lim > 1e8 || !this.lods[l + 1] || hide < 1) return this.push(l, i, hide); this.push(l, i, t); this.push(l + 1, i, -t); }
}
const F = new THREE.Frustum(), M = new THREE.Matrix4(), P = new Float32Array(24);
export function cullPools(pools, cam, k) { F.setFromProjectionMatrix(M.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); F.planes.forEach((p, i) => P.set([p.normal.x, p.normal.y, p.normal.z, p.constant], i * 4)); const c = cam.position; for (const p of pools) p.update(c.x, c.y, c.z, P, k); }
