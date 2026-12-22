// Forest animals: does, foxes and rabbits living their own life, and jays that chase the butterfly when it comes too close.
import * as THREE from 'three';
import { clone } from 'three/addons/utils/SkeletonUtils.js';
import { furnish, shells } from '../world/fur.js';
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), { damp, clamp, lerp } = THREE.MathUtils, UP = V(0, 1, 0), DOWN = V(0, -1, 0), rand = (a, b) => a + Math.random() * (b - a), any = l => l[Math.floor(Math.random() * l.length)];
const turn = (a, b, k) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a)) * k;

// walk, run: ground speed (units/s) of the clips. shy: distance under which a fast butterfly frightens it, calm: speed it tolerates.
const LAND = {
  deer: { walk: 1.8, run: 7.2, pace: 1.5, dash: 8.5, half: .8, eye: 2.2, side: .5, shy: 8, calm: 7.5, home: 17, rest: ['graze', 'graze', 'idle'], watch: 'alert', blob: [.75, 1.35] },
  fox: { walk: .95, run: 4.7, pace: 1.2, dash: 6.5, half: .45, eye: .8, side: .3, shy: 5, calm: 5, home: 24, rest: ['sniff', 'idle', 'sit'], watch: 'sit', blob: [.36, .75] },
  rabbit: { run: 3.44, walk: 3.44, pace: 1.7, dash: 6, half: .22, eye: .4, side: .2, shy: 4.5, calm: 3, home: 9, rest: ['graze', 'graze', 'idle', 'alert'], watch: 'alert', blob: [.24, .36] } };
const WARN = 13, TRIGGER = 7.5, LEASH = 24, CHASE = 5, COOL = 16;   // jay: sees you, attacks, gives up beyond, gives up after, rests

class Actor {
  constructor(gltf, name, blob) {
    this.name = name; this.root = clone(gltf.scene); this.root.traverse(o => { o.frustumCulled = false; if (o.isMesh) { o.castShadow = false; o.receiveShadow = true; } }); this.mixer = new THREE.AnimationMixer(this.root); this.clips = {}; this.shells = shells(this.root); this.shells(0); this.share = 1;
    for (const c of gltf.animations) this.clips[c.name] = this.mixer.clipAction(c); this.pos = V(); this.yaw = 0; this.tilt = 0; this.wait = 0; this.now = null; this.blob = blob; this.skip = Math.random();
  }
  play(n, fade = .3, scale = 1) { const a = this.clips[n] ?? this.clips.idle ?? this.clips.perch; if (!a) return; a.timeScale = scale; if (this.now === a) return; a.reset().setEffectiveWeight(1).play(); a.time = Math.random() * a.getClip().duration * (fade > .2 ? 1 : 0); if (this.now) a.crossFadeFrom(this.now, fade); this.now = a; }
  /** Animates only what can be seen; far animals at half rate. */
  show(dt, cam, frustum, far, fur) { const D = this.pos.distanceTo(cam.position), on = D < far && frustum.intersectsSphere(S.set(this.pos, 2.5)); this.root.visible = on; if (this.blob) this.blob.visible = on && D < 40; this.dist = D; if (on) this.shells(D > 26 ? 0 : Math.max(fur && 3, this.share * fur * clamp(6.5 / D, 0, 1))); this.acc = (this.acc || 0) + dt; if (on && (D < 25 || (this.odd = !this.odd))) { this.mixer.update(this.acc); this.acc = 0; } if (this.acc > .5) this.acc = 0; }
}
const S = new THREE.Sphere(), F = new THREE.Frustum(), M = new THREE.Matrix4(), T1 = V(), T2 = V();

