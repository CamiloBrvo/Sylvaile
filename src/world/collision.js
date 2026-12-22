// Exact collisions on detailed meshes: one BVH per model, shared by all of its placed copies.
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const lean = g => { const o = new THREE.BufferGeometry(), p = g.attributes.position, a = new Float32Array(p.count * 3); for (let i = 0; i < p.count; i++) { a[i * 3] = p.getX(i); a[i * 3 + 1] = p.getY(i); a[i * 3 + 2] = p.getZ(i); } o.setAttribute('position', new THREE.BufferAttribute(a, 3)); o.setIndex(g.index ? Array.from(g.index.array) : [...Array(p.count).keys()]); return o; };
const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), L = new THREE.Vector3(), D = new THREE.Vector3(), N = new THREE.Vector3(), T = {}, R = new THREE.Ray();
export class Collision {
  constructor() { this.items = []; }
  static shape(geos) { const g = geos.length > 1 ? mergeGeometries(geos.map(lean)) : lean(geos[0]); g.computeBoundingSphere(); return { g, bvh: new MeshBVH(g, { maxLeafSize: 8 }) }; }
  add(shape, m, kind) { const s = shape.g.boundingSphere.clone().applyMatrix4(m), sc = Math.cbrt(Math.abs(m.determinant())), q = new THREE.Quaternion(); m.decompose(A, q, B); this.items.push({ shape, m: m.clone(), inv: m.clone().invert(), q, qi: q.clone().invert(), sc, x: s.center.x, y: s.center.y, z: s.center.z, r: s.radius, kind }); return this.items.at(-1); }
  remove(list) { const s = new Set(list); this.items = this.items.filter(i => !s.has(i)); }
  raycast(o, d, far = Infinity) {
    let best = null, bd = far;
    for (const it of this.items) { const vx = it.x - o.x, vy = it.y - o.y, vz = it.z - o.z, t = vx * d.x + vy * d.y + vz * d.z, d2 = vx * vx + vy * vy + vz * vz - t * t; if (d2 > it.r * it.r || t < -it.r || t - it.r > bd) continue;
      R.origin.copy(o).applyMatrix4(it.inv); R.direction.copy(d).applyQuaternion(it.qi).normalize(); const h = it.shape.bvh.raycastFirst(R, THREE.DoubleSide, 0, bd / it.sc); if (h && h.distance * it.sc < bd) { bd = h.distance * it.sc; best = { point: h.point.clone().applyMatrix4(it.m), normal: h.face.normal.clone().applyQuaternion(it.q).normalize(), distance: bd, kind: it.kind }; } }
    if (best && best.normal.dot(d) > 0) best.normal.negate(); return best;
  }
  closest(p, max = 20) {
    let best = null, bd = max;
    for (const it of this.items) { if (Math.hypot(it.x - p.x, it.y - p.y, it.z - p.z) - it.r > bd) continue; L.copy(p).applyMatrix4(it.inv); const h = it.shape.bvh.closestPointToPoint(L, T, 0, bd / it.sc); if (!h || h.distance * it.sc >= bd) continue; bd = h.distance * it.sc;
      const g = it.shape.g, ix = g.index, ps = g.attributes.position, f = h.faceIndex * 3; A.fromBufferAttribute(ps, ix.getX(f)); B.fromBufferAttribute(ps, ix.getX(f + 1)); C.fromBufferAttribute(ps, ix.getX(f + 2)); N.subVectors(B, A).cross(C.sub(A)); if (N.dot(D.subVectors(L, h.point)) < 0) N.negate();
      best = { point: h.point.clone().applyMatrix4(it.m), normal: N.clone().applyQuaternion(it.q).normalize(), distance: bd, kind: it.kind }; }
    return best;
  }
}
