// The trailer, shot by shot. Each shot flies the butterfly and the camera along smooth curves inside the real game.
// Cuts fall on the beat of the score below (120 bpm, half a second per beat).
export const FPS = 60;
const deer = (i, clip, x, z, yaw, o = {}) => ({ n: 'deer', i, clip, x, z, yaw, ...o }), beast = (n, clip, x, z, yaw, o = {}) => ({ n, i: 0, clip, x, z, yaw, ...o });
// points are [x, height above the ground, z]; `abs` uses world heights; look: 'fly' or points
export const SHOTS = [
  { name: 'dawn', dur: 3, fly: [[5.6, 2.45, 47], [4.6, 2.2, 42.4], [3.6, 2.8, 38], [2.5, 2.6, 33.6], [2, 3.0, 29]], cam: [[6.6, 2.0, 49.6], [5.5, 1.85, 45], [4.3, 2.5, 40.5], [3.2, 2.6, 36.2], [2.5, 3.1, 31.7]], fov: [44, 52] },
  { name: 'land', dur: 2.5, flower: 5, land: 1.25, fly: [[-2.6, 1.5, 1.6], [-1.3, .95, 1.0], [-.25, .62, .2]], cam: [[1.5, .62, 1.95], [1.2, .8, 1.7], [1.0, 1.12, 1.5]], look: [[-.35, .45, .2], [0, .12, 0], [0, .06, 0]], fov: [46, 42], dof: .5, asleep: true, bloomAt: 1.3 },
  { name: 'wave', dur: 2.5, flower: 5, land: 0, fly: [[0, .12, 0], [.8, 1.0, 1.1], [1.9, 1.9, 2.9], [2.7, 2.9, 5.2], [3.5, 4.1, 7.1]], rel: true, cam: [[3.2, 1.3, 5], [3.9, 2.7, 7], [4.5, 4.4, 9.4]], look: [[0, .3, 0], [-.6, .4, -2], [-1, .4, -4]], fov: [52, 60], asleep: true, bloomAt: -.35, wave: true },
  { name: 'species', dur: 3, swap: .375, fly: [[2.4, 2.0, 21.5], [3.8, 2.2, 18.4], [4.6, 2.1, 14.6], [4.4, 2.2, 10.8], [3, 2.2, 7]], side: [[1.75, .35, -1.15], [1.65, .5, -.6], [1.5, .55, .1], [1.55, .45, .8]], fov: [46, 46], dof: .4 },
  { name: 'deer', dur: 1.5, species: 'peacock', beasts: [deer(0, 'alert', 3.3, 21.2, -.95), deer(1, 'graze', 5.8, 17.4, -1.9), beast('rabbit', 'graze', 1.2, 22.4, .7)], fly: [[-.1, 2.2, 24.6], [.5, 2.4, 23.9], [1.05, 2.15, 23.1], [1.6, 2.25, 22.6]], cam: [[.7, 1.35, 27.6], [1.2, 1.5, 27], [1.6, 1.65, 26.4]], look: [[2.1, 1.6, 21.5], [2.6, 1.8, 21.3]], fov: [42, 40], dof: .3, focus: 5.4 },
  { name: 'fox', dur: 1.5, species: 'machaon', beasts: [beast('fox', 'sit', 2, 23.4, .35)], fly: [[.4, 1.1, 24.2], [1.2, 1.35, 24.4], [2.1, 1.42, 24.3], [3.1, 1.3, 23.9]], cam: [[1.5, .75, 27], [2.0, .8, 26.7], [2.3, .85, 26.4]], look: [[1.8, .78, 23.2], [2.0, .82, 23.2]], fov: [40, 38], dof: .35, focus: 3.2 },
  { name: 'cabin', dur: 2, species: 'morpho', cabin: true, abs: true, fly: [[71.5, 3.3, 19.2], [71.3, 3.0, 17.8], [70.6, 3.0, 16.6], [70, 2.75, 15.9]], cam: [[71.2, 3.45, 20.9], [71.6, 3.35, 19.9], [72.1, 3.2, 18.8]], fov: [62, 56] },
  { name: 'storm', dur: 2, weather: 'storm', fly: [[4.8, 2.6, 24], [4.2, 3.2, 20], [3.2, 2.7, 16], [2.8, 3.1, 12]], cam: [[5.3, 2.9, 26.2], [4.7, 3.4, 22.2], [3.8, 3.1, 18.2], [3.2, 3.4, 14.2]], fov: [50, 57], flash: [.35, 1.25] },
  { name: 'jay', dur: 2, weather: 'storm', jay: true, fly: [[3.8, 2.3, 26], [2.4, 2.8, 22.6], [3.3, 2.3, 19], [4.5, 2.8, 15.4], [4.3, 2.4, 12]], front: true, fov: [50, 52], flash: [1.05] },
  { name: 'snow', dur: 2, weather: 'snow', fly: [[3.6, 1.5, -38], [3.0, 1.9, -40.4], [2.4, 2.4, -43], [2.6, 3.2, -46]], cam: [[4.4, 1.6, -35.7], [3.7, 1.9, -38.2], [3.1, 2.3, -40.7], [2.9, 2.8, -43.5]], fov: [56, 60] },
  { name: 'wake', dur: 2, cave: 1.2 },
  { name: 'giant', dur: 3, cave: 6.7 },
  { name: 'title', dur: 3, menu: true },
];
export const TOTAL = +SHOTS.reduce((t, s) => t + s.dur, 0).toFixed(3);

