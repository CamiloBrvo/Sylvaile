// Player controller: assisted flight, landing on any surface, crawling, chase camera.
import * as THREE from 'three';
const V = () => new THREE.Vector3(), { clamp, damp, lerp, smoothstep } = THREE.MathUtils;
const UP = new THREE.Vector3(0, 1, 0), R_BODY = .26, FEET = .1, LAND_RANGE = 4.2;
const frame = (up, fwd, q) => { const x = V().crossVectors(up, fwd); if (x.lengthSq() < 1e-5) x.crossVectors(up, new THREE.Vector3(.3, .2, 1)); x.normalize(); const z = V().crossVectors(x, up); return q.setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, up, z)); };

export class Flight {
  constructor(world, camera, butterfly) {
    Object.assign(this, { world, camera, butterfly }); this.pos = V(); this.vel = V(); this.quat = new THREE.Quaternion(); this.mode = 'menu'; this.yaw = Math.PI; this.pitch = 0; this.bodyYaw = Math.PI; this.bank = 0; this.camPos = V(); this.camDist = 2.6; this.fov = 58; this.target = null; this.landings = 0; this.on = {}; this.t = 0; this.speed01 = 0; this.climb = 0; this.walk = 0; this.surface = null;
  }
  spawn(x, z, h = 2.4) { this.pos.set(x, this.world.sample(x, z) + h, z); this.vel.set(0, 0, 0); this.yaw = this.bodyYaw = Math.PI; this.pitch = -.05; this.mode = 'fly'; this.landings = 0; this.snapCam = true; }
  get landed() { return this.mode === 'landed'; }
  look(dx, dy) { this.yaw -= dx; this.pitch = clamp(this.pitch - dy, -1.25, 1.15); }
  dir(out = V()) { const c = Math.cos(this.pitch); return out.set(Math.sin(this.yaw) * c, Math.sin(this.pitch), Math.cos(this.yaw) * c); }

  findSpot() {
    // what the player looks at decides; a flower wins only when it is aimed at or right under the butterfly
    const d = this.dir(), h = this.world.raycast(this.pos, d, LAND_RANGE + this.vel.length() * .25); let best = null, bs = 1e9;
    for (const f of this.world.flowers) { const v = f.top.clone().sub(this.pos), D = v.length(), cos = v.dot(d) / Math.max(D, .01); const max = f.bloomed ? 2.2 : 4.2;
      if (D > max || (cos < .8 && D > 1.5) || (h && h.distance < D - (cos > .94 ? .8 : 0))) continue; const sc = D * (1.6 - cos); if (sc < bs) { bs = sc; best = { f, D }; } }
    if (best) return { point: best.f.top.clone(), normal: UP.clone(), distance: best.D, kind: -1, flower: best.f };
    if (h) return h;
    return this.world.closest(this.pos, LAND_RANGE * .7);
  }
  toggle() { if (this.mode === 'fly') { const s = this.findSpot(); if (s) this.land(s); } else if (this.mode === 'landed') this.takeOff(); }
  land(s) {
    this.mode = 'landing'; this.surface = s; const n = s.normal, f = V().set(Math.sin(this.bodyYaw), 0, Math.cos(this.bodyYaw)); f.addScaledVector(n, -f.dot(n)); if (f.lengthSq() < .05) f.copy(UP).addScaledVector(n, -n.y);
    const e = s.point.clone().addScaledVector(n, FEET), D = this.pos.distanceTo(e), T = clamp(D / 5.5, .38, 1.1);
    this.L = { t: 0, T, p0: this.pos.clone(), v0: this.vel.clone().multiplyScalar(T).clampLength(0, D * 1.5), p1: e, v1: n.clone().multiplyScalar(-Math.min(D, 1.6) * .9), q0: this.quat.clone(), q1: frame(n, f, new THREE.Quaternion()) };
  }
  takeOff() { const n = this.surface.normal; this.vel.copy(n).multiplyScalar(3.4).addScaledVector(UP, 1.6).addScaledVector(this.dir(), 1.2); this.mode = 'fly'; this.bodyYaw = this.yaw; this.on.takeoff?.(this.pos); this.coyote = .5; }

