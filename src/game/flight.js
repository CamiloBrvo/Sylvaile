// Player controller: assisted flight, landing on any surface, crawling, chase camera.
import * as THREE from 'three';
const V = () => new THREE.Vector3(), { clamp, damp, lerp, smoothstep } = THREE.MathUtils;
const UP = new THREE.Vector3(0, 1, 0), R_BODY = .26, FEET = .1, LAND_RANGE = 6;
const CONE = []; for (const [r, n] of [[.13, 5], [.27, 8]]) for (let i = 0; i < n; i++) CONE.push([Math.cos(i / n * 6.283 + r * 9) * r, Math.sin(i / n * 6.283 + r * 9) * r]);
const frame = (up, fwd, q) => { const x = V().crossVectors(up, fwd); if (x.lengthSq() < 1e-5) x.crossVectors(up, new THREE.Vector3(.3, .2, 1)); x.normalize(); const z = V().crossVectors(x, up); return q.setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, up, z)); };

export class Flight {
  constructor(world, camera, butterfly) {
    Object.assign(this, { world, camera, butterfly }); this.pos = V(); this.vel = V(); this.quat = new THREE.Quaternion(); this.mode = 'menu'; this.yaw = Math.PI; this.pitch = 0; this.bodyYaw = Math.PI; this.bank = 0; this.camPos = V(); this.camDist = 2.6; this.fov = 58; this.target = null; this.landings = 0; this.on = {}; this.t = 0; this.speed01 = 0; this.climb = 0; this.walk = 0; this.surface = null;
  }
  /** Bumped by a bird: a short tumble, nothing worse. */
  hit(dir) { if (this.mode === 'landing') this.mode = 'fly'; if (this.mode !== 'fly') return; this.stun = .85; this.turn = null; this.vel.copy(dir).multiplyScalar(5.5); this.vel.y = -1.2; }
  spawn(x, z, h = 2.4) { this.stun = 0; this.pos.set(x, this.world.sample(x, z) + h, z); this.vel.set(0, 0, 0); this.yaw = this.bodyYaw = Math.PI; this.pitch = -.05; this.mode = 'fly'; this.landings = 0; this.snapCam = true; }
  get landed() { return this.mode === 'landed'; }
  look(dx, dy) { this.yaw -= dx; this.pitch = clamp(this.pitch - dy, -1.25, 1.15); }
  dir(out = V()) { const c = Math.cos(this.pitch); return out.set(Math.sin(this.yaw) * c, Math.sin(this.pitch), Math.cos(this.yaw) * c); }