if (typeof window !== 'undefined') {
  const mix = (a, b, k) => a + (b - a) * k, sm = k => k * k * (3 - 2 * k);
  /** Catmull-Rom through the points, k = 0..1. */
  const at = (P, k) => { const n = P.length - 1; if (n < 1) return [...P[0]]; const x = Math.min(.99999, Math.max(0, k)) * n, i = Math.floor(x), t = x - i, p = j => P[Math.min(n, Math.max(0, j))].map((v, c) => j < 0 ? 2 * P[0][c] - P[1][c] : j > n ? 2 * P[n][c] - P[n - 1][c] : v), [a, b, c, d] = [p(i - 1), p(i), p(i + 1), p(i + 2)]; return b.map((_, q) => .5 * (2 * b[q] + (c[q] - a[q]) * t + (2 * a[q] - 5 * b[q] + 4 * c[q] - d[q]) * t * t + (3 * b[q] - a[q] - 3 * c[q] + d[q]) * t ** 3)); };
  const g = window.__papillon, IDS = ['monarch', 'morpho', 'machaon', 'peacock', 'brimstone', 'admiral', 'apollo', 'skipper'];
  if (g) g.manual = true;
  let s, t, V3, pos, bloomed, ids, last;
  const hold = (dt) => { g.step(dt); };
  function setup(name) {
    s = SHOTS.find(q => q.name === name); t = 0; bloomed = false; last = null; reseed(SHOTS.indexOf(s) * 977 + 11); const { W, fly, fauna, weather, post } = g; V3 = fly.pos.constructor; ids = Object.keys(W.butterflies); fauna.real ??= fauna.update; fauna.update = () => {};
    g.state = 'film'; g.start(); W.flowers.forEach(f => f.set(1, .15)); fly.butterfly.root.visible = true; [...fauna.land, ...fauna.jays].forEach(a => { a.root.visible = false; if (a.blob) a.blob.visible = false; });
    weather.force(s.weather || 'clear'); g.setSpecies(s.species || 'monarch'); g.ui.showHUD();
    if (s.menu) { g.toMenu(); g.ui.showMenu(); for (let i = 0; i < 3; i++) g.step(1 / FPS); return; }
    if (s.cave !== undefined) { fly.mode = 'fly'; W.cave.finishOpen(); fly.pos.set(-.6, -1.6, -65.6); fly.vel.set(0, 0, -3); fly.yaw = fly.bodyYaw = Math.PI; fly.snapCam = true; for (let i = 0; i < 90 && !W.cave.cine; i++) { fly.pos.z -= .04; g.step(1 / 60); } if (!W.cave.cine) console.error('no cine'); while (W.cave.cine && W.cave.cine.t < s.cave) g.step(1 / 60); return; }
    g.state = 'film'; if (s.asleep) { W.flowers.forEach(f => f.set(0, .1)); post.mComp.uniforms.uAll.value = 0; } else post.mComp.uniforms.uAll.value = 1;
    for (const q of s.beasts || []) { const a = fauna.land.filter(c => c.name === q.n)[q.i]; q.a = a; for (const k in a.clips) a.clips[k].stop(); a.now = null; a.play(q.clip, 0); a.clips[q.clip].time = .3 * a.clips[q.clip].getClip().duration; a.pos.set(q.x, 0, q.z); a.yaw = q.yaw; fauna.setLand(a, 1); a.root.visible = a.blob.visible = true; a.shells(g.fauna.fur); }
    if (s.jay) { const a = fauna.jays[0]; for (const k in a.clips) a.clips[k].stop(); a.now = null; a.play('flap', 0, 1.15); a.root.visible = true; }
    fly.mode = 'film'; for (let i = 0; i < 30; i++) { place(0, 1 / 30); g.step(1 / 30); } fly.butterfly.fly = 1; last = null; t = 0;
  }
  const lift = (p, abs) => { if (!abs) p[1] += Math.max(g.W.sample(p[0], p[2]), g.W.water.at(p[0], p[2]) > -90 ? g.W.water.level : -99); return p; };
  /** Where the butterfly is at time q. */
  function where(q) { const { W } = g; if (s.flower !== undefined) { const f = W.flowers[s.flower].top, o = s.rel ? at(s.fly, q / s.dur) : q >= s.land ? [0, .1, 0] : at([...s.fly, [0, .1, 0]], 1 - (1 - q / s.land) ** 1.5); return new V3(f.x + o[0], f.y + o[1], f.z + o[2]); } return new V3(...(s.curve ??= s.fly.map(p => lift([...p], s.abs)), at(s.curve, q / s.dur))); }
  function place(q, dt) {
    const { fly, W, camera, post, fauna } = g, p = where(q), a = where(q - .04), b = where(q + .04), v = b.clone().sub(a).multiplyScalar(12.5), sp = v.length(), down = s.flower !== undefined && !s.rel && q >= s.land; fly.pos.copy(p);
    if (!down && sp > .3) { const y = Math.atan2(v.x, v.z), c = where(q + .3).sub(where(q + .22)), y2 = Math.atan2(c.x, c.z), r = Math.atan2(Math.sin(y2 - y), Math.cos(y2 - y)) / .26; const e = fly.camera.rotation.clone(); e.set(Math.max(-.6, Math.min(.6, -v.y / 9 - .1)), y, Math.max(-.8, Math.min(.8, -r * .42)), 'YXZ'); const Q = fly.quat.clone().setFromEuler(e); last ? fly.quat.slerp(Q, 1 - Math.exp(-14 * dt)) : fly.quat.copy(Q); last = true; fly.bodyYaw = fly.yaw = y; }
    else if (down) { const e = fly.camera.rotation.clone(); e.set(0, fly.bodyYaw = s.yaw ?? .9, 0, 'YXZ'); const Q = fly.quat.clone().setFromEuler(e); fly.quat.slerp(Q, 1 - Math.exp(-9 * dt)); }
    fly.speed01 = Math.min(1, sp / 11); fly.climb = Math.max(-1, Math.min(1, v.y / 4)); fly.butterfly.root.position.copy(p); fly.butterfly.root.quaternion.copy(fly.quat); fly.butterfly.update(dt, { landed: down, speed01: fly.speed01, climb: fly.climb, boost: 0, walk: 0 });
    if (s.jay) { const j = fauna.jays[0], x = where(q - .27 + .09 * q / s.dur), n = where(q - .19 + .09 * q / s.dur).sub(x); x.y += .25 + .08 * Math.sin(q * 5); j.pos.copy(x); j.root.position.copy(x); j.root.rotation.set(-Math.atan2(n.y, Math.hypot(n.x, n.z)) * .7 + .05, Math.atan2(n.x, n.z), .22 * Math.sin(q * 2.6), 'YXZ'); j.shells(fauna.fur); }
  }
  function lens(q) {
    const { fly, camera, W, post } = g, k = q / s.dur; let c, l;
    if (s.side) { const o = at(s.side, k), y = s.y0 = q === 0 || s.y0 === undefined ? fly.bodyYaw : s.y0 + Math.atan2(Math.sin(fly.bodyYaw - s.y0), Math.cos(fly.bodyYaw - s.y0)) * .06; c = fly.pos.clone().add(new V3(Math.cos(y) * o[0] + Math.sin(y) * o[2], o[1], -Math.sin(y) * o[0] + Math.cos(y) * o[2])); l = fly.pos.clone(); }
    else if (s.front) { const a = where(q + .19), b = where(q + .27); const d = b.clone().sub(a).setY(0).normalize(); c = a.clone().addScaledVector(d, .35).add(new V3(d.z * .6, .3, -d.x * .6)); l = fly.pos.clone().lerp(where(q - .22), .45); l.y += .05; }
    else if (s.flower !== undefined) { const f = W.flowers[s.flower].top, o = at(s.cam, sm(k) * .6 + k * .4), w = at(s.look, sm(k)); c = f.clone().add(new V3(...o)); l = f.clone().add(new V3(...w)); }
    else { c = new V3(...at(s.camC ??= s.cam.map(p => lift([...p], s.abs)), k)); l = s.look ? new V3(...at(s.lookC ??= s.look.map(p => lift([...p])), k)) : (s.aim = q === 0 || !s.aim ? fly.pos.clone() : s.aim.lerp(fly.pos, .16)).clone(); if (!s.look) l.y += .12; }
    c.x += Math.sin(q * 1.7) * .012; c.y += Math.sin(q * 2.3 + 1) * .012; camera.position.copy(c); camera.fov = mix(s.fov[0], s.fov[1], sm(k)); camera.updateProjectionMatrix(); camera.lookAt(l); const u = post.mFinal.uniforms; u.uDof.value = s.dof || 0; u.uFocus.value = s.focus ?? c.distanceTo(fly.pos);
  }
  function frame(dt) {
    const { W, fly, U, post, fauna, weather } = g, notes = [];
    if (s.menu || s.cave !== undefined) { g.step(dt); if (s.cave !== undefined) W.marker.visible = false; g.draw(); t += dt; return notes; }
    if (s.swap) { const i = Math.min(IDS.length - 1, Math.floor(t / s.swap)); if (s.at !== i || t === 0) { s.at = i; const o = fly.butterfly; g.setSpecies(IDS[i]); const n = fly.butterfly; if (n !== o) { for (const k of ['phase', 't', 'amp', 'fly']) n[k] = o[k]; } } }
    if (s.bloomAt !== undefined && !bloomed && t >= s.bloomAt) { bloomed = true; g.bloom(W.flowers[s.flower]); }
    place(t, dt); lens(t); g.step(dt); place(t, 0); lens(t); if (s.wave) post.mComp.uniforms.uAll.value = sm(Math.min(1, Math.max(0, (t - .35) / 1.7)));   // the whole forest wakes up, as at the end of a game
    for (const q of s.beasts || []) { q.a.mixer.update(dt); q.a.root.visible = q.a.blob.visible = true; } if (s.jay) fauna.jays[0].mixer.update(dt);
    const fl = s.flash ? Math.max(0, ...s.flash.map(a => t < a ? 0 : Math.exp(-(t - a) * 7) * (.7 + .3 * Math.sin((t - a) * 60)))) : 0; if (s.weather === 'storm') U.uFlash.value = fl;
    W.marker.visible = false; const c = g.camera.position, h = W.closest(c, .12), d = fly.pos.clone().sub(c), L = d.length(), r = W.raycast(c, d.multiplyScalar(1 / L), L - .25), w = t > .4 && !(s.land && t > s.land - .4) && W.closest(fly.pos, .16);
    if (h) notes.push('camera'); if (r && r.kind >= 0) notes.push('hidden'); if (w) notes.push('wing'); g.draw(); t += dt; return notes;
  }
  const still = document.createElement('canvas'); still.width = 1920; still.height = 1080; const ctx = still.getContext('2d', { alpha: false }); ctx.imageSmoothingQuality = 'high';
  const tiny = document.createElement('canvas'); tiny.width = 16; tiny.height = 9; const tc = tiny.getContext('2d', { willReadFrequently: true });
  const grab = q => { ctx.drawImage(g.renderer.domElement, 0, 0, 1920, 1080); tc.drawImage(still, 0, 0, 16, 9); if (g.renderer.getContext().isContextLost() || tc.getImageData(0, 0, 16, 9).data.reduce((a, v, i) => i % 4 < 3 ? a + v : a, 0) < 300) throw new Error('black picture in ' + s.name + ' at ' + t.toFixed(2)); return new Promise(r => still.toBlob(r, 'image/jpeg', q)); };
  const tell = m => Object.entries(m).map(([k, v]) => `${k}:${v[0].toFixed(1)}-${v[1].toFixed(1)}s(${v[2]})`), log = (m, n) => n.forEach(k => { m[k] ??= [t, t, 0]; m[k][1] = t; m[k][2]++; });
  window.film = {
    async sheet(name, n) { setup(name); const out = [], m = {}, F = Math.round(s.dur * FPS), pick = Array.from({ length: n }, (_, i) => Math.round((i + .5) / n * F)); for (let i = 0; i < F; i++) { log(m, frame(1 / FPS)); if (pick.includes(i)) { const b = await grab(.85); out.push(btoa(String.fromCharCode(...[]) + Array.from(new Uint8Array(await b.arrayBuffer()), c => String.fromCharCode(c)).join(''))); } } return { shots: out, notes: tell(m) }; },
    async roll(name, n) { setup(name); const m = {}; for (let i = 0; i < n; i++) { log(m, frame(1 / FPS)); const b = await grab(.96); await keep(await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result); f.readAsDataURL(b); })); } return tell(m); },
  };

  // ---- the score: a small theme in D lydian, like the music of the game, that grows from a few plucked notes to the full sanctuary
  function compose(c) {
    const R = c.sampleRate, hz = m => 440 * 2 ** ((m - 69) / 12), G = (v, d) => { const n = c.createGain(); n.gain.value = v; n.connect(d); return n; }, noise = c.createBuffer(1, R, R); { const d = noise.getChannelData(0); for (let i = 0; i < R; i++) d[i] = Math.random() * 2 - 1; }
    const ir = c.createBuffer(2, R * 3, R); for (let k = 0; k < 2; k++) { const d = ir.getChannelData(k); let y = 0; for (let i = 0; i < d.length; i++) { const x = i / R; y += (Math.random() * 2 - 1 - y) * (.5 * Math.exp(-x) + .06); d[i] = y * Math.exp(-x * 2.1) * Math.min(1, x * 60); } }
    const bus = G(1, c.destination), hall = c.createConvolver(); hall.buffer = ir; const wet = G(.55, bus); hall.connect(wet);
    const out = (t, v, pan, send) => { const g = c.createGain(), p = c.createStereoPanner(); p.pan.value = pan; g.gain.value = 0; g.connect(p); p.connect(bus); const s = G(send, hall); p.connect(s); return g; };
    const pluck = (m, t, v, pan = 0) => { const g = out(t, v, pan, .55), f = hz(m); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + .004); g.gain.setTargetAtTime(0, t + .004, .34); for (const [r, a, d] of [[1, 1, 1], [2, .28, .5], [3.01, .16, .22], [5.4, .07, .06]]) { const o = c.createOscillator(), e = G(a, g); o.frequency.value = f * r; e.gain.setTargetAtTime(0, t, d * .5); o.connect(e); o.start(t); o.stop(t + 2.4); } };
    const strings = (m, t, T, v, pan = 0, cut = 1500) => { const g = out(t, v, pan, .7), l = c.createBiquadFilter(); l.type = 'lowpass'; l.Q.value = .4; l.frequency.setValueAtTime(cut * .55, t); l.frequency.linearRampToValueAtTime(cut, t + T * .7); l.connect(g); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + Math.min(.55, T * .35)); g.gain.setValueAtTime(v, t + T - .15); g.gain.linearRampToValueAtTime(0, t + T + .7); for (const d of [-7, 0, 6]) { const o = c.createOscillator(); o.type = 'sawtooth'; o.frequency.value = hz(m); o.detune.value = d; o.connect(l); o.start(t); o.stop(t + T + .8); } };
    const bass = (m, t, T, v) => { const g = out(t, v, 0, .08); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + .02); g.gain.setTargetAtTime(0, t + T * .7, .12); for (const [r, a] of [[1, 1], [2, .35], [3, .12]]) { const o = c.createOscillator(); o.frequency.value = hz(m) * r; o.connect(G(a, g)); o.start(t); o.stop(t + T + .8); } };
    const drum = (t, v, f = 62, d = .22) => { const g = out(t, v, 0, .25), o = c.createOscillator(); o.frequency.setValueAtTime(f * 2.1, t); o.frequency.exponentialRampToValueAtTime(f, t + .06); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + .003); g.gain.setTargetAtTime(0, t + .01, d); o.connect(g); o.start(t); o.stop(t + d * 7); };
    const hiss = (t, T, v, f0, f1, pan = 0, up = false) => { const g = out(t, v, pan, .3), s = c.createBufferSource(), l = c.createBiquadFilter(); s.buffer = noise; s.loop = true; l.type = 'bandpass'; l.Q.value = .8; l.frequency.setValueAtTime(f0, t); l.frequency.exponentialRampToValueAtTime(f1, t + T); s.connect(l); l.connect(g); g.gain.setValueAtTime(0, t); if (up) { g.gain.linearRampToValueAtTime(v, t + T); g.gain.linearRampToValueAtTime(0, t + T + .06); } else { g.gain.linearRampToValueAtTime(v, t + .004); g.gain.setTargetAtTime(0, t + .004, T * .3); } s.start(t, Math.random() * .8); s.stop(t + T + .5); };
    // [start, length, root, chord]
    const H = [[0, 2, 38, [57, 62, 66, 69]], [2, 2, 38, [56, 62, 64, 68]], [4, 2, 43, [59, 62, 66, 71]], [6, 2, 45, [57, 61, 64, 69]], [8, 2, 38, [57, 62, 66, 69]], [10, 2, 40, [56, 59, 64, 68]], [12, 2, 43, [59, 62, 66, 71]], [14, 2, 45, [61, 64, 69, 73]], [16, 2, 35, [59, 62, 66, 69]], [18, 2, 43, [59, 62, 66, 73]], [20, 2, 40, [59, 64, 68, 71]], [22, 2, 45, [57, 62, 64, 69]], [24, 1.5, 38, [62, 66, 69, 74]], [25.5, 1.5, 43, [62, 66, 71, 74]], [27, 3, 38, [57, 62, 66, 69, 76]]];
    for (const [t, T, root, ch] of H) { const drive = t >= 8 && t < 22, big = t >= 24 && t < 27, end = t >= 27;
      ch.forEach((m, i) => strings(m, t, T, (t < 4 ? .010 : t < 8 ? .017 : big ? .036 : end ? .024 : t >= 22 ? .012 : .021), (i - 1.5) * .35, t >= 16 && t < 20 ? 1150 : big ? 2900 : 1700)); if (big) strings(ch[3] + 12, t, T, .016, .2, 3200);
      if (t >= 4 && !end && !(t >= 22 && t < 24)) for (let q = 0; q < T; q += drive || big ? .5 : 1) bass(root, t + q, drive || big ? .42 : .9, q % 1 ? .10 : .16); if (end || t === 22) bass(root, t, T * .8, .15);
      const step = t < 4 ? .5 : .25, order = [0, 2, 1, 3, 2, 1, 3, 2]; if (!end) for (let q = 0, i = 0; q < T - .01; q += step, i++) { if (t < 4 && i % 4 === 3) continue; pluck(ch[order[i % 8] % ch.length] + 12, t + q, (t < 4 ? .085 : t >= 22 && t < 24 ? .05 + q * .02 : .062) * (i % 4 ? .75 : 1), i % 2 ? .4 : -.4); }
      if (drive || big) for (let q = 0; q < T - .01; q += .5) { drum(t + q, q % 1 ? .13 : .26, q % 1 ? 88 : 58); hiss(t + q + .25, .09, .030, 6500, 5200, .3); hiss(t + q, .05, .016, 7500, 6500, -.3); } if (t >= 16 && t < 20) for (const q of [.75, 1.25, 1.75]) drum(t + q, .15, 96, .12); }
    // the tune, first alone, then an octave up when the sanctuary wakes
    for (const [t, m, v] of [[.5, 78, .1], [1.25, 76, .08], [2, 80, .1], [3, 76, .08], [4, 78, .11], [4.75, 81, .1], [5.5, 83, .1], [6, 85, .12], [7, 81, .09], [8, 81, .12], [8.75, 78, .1], [9.5, 81, .1], [10, 83, .12], [11, 80, .1], [12, 78, .11], [12.75, 81, .1], [13.5, 86, .12], [14, 85, .12], [15, 81, .1], [20, 76, .1], [20.75, 80, .1], [21.5, 83, .11], [22, 81, .1], [23, 85, .1], [24, 86, .15], [24.75, 90, .13], [25.5, 88, .14], [26.25, 86, .12], [27, 81, .13], [27.5, 86, .11], [28, 90, .10], [28.6, 93, .07]]) { pluck(m, t, v, .1); if (t >= 24) pluck(m - 12, t, v * .7, -.15); }
    hiss(6.5, 1.5, .05, 500, 6000, 0, true); hiss(14.5, 1.5, .05, 400, 5000, 0, true); hiss(22.2, 1.8, .085, 300, 7500, 0, true); for (const t of [8, 16, 24, 27]) { drum(t, t === 24 ? .5 : .34, 44, .5); hiss(t, 2.2, t === 24 ? .075 : .04, 5200, 2600); }
  }

  // ---- sound: the game's generator plays into an offline recorder, told what happens on screen
  window.score = async url => {
    let r = 20; Math.random = () => { r = r + 0x6D2B79F5 | 0; let q = Math.imul(r ^ r >>> 15, 1 | r); q = q + Math.imul(q ^ q >>> 7, 61 | q) ^ q; return ((q ^ q >>> 14) >>> 0) / 4294967296; };
    const { createAudio } = await import(url), rate = 48000, c = new OfflineAudioContext(2, Math.ceil(TOTAL * rate), rate), a = createAudio({ context: c }), start = {}; let T = 0; for (const q of SHOTS) { start[q.name] = T; T += q.dur; }
    a.unlock(); a.setVolumes({ master: .8, music: 0, sfx: .6 }); a.setScene('game'); compose(c); const on = q => SHOTS.findLast(x => start[x.name] <= q + .001);
    const cues = [[start.land + 1.25, 'land'], [start.land + 1.3, 'bloom'], [start.jay - .1, 'jay'], [start.jay + .5, 'wings'], [start.storm + .4, 'thunder', { distance01: .35 }], [start.jay + 1.1, 'thunder', { distance01: .7 }], [start.wake + .1, 'bloom']];
    const tick = q => { const x = on(q), st = x.weather === 'storm', cave = x.cave !== undefined; a.update(.1, { speed01: x.menu || cave ? 0 : .35, flap01: x.menu || cave ? 0 : .35, landed: !!x.menu, water01: x.name === 'snow' ? .8 : x.name === 'deer' ? .15 : .05, blooms01: q < start.land + 1.3 ? .15 : q < start.species ? .6 : 1, timeOfDay01: .5, rain01: st ? .85 : 0, wind01: st ? .7 : 0, storm01: st ? .5 : 0, snow01: x.weather === 'snow' ? .3 : 0, fire01: x.cabin ? 1 : 0, indoor01: x.cabin ? .5 : 0 }); a.scheduleAhead(.3); for (const y of cues) if (!y.done && y[0] <= q + .06) { y.done = true; a.play(y[1], y[2]); } };
    tick(0); for (let q = .1; q < TOTAL - .05; q += .1) c.suspend(q).then(() => { tick(q); c.resume(); });
    const B = await c.startRendering(), L = B.getChannelData(0), R = B.getChannelData(1), w = new DataView(new ArrayBuffer(44 + L.length * 4)), str = (o, x) => [...x].forEach((h, i) => w.setUint8(o + i, h.charCodeAt())); str(0, 'RIFF'); w.setUint32(4, 36 + L.length * 4, true); str(8, 'WAVEfmt '); w.setUint32(16, 16, true); w.setUint16(20, 1, true); w.setUint16(22, 2, true); w.setUint32(24, rate, true); w.setUint32(28, rate * 4, true); w.setUint16(32, 4, true); w.setUint16(34, 16, true); str(36, 'data'); w.setUint32(40, L.length * 4, true);
    let pk = 0; for (let i = 0; i < L.length; i++) pk = Math.max(pk, Math.abs(L[i]), Math.abs(R[i])); const k = .89 / pk; for (let i = 0; i < L.length; i++) { w.setInt16(44 + i * 4, L[i] * k * 32767, true); w.setInt16(46 + i * 4, R[i] * k * 32767, true); }
    const u = new Uint8Array(w.buffer); let o = ''; for (let i = 0; i < u.length; i += 32768) o += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(o);
  };
}