  update(dt, k) {
    this.t += dt; const W = this.world, right = V().set(-Math.cos(this.yaw), 0, Math.sin(this.yaw)), d = this.dir();
    this.walk = 0;
    if (this.mode === 'fly') {
      this.coyote = Math.max(0, (this.coyote || 0) - dt);
      const boost = k.boost && k.fwd, sp = boost ? 11.5 : 6.6, wish = V();
      if (k.fwd) wish.addScaledVector(d, sp); if (k.back) wish.addScaledVector(d, -2.2);
      wish.addScaledVector(right, (k.right - k.left) * (k.fwd ? 3 : 4)); wish.y += (k.up - k.down) * 4.4;
      if (!k.fwd && !k.back) wish.multiplyScalar(.9);
      // erratic butterfly drift, fades out at speed
      const w = this.t, j = lerp(.55, .3, this.speed01); wish.x += Math.sin(w * 2.3) * Math.cos(w * .9) * j; wish.z += Math.cos(w * 1.9 + 1) * Math.sin(w * 1.1) * j; wish.y += Math.sin(w * 3.1) * .32 * j + .02;
      // soft world limits
      const r = Math.hypot(this.pos.x, this.pos.z), lim = smoothstep(r, 56, 66); if (lim > 0) { const rad = V().set(this.pos.x / r, 0, this.pos.z / r), o = wish.dot(rad); if (o > 0) wish.addScaledVector(rad, -o * lim); wish.addScaledVector(rad, -lim * 2); }
      const g = W.sample(this.pos.x, this.pos.z), ceil = smoothstep(this.pos.y - g, 20, 26); if (wish.y > 0) wish.y *= 1 - ceil; wish.y -= ceil * 1.2;
      if (this.pos.y < W.water.level + .35 && W.sample(this.pos.x, this.pos.z) < W.water.level) { this.pos.y = damp(this.pos.y, W.water.level + .4, 10, dt); this.vel.y = Math.max(this.vel.y, .3); }
      const acc = k.fwd || k.up || k.down ? 3.2 : 2.0; this.vel.x = damp(this.vel.x, wish.x, acc, dt); this.vel.y = damp(this.vel.y, wish.y, acc, dt); this.vel.z = damp(this.vel.z, wish.z, acc, dt);
      const n = Math.ceil(this.vel.length() * dt / .15) || 1; for (let i = 0; i < n; i++) { this.pos.addScaledVector(this.vel, dt / n); this.collide(); }
      const hs = Math.hypot(this.vel.x, this.vel.z), wantYaw = hs > 1.2 && !k.back ? Math.atan2(this.vel.x, this.vel.z) : this.yaw; let dy = Math.atan2(Math.sin(wantYaw - this.bodyYaw), Math.cos(wantYaw - this.bodyYaw));
      const py = this.bodyYaw; this.bodyYaw += dy * (1 - Math.exp(-7 * dt)); const rate = (this.bodyYaw - py) / Math.max(dt, 1e-3);
      this.bank = damp(this.bank, clamp(-rate * .28 - (k.right - k.left) * -.38, -.95, .95), 6, dt);
      const pit = clamp(-this.vel.y / 9 - .10, -.7, .7), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(pit, this.bodyYaw, this.bank, 'YXZ')); this.quat.slerp(q, 1 - Math.exp(-10 * dt));
      this.speed01 = clamp(this.vel.length() / 11, 0, 1); this.climb = damp(this.climb, clamp(this.vel.y / 4, -1, 1), 6, dt); this.boost = !!boost;
      this.target = this.findSpot();
    } else if (this.mode === 'landing') {
      const L = this.L; L.t = Math.min(1, L.t + dt / L.T); const t = L.t, t2 = t * t, t3 = t2 * t;
      const old = this.pos.clone(); this.pos.set(0, 0, 0).addScaledVector(L.p0, 2 * t3 - 3 * t2 + 1).addScaledVector(L.v0, t3 - 2 * t2 + t).addScaledVector(L.p1, -2 * t3 + 3 * t2).addScaledVector(L.v1, t3 - t2);
      this.quat.slerpQuaternions(L.q0, L.q1, smoothstep(t, .25, .95)); this.speed01 = clamp(this.pos.distanceTo(old) / Math.max(dt, .001) / 11, 0, 1) * (1 - t); this.climb = .6 * (1 - t); this.target = null;
      if (t >= 1) { this.mode = 'landed'; this.vel.set(0, 0, 0); this.landings++; this.on.land?.(this.surface); }
    } else if (this.mode === 'landed') {
      this.speed01 = 0; this.climb = 0; const n = this.surface.normal, wish = V();
      const up = Math.abs(n.dot(d)) > .8 ? UP : d; const f = up.clone().addScaledVector(n, -up.dot(n)).normalize(), r = V().crossVectors(f, n);
      wish.addScaledVector(f, k.fwd - k.back).addScaledVector(r, k.right - k.left);
      if (wish.lengthSq() > .01 && !this.surface.flower) { wish.normalize(); this.walk = 1; const h = W.closest(this.pos.clone().addScaledVector(wish, dt * .85).addScaledVector(n, .12), 1);
        if (h) { const nn = n.clone().lerp(h.normal, 1 - Math.exp(-9 * dt)).normalize(); this.surface = { ...h, normal: nn }; this.pos.lerp(h.point.addScaledVector(nn, FEET), 1 - Math.exp(-22 * dt)); this.quat.slerp(frame(nn, wish, new THREE.Quaternion()), 1 - Math.exp(-7 * dt)); } }
      if (k.up) this.takeOff();
    }
    this.sync(dt); this.updateCamera(dt);
  }
  sync(dt) { const b = this.butterfly; b.root.position.copy(this.pos); b.root.quaternion.copy(this.quat); b.update(dt, { landed: this.landed || this.mode === 'menu', speed01: this.speed01, climb: this.climb, boost: this.boost, walk: this.walk }); }
  collide() { const h = this.world.closest(this.pos, R_BODY); if (!h) return; this.pos.copy(h.point).addScaledVector(h.normal, R_BODY); const v = this.vel.dot(h.normal); if (v < 0) this.vel.addScaledVector(h.normal, -v * 1.05); }
  updateCamera(dt) {
    const c = this.camera, d = this.dir(), land = this.mode === 'landed'; const want = land ? 1.75 : 2.5 + this.speed01 * .8; this.camDist = damp(this.camDist, want, 3, dt);
    const tgt = this.pos.clone().addScaledVector(land ? this.surface.normal : UP, land ? .22 : .42); const back = d.clone().negate();
    let dist = this.camDist; const h = this.world.raycast(tgt, back, dist + .3); if (h) dist = Math.max(.55, h.distance - .28);
    this.curDist = this.curDist === undefined || dist < this.curDist ? damp(this.curDist ?? dist, dist, 22, dt) : damp(this.curDist, dist, 4, dt);
    this.camTgt ??= tgt.clone(); if (this.snapCam) { this.camTgt.copy(tgt); this.snapCam = false; } const k = 1 - Math.exp(-(land ? 7 : 11) * dt); this.camTgt.lerp(tgt, k);
    c.position.copy(this.camTgt).addScaledVector(back, this.curDist); const near = this.world.closest(c.position, .22); if (near) c.position.copy(near.point).addScaledVector(near.normal, .22);
    c.lookAt(this.camTgt.clone().addScaledVector(d, 6)); this.fov = damp(this.fov, 58 + this.speed01 * 12 + (this.boost && !land ? 5 : 0), 4, dt); if (Math.abs(c.fov - this.fov) > .01) { c.fov = this.fov; c.updateProjectionMatrix(); }
  }
}