  findSpot() {
    // what the player looks at decides; a flower wins only when it is aimed at or right under the butterfly
    const d = this.dir(), h = this.world.raycast(this.pos, d, LAND_RANGE + this.vel.length() * .25); let best = null, bs = 1e9;
    for (const f of this.world.flowers) { const v = f.top.clone().sub(this.pos), D = v.length(), cos = v.dot(d) / Math.max(D, .01); const max = f.bloomed ? 2.2 : 4.2;
      if (D > max || (cos < .8 && D > 1.5) || (h && h.distance < D - (cos > .94 ? .8 : 0))) continue; const sc = D * (1.6 - cos); if (sc < bs) { bs = sc; best = { f, D }; } }
    if (best) return { point: best.f.top.clone(), normal: UP.clone(), distance: best.D, kind: -1, flower: best.f };
    // plants: only when aimed at, or right below
    const list = this.world.perchNear(this.pos, 4.2, this._pl ??= []); let pb = null, ps = 1e9; for (const q of list) { const v = q.p.clone().sub(this.pos), D = v.length(), cos = v.dot(d) / Math.max(D, .01); if (cos < .955 && !(D < 1 && v.y < 0)) continue; if (h && (h.kind > 0 && cos < .992 || h.distance < D - .3)) continue; const sc = D * (1.5 - cos); if (sc < ps) { ps = sc; pb = { q, D }; } }
    if (pb) return { point: pb.q.p.clone(), normal: UP.clone(), distance: pb.D, kind: pb.q.kind, perch: true };
    if (h) { const s = this.settle(h); if (this.roomy(s)) return s; }
    // nothing usable dead ahead: look around the aim, prefer close, well oriented and open spots
    const r = V().crossVectors(d, UP).normalize(), u = V().crossVectors(r, d), q = V(); let cb = null, cs = 1e9;
    for (const [x, y] of CONE) { const c = this.world.raycast(this.pos, q.copy(d).addScaledVector(r, x).addScaledVector(u, y).normalize(), LAND_RANGE); if (!c || c.kind === 0 && c.distance > 3) continue; const sc = c.distance * (1 + Math.hypot(x, y) * 2) - Math.max(0, c.normal.y) * .5 - Math.max(0, -c.normal.dot(d)) * .6; if (sc < cs && this.roomy(c)) { cs = sc; cb = c; } }
    return this.settle(cb ?? h ?? this.world.closest(this.pos, LAND_RANGE * .5));
  }
  /** Averages the surface around a point so the butterfly sits level on rough bark and stone. */
  settle(h) {
    if (!h || h.flower || h.perch) return h; const n = h.normal, t = V().crossVectors(n, Math.abs(n.y) > .9 ? new THREE.Vector3(1, 0, 0) : UP).normalize(), b = V().crossVectors(n, t), sum = n.clone(), o = V(), dn = n.clone().negate();
    for (let i = 0; i < 4; i++) { const c = i < 2 ? 0 : 1, s = i % 2 ? -1 : 1; o.copy(h.point).addScaledVector(n, .3).addScaledVector(c ? b : t, .15 * s); const q = this.world.raycast(o, dn, .6); if (q && q.normal.dot(n) > .2) sum.add(q.normal); }
    return { ...h, normal: sum.normalize() };
  }
  /** Room for open wings above the spot? */
  roomy(h) { const p = h.point.clone().addScaledVector(h.normal, .5), c = this.world.closest(p, .34); return !c; }
  toggle() { if (this.mode === 'fly') { const s = this.findSpot(); if (s) this.land(s); else { this.want = .8; this.on.nospot?.(); } } else if (this.mode === 'landed') this.takeOff(); }
  land(s) {
    this.mode = 'landing'; this.surface = s; const n = s.normal, f = V().set(Math.sin(this.bodyYaw), 0, Math.cos(this.bodyYaw)); f.addScaledVector(n, -f.dot(n)); if (f.lengthSq() < .05) f.copy(UP).addScaledVector(n, -n.y);
    const e = s.point.clone().addScaledVector(n, FEET), D = this.pos.distanceTo(e), T = clamp(D / 5.5, .38, 1.1);
    this.L = { t: 0, T, p0: this.pos.clone(), v0: this.vel.clone().multiplyScalar(T).clampLength(0, D * 1.5), p1: e, v1: n.clone().multiplyScalar(-Math.min(D, 1.6) * .9), q0: this.quat.clone(), q1: frame(n, f, new THREE.Quaternion()) };
  }
  takeOff() { const n = this.surface.normal; this.vel.copy(n).multiplyScalar(3.4).addScaledVector(UP, 1.6).addScaledVector(this.dir(), 1.2); this.mode = 'fly'; this.bodyYaw = this.yaw; this.on.takeoff?.(this.pos); this.coyote = .5; }