export class Fauna {
  constructor(world, scene, gltfs, quality) { const count = quality.fauna;
    this.W = world; this.on = {}; this.land = []; this.jays = []; this.roots = []; const R = world.layout.radius;
    for (const [n, g] of Object.entries(gltfs)) if (g) furnish(g, n, quality.msaa); this.fur = quality.fur;
    const cv = Object.assign(document.createElement('canvas'), { width: 64, height: 64 }), x = cv.getContext('2d'), gr = x.createRadialGradient(32, 32, 2, 32, 32, 31); gr.addColorStop(0, '#000c'); gr.addColorStop(1, '#0000'); x.fillStyle = gr; x.fillRect(0, 0, 64, 64); const shade = new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, depthWrite: false, opacity: .55, polygonOffset: true, polygonOffsetFactor: -3 }), plane = new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2);
    const make = (n, shadow) => { let b = null; if (shadow) { b = new THREE.Mesh(plane, shade); b.scale.set(shadow[0], 1, shadow[1]); scene.add(b); this.roots.push(b); } const a = new Actor(gltfs[n], n, b); scene.add(a.root); this.roots.push(a.root); return a; };
    for (const n of ['deer', 'fox', 'rabbit']) if (gltfs[n]) for (let i = 0; i < count[n]; i++) { const a = make(n, LAND[n].blob); a.k = LAND[n]; a.root.scale.setScalar(rand(.93, 1.05)); this.land.push(a); }
    if (gltfs.jay) { for (let i = 0; i < count.jay; i++) { const a = make('jay'); a.vel = V(); this.jays.push(a); }
      const a = this.jays[0]; if (a) { a.play('perch', 0); a.mixer.update(.01); a.root.updateMatrixWorld(true); this.foot = new THREE.Box3().setFromObject(a.root, true).min.y; } }
    this.R = R; this.reset();
  }
  /** New places for everyone. */
  reset() {
    const L = this.W.layout; let deer = null; this.warned = false; this.grace = 14; this.hits = 0; this.attacker = null;
    for (const a of this.land) { const near = a.name === 'deer' && deer ? deer : null; a.home = near ? near.home : this.ground(V(), 0, this.R - 14, a.k, (x, z) => Math.hypot(x - L.spawn[0], z - L.spawn[1]) > 12 && this.land.every(b => b === a || !b.home || Math.hypot(b.home.x - x, b.home.z - z) > 22)) ?? V(30, 0, -10); if (a.name === 'deer') deer = near ? null : a;
      a.pos.copy(near ? this.ground(a.home, 2.5, 8, a.k) ?? a.home : a.home); a.yaw = rand(0, 6.28); a.state = 'rest'; a.wait = rand(2, 9); a.play(any(a.k.rest), 0); this.setLand(a, 1); }
    const spots = []; for (const a of this.jays) { const p = this.perch(p => Math.hypot(p.x - L.spawn[0], p.z - L.spawn[1]) > 26 && Math.hypot(p.x - L.cabin[0], p.z - L.cabin[1]) > 16 && spots.every(q => q.distanceTo(p) > 34)); a.home = p ?? V(0, -50, 0); a.off = !p; if (p) spots.push(p); a.pos.copy(a.home); a.yaw = rand(0, 6.28); a.vel.set(0, 0, 0); a.state = 'perch'; a.cool = 0; a.wait = rand(2, 6); a.play('perch', 0); a.root.position.copy(a.pos); a.root.rotation.set(0, a.yaw, 0); }
  }
  /** A clear, dry, flat spot around c. */
  ground(c, min, max, k, ok) {
    const W = this.W, L = W.layout; for (let i = 0; i < 90; i++) { const a = rand(0, 6.283), r = Math.sqrt(rand((min / max) ** 2, 1)) * max, x = c.x + Math.cos(a) * r, z = c.z + Math.sin(a) * r; if (Math.hypot(x, z) > this.R - 8 || Math.hypot(x - L.cabin[0], z - L.cabin[1]) < 13 || Math.hypot(x - L.menu[0], z - L.menu[1]) < 7 || W.water.at(x, z) > -90 || W.water.at(x + 1.5, z) > -90 || W.water.at(x - 1.5, z) > -90 || W.water.at(x, z + 1.5) > -90 || W.water.at(x, z - 1.5) > -90 || (ok && !ok(x, z))) continue;
      const y = W.sample(x, z); if (Math.abs(W.sample(x + 1, z) - y) + Math.abs(W.sample(x, z + 1) - y) > .7) continue; T1.set(x, y + k.eye * .55, z); const h = W.closest(T1, k.half + .25); if (h && h.kind > 0) continue; return V(x, y, z); } return null; }
  /** Free straight way on foot? */
  path(a, b, k) { const W = this.W, d = T1.set(b.x - a.x, 0, b.z - a.z), l = d.length(); if (l < .5) return false; const nx = -d.z / l * (k.side + .25), nz = d.x / l * (k.side + .25), n = Math.ceil(l / 1.2);
    for (let i = 0; i < n; i++) { const p = i / n, q = (i + 1) / n, ax = a.x + d.x * p, az = a.z + d.z * p, bx = a.x + d.x * q, bz = a.z + d.z * q, ya = W.sample(ax, az), yb = W.sample(bx, bz); if (Math.abs(yb - ya) / (l / n) > .62 || W.water.at(bx, bz) > -90) return false; }
    for (const s of [-1, 0, 1]) for (const h of [.35, .8]) { let px = a.x + nx * s, pz = a.z + nz * s, py = W.sample(px, pz) + k.eye * h; for (let i = 1; i <= Math.ceil(l / 4); i++) { const t = Math.min(1, i * 4 / l), x = a.x + d.x * t + nx * s, z = a.z + d.z * t + nz * s, y = W.sample(x, z) + k.eye * h; T2.set(x - px, y - py, z - pz); const m = T2.length(); if (m > .01) { const hit = W.raycast(V(px, py, pz), T2.multiplyScalar(1 / m), m); if (hit && hit.kind > 0) return false; } px = x; py = y; pz = z; } } return true; }
  perch(ok) { const L = this.W.layout, trees = this._t ??= ['tree_giant_a', 'tree_giant_b', 'tree_giant_c', 'tree_mid_a', 'tree_mid_b', 'stump_a'].flatMap(n => L.objects[n] ?? []).filter(o => Math.hypot(o[0], o[2]) < this.R - 8); if (!trees.length) return null;
    for (let i = 0; i < 900; i++) { const o = any(trees), a = rand(0, 6.283), r = rand(.3, 4.5), x = o[0] + Math.cos(a) * r, z = o[2] + Math.sin(a) * r, g = this.W.sample(x, z), h = this.W.raycast(V(x, g + 8, z), DOWN, 7); if (!h || h.kind <= 0 || h.normal.y < .72 || h.point.y - g < 1.6 || (ok && !ok(h.point))) continue; const p = h.point.clone(); if (this.W.raycast(T1.copy(p).addScaledVector(UP, .25), UP, 1.4)) continue; T1.copy(p); T1.y += 1; const c = this.W.closest(T1, .62); if (c) continue; p.y -= .02; return p; } return null; }
  setLand(a, dt) { const W = this.W, h = a.k.half, s = Math.sin(a.yaw), c = Math.cos(a.yaw), f = W.sample(a.pos.x + s * h, a.pos.z + c * h), b = W.sample(a.pos.x - s * h, a.pos.z - c * h); a.pos.y = (f + b) / 2; a.tilt = damp(a.tilt, Math.atan2(b - f, h * 2), 8, dt); a.root.position.copy(a.pos); a.root.rotation.set(a.tilt, a.yaw, 0, 'YXZ'); if (a.blob) { a.blob.position.copy(a.pos); a.blob.position.y += .05; a.blob.rotation.copy(a.root.rotation); } }

  update(dt, cam, fly, play, wx) {
    F.setFromProjectionMatrix(M.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); const speed = play ? fly.vel.length() : 0, p = fly.pos, still = !play || fly.landed;
    for (const a of this.land) { this.stepLand(a, dt, p, speed, still); a.show(dt, cam, F, a.name === 'rabbit' ? 45 : 75, this.fur);
      // soft body: the butterfly is pushed aside instead of flying through
      if (play && a.dist < 12 && fly.mode === 'fly') { const k = a.k, s = Math.sin(a.yaw), c = Math.cos(a.yaw), y = a.pos.y + k.eye * .55, t = clamp((p.x - a.pos.x) * s + (p.z - a.pos.z) * c, -k.half, k.half); T1.set(p.x - a.pos.x - s * t, (p.y - y) * .8, p.z - a.pos.z - c * t); const d = T1.length(), r = k.side + .45; if (d < r && d > .001) fly.vel.addScaledVector(T1, (r - d) / d * 40 * dt); } }
    // hair budget: the closest animal gets all of it, the next ones less and less
    [...this.land, ...this.jays].filter(a => a.dist < 26).sort((a, b) => a.dist - b.dist).forEach((a, i) => { a.share = [1, .6, .4][i] ?? .25; });
    if (play) this.grace -= dt; for (const a of this.jays) if (!a.off) { this.stepJay(a, dt, fly, play, wx); a.show(dt, cam, F, 90, this.fur); }
  }
  stepLand(a, dt, p, speed, still) {
    const k = a.k, D = Math.hypot(a.pos.x - p.x, a.pos.z - p.z) + Math.abs(p.y - a.pos.y - 1) * .6; a.wait -= dt;
    if (a.state !== 'flee' && !still && D < k.shy && speed > k.calm) { const away = Math.atan2(a.pos.z - p.z, a.pos.x - p.x); let to = null; for (let i = 0; i < 14 && !to; i++) { const an = away + rand(-1, 1) * (.3 + i * .12), r = rand(9, 17), q = this.ground(V(a.pos.x + Math.cos(an) * r, 0, a.pos.z + Math.sin(an) * r), 0, 2, k); if (q && this.path(a.pos, q, k)) to = q; }
      if (to) { a.state = 'flee'; a.to = to; a.play('run', .15, k.dash / k.run); this.on.flee?.(a); } else if (a.state !== 'watch') { a.state = 'watch'; a.wait = 2.5; a.play(k.watch, .2); } }
    if (a.state === 'rest' || a.state === 'watch') {
      if (a.state === 'rest' && !still && D < k.shy * 1.15 && speed > k.calm * .55) { a.state = 'watch'; a.wait = rand(2, 4); a.play(k.watch, .25); }
      if (a.wait <= 0) { if (a.state === 'rest' && Math.random() < .7 || a.name === 'rabbit') { let q = null; for (let i = 0; i < 4 && !q; i++) { const c = this.ground(a.home, 0, k.home, k); if (c && c.distanceTo(a.pos) > 2 && c.distanceTo(a.pos) < 14 && this.path(a.pos, c, k)) q = c; } if (q) { a.state = 'walk'; a.to = q; a.play(k.walk === k.run ? 'run' : 'walk', .3, k.pace / k.walk); return; } } a.state = 'rest'; a.wait = rand(5, 14); a.play(any(k.rest), .5); }
      this.setLand(a, dt);
    } else { const run = a.state === 'flee', dx = a.to.x - a.pos.x, dz = a.to.z - a.pos.z, l = Math.hypot(dx, dz), v = (run ? k.dash : k.pace) * Math.min(1, .35 + l / (run ? 2.5 : 1)); if (l < .25) { if (run) a.home.lerp(a.pos, .5); a.state = run ? 'watch' : 'rest'; a.wait = rand(3, 8); a.play(run ? k.watch : any(k.rest), .4); return; }
      const w = Math.atan2(dx, dz), off = Math.abs(Math.atan2(Math.sin(w - a.yaw), Math.cos(w - a.yaw))); a.yaw = turn(a.yaw, w, 1 - Math.exp(-(run ? 7 : 3.5) * dt)); const s = v * clamp(1.25 - off, .12, 1) * dt; a.pos.x += dx / l * Math.min(s, l); a.pos.z += dz / l * Math.min(s, l); this.setLand(a, dt); }
  }
  stepJay(a, dt, fly, play, wx) {
    const p = fly.pos, W = this.W; a.wait -= dt; a.cool = Math.max(0, a.cool - dt); const D = a.pos.distanceTo(p), seen = play && fly.mode === 'fly' && !fly.indoor && wx.rain < .5, trig = TRIGGER * (this.shy ?? 1);
    if (a.state === 'perch' || a.state === 'warn') {
      a.pos.copy(a.home); const face = play && D < WARN + 4 && a.cool < COOL - 3; if (face) a.yaw = turn(a.yaw, Math.atan2(p.x - a.pos.x, p.z - a.pos.z), 1 - Math.exp(-5 * dt)); a.root.position.copy(a.pos); a.root.position.y -= this.foot; a.root.quaternion.setFromAxisAngle(UP, a.yaw);
      if (a.state === 'perch') { if (a.wait <= 0) { a.wait = rand(3, 8); a.play(Math.random() < .35 ? 'peck' : 'perch', .3); }
        if (seen && !this.attacker && !a.cool && this.grace <= 0 && D < WARN * (this.shy ?? 1) && !W.raycast(T1.copy(a.pos).addScaledVector(UP, .6), T2.copy(p).sub(T1).normalize(), D - .8)) { a.state = 'warn'; a.wait = 1.7; a.play('perch', .2, 1.6); this.on.warn?.(a); } }
      else if (!seen || D > WARN + 5) { a.state = 'perch'; a.cool = 4; a.wait = 3; }
      else if (a.wait <= 0 && D < trig && !this.attacker) { a.state = 'chase'; this.attacker = a; a.wait = CHASE; a.vel.set(Math.sin(a.yaw), .9, Math.cos(a.yaw)).multiplyScalar(4); a.pos.y -= this.foot; a.play('flap', .15); this.on.attack?.(a); }
      return; }
    // in the air
    const goal = T1; let top = 8.6;
    if (a.state === 'chase') { goal.copy(p).addScaledVector(fly.vel, clamp(D / 14, 0, .4)); if (D < 5) top = 10; a.play(D < 4.5 && a.pos.y > p.y ? 'dive' : 'flap', .15, 1.15);
      if (D < .75) { T2.copy(a.vel).setY(0).normalize(); fly.hit(T2); this.hits++; this.on.hit?.(a); this.leave(a); } else if (!seen || a.wait <= 0 || p.distanceTo(a.home) > LEASH) { this.on.escape?.(a); this.leave(a); } }
    else { const h = T2.copy(a.home); h.y -= this.foot; const l = a.pos.distanceTo(h); goal.copy(h); if (l > 3.5) goal.y += 2.2; else goal.y += Math.max(0, l - .8) * .5; top = l < 5 ? 1.6 + l * 1.1 : 7.5; a.play(l > 8 && a.vel.y < 0 ? 'glide' : 'flap', .25);
      if (l < .35) { a.state = 'perch'; a.wait = rand(3, 6); a.play('perch', .12); a.vel.set(0, 0, 0); return; } if (a.wait <= -16 && a.dist > 30) { a.pos.copy(h); return; } }
    goal.sub(a.pos); const gl = goal.length(); goal.multiplyScalar(top / Math.max(gl, .01)); const v = a.vel, sp = v.length();
    if (sp > .5 && gl > 1.2) { const d = T2.copy(v).multiplyScalar(1 / sp), h = W.raycast(a.pos, d, 1 + sp * .45); if (h) goal.addScaledVector(h.normal, 9).addScaledVector(UP, 4); }
    const acc = a.state === 'chase' ? 2.7 : gl < 3 ? 6 : 2.2; v.x = damp(v.x, goal.x, acc, dt); v.y = damp(v.y, goal.y, acc, dt); v.z = damp(v.z, goal.z, acc, dt);
    const m = v.length() * dt; if (m > 1e-5 && gl > .9) { const h = W.raycast(a.pos, T2.copy(v).normalize(), m + .3); if (h) { v.addScaledVector(h.normal, -v.dot(h.normal) * 1.4); } } const was = (a.was ??= V()).copy(a.pos); a.pos.addScaledVector(v, dt); { const mv = T2.subVectors(a.pos, was), ml = mv.length(), h = ml > 1e-4 && W.raycast(was, mv.multiplyScalar(1 / ml), ml + .02); if (h) { a.pos.copy(was).addScaledVector(h.normal, .03); v.addScaledVector(h.normal, Math.max(0, -v.dot(h.normal)) + 1.5); } } const g = W.sample(a.pos.x, a.pos.z) + .5; if (a.pos.y < g) { a.pos.y = g; v.y = Math.max(v.y, 1); }
    const hs = Math.hypot(v.x, v.z), py = a.yaw; if (hs > .4) a.yaw = turn(a.yaw, Math.atan2(v.x, v.z), 1 - Math.exp(-7 * dt)); a.bank = damp(a.bank || 0, clamp((a.yaw - py) / Math.max(dt, .001) * -.3, -.9, .9), 5, dt); a.pit = damp(a.pit || 0, clamp(-Math.atan2(v.y, hs + 1), -.8, .9), 6, dt); a.root.position.copy(a.pos); a.root.rotation.set(a.pit, a.yaw, a.bank, 'YXZ');
  }
  leave(a) { a.state = 'home'; a.cool = COOL; a.wait = 0; this.attacker = null; a.vel.y = Math.max(a.vel.y, 3); }
}