  update(dt, k) {
    if (this.stun > 0) { this.stun -= dt; if (this.mode === 'fly') { k = { fwd: 0, back: 0, left: 0, right: 0, up: 0, down: 0, boost: 0 }; this.want = 0; } }
    this.t += dt; const W = this.world, right = V().set(-Math.cos(this.yaw), 0, Math.sin(this.yaw)), d = this.dir();
    this.walk = 0;
    // back key: turn around, camera included, then keep flying that way (one half turn per press)
    const canTurn = this.mode === 'fly' || this.mode === 'landed' && this.surface.normal.y > .6 && !this.surface.flower && !this.surface.perch;
    if (k.back && !k.fwd && canTurn) this.turn ??= { left: Math.PI, s: k.left && !k.right ? 1 : -1 }; else this.turn = null;
    const T = this.turn; if (T) { const st = Math.min(T.left, Math.max(T.left * 4.5, .5) * dt); this.yaw += T.s * st; T.left -= st; if (T.left > .01) this.pitch = damp(this.pitch, -.05, 3, dt); d.set(Math.sin(this.yaw + T.s * T.left) * Math.cos(this.pitch), Math.sin(this.pitch), Math.cos(this.yaw + T.s * T.left) * Math.cos(this.pitch)); right.set(-Math.cos(this.yaw), 0, Math.sin(this.yaw)); }
    if (this.mode === 'fly') {
      this.coyote = Math.max(0, (this.coyote || 0) - dt);
      const cave = W.inCave(this.pos), inside = this.indoor = cave || W.inside(this.pos), boost = k.boost && (k.fwd || T && T.left < .3) && !inside, sp = cave ? 4.6 : inside ? 3.6 : boost ? 12.5 : 6.8, wish = V();
      if (k.fwd || T) wish.addScaledVector(d, sp);
      if (k.fwd && !k.left && !k.right) { const a = W.doorAssist?.(this.pos, d); if (a) wish.add(a); }
      wish.addScaledVector(right, (k.right - k.left) * (T && T.left > .3 ? 0 : k.fwd || T ? 3 : 4)); wish.y += (k.up - k.down) * 4.4;
      if (!k.fwd && !k.back) wish.multiplyScalar(.9);
      // erratic butterfly drift, fades out at speed
      const w = this.t, j = lerp(.55, .3, this.speed01); wish.x += Math.sin(w * 2.3) * Math.cos(w * .9) * j; wish.z += Math.cos(w * 1.9 + 1) * Math.sin(w * 1.1) * j; wish.y += Math.sin(w * 3.1) * .32 * j + .02;
      if (this.gust) wish.add(this.gust);   // storms push the butterfly around, shelter helps
      // soft world limits
      const r = Math.hypot(this.pos.x, this.pos.z), lim = smoothstep(r, W.layout.radius - 8, W.layout.radius + 2); if (lim > 0) { const rad = V().set(this.pos.x / r, 0, this.pos.z / r), o = wish.dot(rad); if (o > 0) wish.addScaledVector(rad, -o * lim); wish.addScaledVector(rad, -lim * 2); }
      const g = W.sample(this.pos.x, this.pos.z), ceil = smoothstep(this.pos.y - g, 20, 26); if (wish.y > 0) wish.y *= 1 - ceil; wish.y -= ceil * 1.2;
      const wl = cave ? W.cave.pond(this.pos) : W.water.at(this.pos.x, this.pos.z); if (wl > -90 && this.pos.y < wl + .35) { this.pos.y = damp(this.pos.y, wl + .4, 10, dt); this.vel.y = Math.max(this.vel.y, .3); }
      const acc = k.fwd || T || k.up || k.down ? 3.2 : 2.0; this.vel.x = damp(this.vel.x, wish.x, acc, dt); this.vel.y = damp(this.vel.y, wish.y, acc, dt); this.vel.z = damp(this.vel.z, wish.z, acc, dt);
      const n = Math.ceil(this.vel.length() * dt / .15) || 1; for (let i = 0; i < n; i++) this.step(dt / n);
      const hs = Math.hypot(this.vel.x, this.vel.z), wantYaw = hs > 1.2 ? Math.atan2(this.vel.x, this.vel.z) : this.yaw; let dy = Math.atan2(Math.sin(wantYaw - this.bodyYaw), Math.cos(wantYaw - this.bodyYaw));
      const py = this.bodyYaw; this.bodyYaw += dy * (1 - Math.exp(-7 * dt)); const rate = (this.bodyYaw - py) / Math.max(dt, 1e-3);
      this.bank = damp(this.bank, clamp(-rate * .28 - (k.right - k.left) * -.38, -.95, .95), 6, dt); if (this.stun > 0) this.bank = Math.sin(this.stun * 15) * 1.1 * Math.min(1, this.stun * 2);
      const pit = clamp(-this.vel.y / 9 - .10, -.7, .7), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(pit, this.bodyYaw, this.bank, 'YXZ')); this.quat.slerp(q, 1 - Math.exp(-10 * dt));
      this.speed01 = clamp(this.vel.length() / 11, 0, 1); this.climb = damp(this.climb, clamp(this.vel.y / 4, -1, 1), 6, dt); this.boost = !!boost;
      if ((this.tk = (this.tk || 0) + 1) % 2 || !this.target) this.target = this.findSpot(); this.want = Math.max(0, (this.want || 0) - dt); if (this.want && this.target) { this.want = 0; this.land(this.findSpot() ?? this.target); }   // E pressed a little early still lands
    } else if (this.mode === 'landing') {
      const L = this.L; L.t = Math.min(1, L.t + dt / L.T); const t = L.t, t2 = t * t, t3 = t2 * t;
      const old = this.pos.clone(); this.pos.set(0, 0, 0).addScaledVector(L.p0, 2 * t3 - 3 * t2 + 1).addScaledVector(L.v0, t3 - 2 * t2 + t).addScaledVector(L.p1, -2 * t3 + 3 * t2).addScaledVector(L.v1, t3 - t2);
      this.quat.slerpQuaternions(L.q0, L.q1, smoothstep(t, .25, .95)); this.speed01 = clamp(this.pos.distanceTo(old) / Math.max(dt, .001) / 11, 0, 1) * (1 - t); this.climb = .6 * (1 - t); this.target = null;
      if (t >= 1) { this.mode = 'landed'; this.vel.set(0, 0, 0); this.landings++; this.on.land?.(this.surface); }
    } else if (this.mode === 'landed') {
      this.speed01 = 0; this.climb = 0; const n = this.surface.normal, wish = V();
      const up = Math.abs(n.dot(d)) > .8 ? UP : d; const f = up.clone().addScaledVector(n, -up.dot(n)).normalize(), r = V().crossVectors(f, n);
      wish.addScaledVector(f, T ? 1 : k.fwd - k.back).addScaledVector(r, k.right - k.left);
      if (wish.lengthSq() > .01 && !this.surface.flower && !this.surface.perch) { wish.normalize(); this.walk = 1; const probe = this.pos.clone().addScaledVector(n, .12); let h = W.raycast(probe, wish, .24);   // something ahead: climb onto it
        if (!h || h.normal.dot(n) > .75) { probe.addScaledVector(wish, dt * 1.15).addScaledVector(n, .2); h = W.raycast(probe, n.clone().negate(), .95) ?? W.closest(probe.addScaledVector(n, -.25).addScaledVector(wish, .06), .9); }
        if (h) { h = this.settle(h); const nn = n.clone().lerp(h.normal, 1 - Math.exp(-8 * dt)).normalize(), side = this.pos.clone().addScaledVector(wish, dt * 1.15); this.surface = { ...h, normal: nn }; const goal = h.point.addScaledVector(nn, FEET), off = goal.clone().sub(side); this.pos.copy(side).addScaledVector(off, 1 - Math.exp(-16 * dt)); this.quat.slerp(frame(nn, wish, new THREE.Quaternion()), 1 - Math.exp(-7 * dt)); } }
      if (k.up) this.takeOff();
    }
    this.sync(dt); this.updateCamera(dt);
  }
  sync(dt) { const b = this.butterfly; b.root.position.copy(this.pos); b.root.quaternion.copy(this.quat); b.update(dt, { landed: this.landed || this.mode === 'menu', speed01: this.speed01, climb: this.climb, boost: this.boost, walk: this.walk }); }
  /** Moves by one small step. Corners push from several sides, so contacts are solved together and a step that would end inside or behind a surface is undone. */
  step(dt) {
    const W = this.world, from = (this._from ??= V()).copy(this.pos), v = this.vel; this.pos.addScaledVector(v, dt);
    let free = false; for (let i = 0; i < 5; i++) { const h = W.closest(this.pos, R_BODY); if (!h || h.distance > R_BODY - .004) { free = true; break; } this.pos.copy(h.point).addScaledVector(h.normal, R_BODY); const q = v.dot(h.normal); if (q < 0) v.addScaledVector(h.normal, -q); }
    const m = (this._m ??= V()).subVectors(this.pos, from), l = m.length(), cross = l > 1e-5 && W.raycast(from, m.multiplyScalar(1 / l), l + .05);
    if (cross || !free) { const c = W.closest(this.pos, R_BODY), c0 = W.closest(from, R_BODY); if (cross || (c && c.distance < .16 && (!c0 || c.distance < c0.distance))) { this.pos.copy(from); v.multiplyScalar(.4); if (c0) { const q = v.dot(c0.normal); if (q < 0) v.addScaledVector(c0.normal, -q); } } }
  }
  updateCamera(dt) {
    const c = this.camera, d = this.dir(), land = this.mode === 'landed'; const want = land ? 1.75 : this.indoor ? 1.8 : 2.5 + this.speed01 * .8; this.camDist = damp(this.camDist, want, 3, dt);
    const W = this.world, up = land ? this.surface.normal : UP, lift = land ? .22 : .42, top = W.raycast(this.pos, up, lift + .2);   // keep the pivot under low ceilings
    const tgt = this.pos.clone().addScaledVector(up, top ? Math.max(.02, Math.min(lift, top.distance - .2)) : lift);
    this.camTgt ??= tgt.clone(); if (this.snapCam) { this.camTgt.copy(tgt); this.camA = this.camB = 0; this.snapCam = false; } this.camTgt.lerp(tgt, 1 - Math.exp(-(land ? 7 : 11) * dt));
    { const o = V().subVectors(this.camTgt, this.pos), l = o.length(); if (l > .01) { const h = W.raycast(this.pos, o.multiplyScalar(1 / l), l + .15); if (h) this.camTgt.copy(this.pos).addScaledVector(o, Math.max(0, h.distance - .15)); } }
    // backed into a wall: swing over or around the butterfly instead of pushing through
    const at = (a, b) => { const y = this.yaw + a, p = clamp(this.pitch - b, -1.35, 1.2), q = Math.cos(p); return V().set(-Math.sin(y) * q, -Math.sin(p), -Math.cos(y) * q); }, room = v => { const h = W.raycast(this.camTgt, v, this.camDist + .3); return h ? h.distance - .28 : this.camDist; };
    let a = 0, b = 0, best = room(at(0, 0)); if (best < Math.min(1.3, this.camDist * .75)) for (const [x, y] of [[0, .5], [0, 1], [.7, .2], [-.7, .2], [1.3, .3], [-1.3, .3], [.7, .8], [-.7, .8]]) { const r = room(at(x, y)) - (Math.abs(x) + y) * .28 + (Math.sign(x) === Math.sign(this.camA || 0) ? .15 : 0); if (r > best + .2) { best = r; a = x; b = y; } }
    this.camA = damp(this.camA || 0, a, 5, dt); this.camB = damp(this.camB || 0, b, 5, dt); const back = at(this.camA, this.camB), dist = clamp(room(back), .02, this.camDist);
    this.curDist = this.curDist === undefined || dist < this.curDist ? dist : damp(this.curDist, dist, 4, dt);   // shorten at once, lengthen gently
    c.position.copy(this.camTgt).addScaledVector(back, this.curDist); for (let i = 0; i < 3; i++) { const h = W.closest(c.position, .2); if (!h) break; c.position.copy(h.point).addScaledVector(h.normal, .201); }
    { const o = V().subVectors(c.position, this.pos), l = o.length(), h = l > .01 && W.raycast(this.pos, o.multiplyScalar(1 / l), l + .12); if (h) c.position.copy(this.pos).addScaledVector(o, Math.max(.02, h.distance - .14)); }
    for (let i = 0; i < 6 && W.closest(c.position, .13); i++) c.position.lerp(this.pos, i < 5 ? .4 : 1);   // still scraping: come closer, the butterfly itself always has room
    const near = c.position.distanceTo(this.pos); this.hidden = near < (this.hidden ? .62 : .5); this.butterfly.root.visible = !this.hidden;   // too close to frame: do not fill the screen with a wing
    d.copy(at(this.camA, this.camB)).negate();
    c.lookAt(this.camTgt.clone().addScaledVector(d, 6)); this.fov = damp(this.fov, 58 + this.speed01 * 12 + (this.boost && !land ? 5 : 0), 4, dt); if (Math.abs(c.fov - this.fov) > .01) { c.fov = this.fov; c.updateProjectionMatrix(); }
  }
}
