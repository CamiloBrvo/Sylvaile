import * as THREE from 'three';
import { loadWorld, KINDS } from './world/world.js';
import { U } from './world/materials.js';
import { Post } from './world/post.js';
import { Butterfly } from './game/butterfly.js';
import { Flight } from './game/flight.js';
import { createUI } from './ui/ui.js';
import { createAudio } from './audio/audio.js';

const Q = new URLSearchParams(location.search), { damp, lerp, clamp, smoothstep } = THREE.MathUtils;
const SPECIES = [
  { id: 'monarch', name: 'Monarque', latin: 'Danaus plexippus', note: 'Grand voyageur aux ailes de vitrail orangé.' },
  { id: 'admiral', name: 'Grand Sylvain', latin: 'Limenitis populi', note: 'Prince discret des lisières et des peupliers.' },
  { id: 'skipper', name: 'Échiquier', latin: 'Carterocephalus palaemon', note: 'Petit damier doré des clairières humides.' }];
const saved = (() => { try { return JSON.parse(localStorage.getItem('papillon') || '{}'); } catch { return {}; } })();
const settings = { master: .8, music: .6, sfx: .8, sensitivity: 1, invertY: false, quality: 'high', ...saved.settings };
const save = () => { try { localStorage.setItem('papillon', JSON.stringify({ settings, species })); } catch { /* private mode */ } };
let species = saved.species && SPECIES.some(s => s.id === saved.species) ? saved.species : 'monarch';
const QUAL = { low: { dpr: 1, grass: 20, steps: 14, msaa: 0, cull: .65 }, medium: { dpr: 1.25, grass: 28, steps: 20, msaa: 4, cull: .85 }, high: { dpr: 1.5, grass: 36, steps: 26, msaa: 4, cull: 1 } };

const canvas = document.getElementById('game');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance', stencil: false });
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.shadowMap.autoUpdate = false; renderer.info.autoReset = false;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(58, 1, .06, 320);
const hemi = new THREE.HemisphereLight(0x9ccfd2, 0x5f6a3a, 1.5), sun = new THREE.DirectionalLight(0xffe2ab, 5.2); const lamp = new THREE.PointLight(0xfff0d8, 0, 7, 1.2); scene.add(hemi, sun, sun.target, lamp);   // lamp: faint glow around the player so shaded bark stays readable
const order = [...SPECIES]; order.sort((a, b) => (b.id === species) - (a.id === species));
const ui = createUI({ root: document.getElementById('ui'), butterflies: order, settings }), audio = createAudio();
audio.setVolumes(settings); ui.setLoading(0);

let W, post, fly, bf = {}, others = [], state = 'loading', time = 0, blooms = 0, bloomK = 0, anims = [], scaleDyn = 1, stats, tMenu = 0, fade = 0;
const keys = { fwd: 0, back: 0, left: 0, right: 0, up: 0, down: 0, boost: 0 };
const MAP = { KeyW: 'fwd', KeyZ: 'fwd', ArrowUp: 'fwd', KeyS: 'back', ArrowDown: 'back', KeyA: 'left', KeyQ: 'left', ArrowLeft: 'left', KeyD: 'right', ArrowRight: 'right', Space: 'up', ControlLeft: 'down', KeyC: 'down', ShiftLeft: 'boost', ShiftRight: 'boost' };

function resize() { const q = QUAL[settings.quality], w = innerWidth, h = innerHeight; renderer.setPixelRatio(Math.min(devicePixelRatio, q.dpr) * scaleDyn); renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); const s = renderer.getDrawingBufferSize(new THREE.Vector2()); post?.setSize(s.x, s.y, q.msaa); if (post) post.steps = q.steps; if (W) { W.grass.uR.value = q.grass; W.motes.mat.uniforms.uPx.value = s.y; } }
const clearKeys = () => Object.keys(keys).forEach(k => keys[k] = 0);
const lock = () => { try { const p = canvas.requestPointerLock?.(); p?.catch?.(() => {}); } catch { /* not allowed */ } };

function bakeShadows() { W.showAll(); renderer.shadowMap.needsUpdate = true; renderer.setRenderTarget(null); renderer.render(scene, camera); }

function setSpecies(id) { species = id; for (const k in bf) bf[k].root.visible = k === id; fly.butterfly = bf[id]; save(); }
function toMenu() {
  state = 'menu'; ui.setPrompt(null); document.exitPointerLock?.(); clearKeys(); audio.setScene('menu'); const f = W.menuFlower; fly.mode = 'menu'; fly.pos.copy(f.top).y += .09; fly.surface = { normal: new THREE.Vector3(0, 1, 0), flower: f };
  fly.quat.setFromEuler(new THREE.Euler(0, W.menuYaw, 0)); tMenu = 0; resetFlowers();
}
function resetFlowers() { blooms = 0; anims = []; W.flowers.forEach((f, i) => { f.bloomed = false; f.set(0, .1); post.life[i].set(0, 0, 0, 0); }); post.mComp.uniforms.uAll.value = 0; stats = { t: 0, kinds: new Set(), ended: false }; ui.setProgress(0, 8); }
function start() {
  resetFlowers(); state = 'play'; audio.setScene('game'); fly.spawn(...W.layout.spawn); fly.snapCam = true; clearKeys();
  setTimeout(() => state === 'play' && ui.toast('La forêt endormie', 'Pose-toi sur les huit échinacées pour les réveiller'), 1200);
}
function bloom(f) {
  if (f.bloomed) return; f.bloomed = true; blooms++; const i = W.flowers.indexOf(f), at = f.top.clone(); audio.play('bloom'); W.motes.burst(at, 150, 2.6, 2.6, [1, .62, .28]); W.motes.burst(at, 70, 1.2, 3.4, [1, .45, .7]);
  post.life[i].set(at.x, at.y, at.z, .1);
  anims.push({ t: 0, T: 3.2, f: k => { const e = 1 - Math.pow(1 - k, 3); f.set(clamp(e * 1.02 + Math.sin(k * 9) * .03 * (1 - k), 0, 1), .1 + .9 * Math.sin(Math.min(k * 1.4, 1) * Math.PI) + .2 * k); } });
  anims.push({ t: 0, T: 4.5, f: k => { U.uWave.value.set(at.x, at.y - 1, at.z, k >= 1 ? -1 : 1 + k * 42); post.life[i].w = .1 + 27 * (1 - Math.pow(1 - k, 2)); } });
  ui.setProgress(blooms, 8); ui.toast(f.label, blooms < 8 ? `${blooms} fleur${blooms > 1 ? 's' : ''} sur 8` : 'La forêt est réveillée');
  if (blooms === 8 && !stats.ended) { stats.ended = true; audio.play('complete'); anims.push({ t: 0, T: 6, f: k => { post.mComp.uniforms.uAll.value = smoothstep(k, 0, 1); if (k >= 1 && state === 'play') { state = 'end'; document.exitPointerLock?.(); clearKeys(); ui.setPrompt(null); ui.showEnd({ timeSec: stats.t, landings: fly.landings, blooms }); } } }); }
}
const action = () => { if (state !== 'play') return; fly.toggle(); };

function bindInput() {
  addEventListener('keydown', e => { if (state !== 'play') return; const k = MAP[e.code]; if (k) { if (k === 'boost' && !keys.boost && keys.fwd) audio.play('boost'); keys[k] = 1; e.preventDefault(); } if (e.code === 'KeyE' && !e.repeat) action(); });
  addEventListener('keyup', e => { const k = MAP[e.code]; if (k) keys[k] = 0; });
  let drag = false;
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('mousedown', e => { if (state !== 'play') return; if (document.pointerLockElement === canvas) { if (e.button === 0) action(); } else { drag = true; lock(); } });
  addEventListener('mouseup', () => drag = false);
  addEventListener('mousemove', e => { if (state !== 'play' || !(document.pointerLockElement === canvas || drag)) return; const s = .0021 * settings.sensitivity; fly.look(clamp(e.movementX, -160, 160) * s, clamp(e.movementY, -160, 160) * s * (settings.invertY ? -1 : 1)); });
  document.addEventListener('pointerlockchange', () => { if (!document.pointerLockElement && state === 'play' && !Q.has('test')) { pause(); ui.showPause(); } });
  addEventListener('blur', clearKeys); addEventListener('resize', resize);
}
function pause() { if (state !== 'play') return; state = 'pause'; clearKeys(); document.exitPointerLock?.(); }
function bindUI() {
  const go = async fn => { await ui.fade(true, 450); fn(); await ui.fade(false, 900); };
  ui.on('play', () => { audio.unlock(); lock(); go(start); }); ui.on('select', id => { audio.unlock(); setSpecies(id); W.motes.burst(fly.pos, 26, .7, 1.4, [1, .8, .5]); });
  ui.on('pause', pause); ui.on('resume', () => { state = 'play'; audio.setScene('game'); lock(); }); ui.on('menu', () => go(() => { toMenu(); ui.showMenu(); }));
  ui.on('setting', (k, v) => { settings[k] = v; save(); audio.setVolumes(settings); if (k === 'quality') { scaleDyn = 1; resize(); } }); ui.on('uisound', n => audio.play(n));
  addEventListener('pointerdown', () => audio.unlock(), { once: true }); addEventListener('keydown', () => audio.unlock(), { once: true });
}

function makeOthers() {
  const ids = Object.keys(bf); for (let i = 0; i < 13; i++) { const b = new Butterfly(W.butterflies[ids[i % ids.length]], .42 + Math.random() * .3); const l = W.layout.objects[i % 2 ? 'lupine_a' : 'whiteflower_a'], h = l[(i * 37) % l.length]; b.home = new THREE.Vector3(h[0], h[1], h[2]); b.k = Math.random() * 100; b.root.position.copy(b.home); scene.add(b.root); others.push(b); } }
function updateOthers(dt) { const p = new THREE.Vector3(); for (const b of others) { b.root.visible = b.root.position.distanceTo(camera.position) < 45; b.k += dt * .55; const k = b.k; p.set(b.home.x + Math.sin(k * .7) * 4 + Math.sin(k * 2.3) * .8, 0, b.home.z + Math.cos(k * .53) * 4 + Math.cos(k * 1.9) * .8); p.y = Math.max(W.sample(p.x, p.z), W.water.level) + 1.3 + Math.sin(k * 1.3) * .6 + Math.sin(k * 5) * .15; const d = p.clone().sub(b.root.position); b.root.position.copy(p); if (d.lengthSq() > 1e-8) { const y = Math.atan2(d.x, d.z), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(clamp(-d.y / Math.max(dt, .001) / 6, -.5, .5), y, 0, 'YXZ')); b.root.quaternion.slerp(q, 1 - Math.exp(-6 * dt)); } if (b.root.visible) b.update(dt, { landed: false, speed01: .3, climb: Math.max(0, d.y * 8), boost: false }); } }

const _v = new THREE.Vector3();
function hud(dt) {
  const t = fly.target; ui.setFlight({ speed01: fly.speed01, landed: fly.landed });
  if (fly.landed) ui.setPrompt("S'envoler", 'E'); else if (t && fly.mode === 'fly' && (t.kind !== 0 || t.distance < 1.7)) ui.setPrompt(t.flower && !t.flower.bloomed ? 'Réveiller la fleur' : t.kind >= 0 ? `Se poser · ${KINDS[t.kind][1].toLowerCase()}` : 'Se poser', 'E'); else ui.setPrompt(null);
  let best = null, bd = 1e9; for (const f of W.flowers) if (!f.bloomed) { const d = f.top.distanceTo(fly.pos); if (d < bd) { bd = d; best = f; } }
  if (best) { _v.copy(best.top).sub(fly.pos); let a = fly.yaw - Math.atan2(_v.x, _v.z); ui.setCompass(Math.atan2(Math.sin(a), Math.cos(a)), bd); } else ui.setCompass(null, 0);
}
function marker() { const tt = state === 'play' && fly.mode === 'fly' ? fly.target : null, t = tt && (tt.kind !== 0 || tt.distance < 1.7) ? tt : null, m = W.marker; m.material.opacity = damp(m.material.opacity, t ? .55 : 0, 10, 1 / 60); m.visible = m.material.opacity > .02; if (t) { m.position.copy(t.point).addScaledVector(t.normal, .03); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), t.normal); m.scale.setScalar((t.flower ? .34 : .22) * (1 + .08 * Math.sin(time * 4))); } }
function blob() { // soft projected shadow of the player along the sun direction (the real shadow map is baked once)
  const b = W.blob, h = W.raycast(fly.pos, _v.copy(U.uSunDir.value).negate(), 9); b.visible = !!h && !fly.landed; if (h) { b.position.copy(h.point).addScaledVector(h.normal, .035); b.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), h.normal); b.scale.setScalar(.34 + h.distance * .06); b.material.opacity = .5 * (1 - h.distance / 9); } }

function step(dt) {
  time += dt; U.uTime.value = time; for (const a of [...anims]) { a.t = Math.min(1, a.t + dt / a.T); a.f(a.t); if (a.t >= 1) anims.splice(anims.indexOf(a), 1); }
  bloomK = damp(bloomK, blooms / 8, .8, dt); post.glow = state === 'menu' ? .7 : bloomK; W.motes.mat.uniforms.uGlow.value = bloomK; W.sky.uniforms.uGlow.value = bloomK; sun.intensity = 5.0 + 1.3 * bloomK; hemi.intensity = 1.85 + .35 * bloomK;
  const f = post.mFinal.uniforms;
  if (state === 'menu') { tMenu += dt; post.mComp.uniforms.uAll.value = 1; fly.sync(dt); const a = W.menuCam + Math.sin(tMenu * .12) * .16, r = 1.75, p = fly.pos; camera.position.set(p.x + Math.sin(a) * r, p.y + .42 + Math.sin(tMenu * .17) * .07, p.z + Math.cos(a) * r);
    const asp = camera.aspect, off = .26 * Math.min(asp / 1.6, 1.2); _v.set(Math.cos(a), 0, -Math.sin(a)); camera.lookAt(p.x - _v.x * off * 1.35, p.y - .03, p.z - _v.z * off * 1.35); if (camera.fov !== 46) { camera.fov = 46; camera.updateProjectionMatrix(); } fly.fov = 46;
    f.uDof.value = 1; f.uFocus.value = camera.position.distanceTo(p); }
  else { if (state === 'play') { stats.t += dt; fly.update(dt, keys); hud(dt); } else if (state === 'end') fly.update(dt, keys);
    f.uDof.value = damp(f.uDof.value, fly.landed ? .55 : 0, 3, dt); f.uFocus.value = camera.position.distanceTo(fly.pos); }
  U.uPlayer.value.copy(fly.pos); lamp.position.copy(fly.pos).lerp(camera.position, .75); lamp.position.y += .3; lamp.intensity = damp(lamp.intensity, state === 'menu' ? 0 : fly.landed ? 1.1 : .7, 3, dt); marker(); blob(); updateOthers(dt);
  const st = W.layout.stream; let wd = Math.hypot(fly.pos.x - W.layout.pool[0], fly.pos.z - W.layout.pool[1]) - 8; for (const [x, z] of st) wd = Math.min(wd, Math.hypot(fly.pos.x - x, fly.pos.z - z)); wd = Math.max(wd, 0) + Math.max(0, fly.pos.y - 2) * .7;
  audio.update(dt, { speed01: state === 'play' ? fly.speed01 : 0, flap01: state === 'play' || state === 'end' ? bf[species].flap01 : 0, landed: fly.landed || state === 'menu', water01: smoothstep(22 - wd, 0, 22), blooms01: bloomK, timeOfDay01: .5 });
}
function draw() { renderer.info.reset(); camera.updateMatrixWorld(); W.motes.mat.uniforms.uC.value.copy(camera.position); W.leaves.uC.value.copy(camera.position); W.cull(camera, QUAL[settings.quality].cull); W.grass.update(camera); post.render(); }

let last = 0, slow = 0, ema = 16;
function loop(now) {
  requestAnimationFrame(loop); const raw = now - last; last = now; const dt = Math.min(raw / 1000, .05); if (window.__papillon.manual) return; if (state === 'pause') { draw(); return; }
  step(dt); draw(); ema = lerp(ema, Math.min(raw, 100), .05);
  // adaptive resolution: step down only after two seconds below ~48 fps
  slow = ema > 21 ? slow + dt : 0; if (slow > 2 && scaleDyn > .6 && !document.hidden && !Q.has('test')) { scaleDyn *= .85; slow = 0; resize(); }
}

async function init() {
  W = await loadWorld(scene, renderer, p => ui.setLoading(p));
  const sd = new THREE.Vector3(...W.layout.sun); U.uSunDir.value.copy(sd); sun.position.copy(sd).multiplyScalar(110); const sc = sun.shadow.camera; sc.left = sc.bottom = -70; sc.right = sc.top = 70; sc.near = 10; sc.far = 230; sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -.0006; sun.shadow.normalBias = .05; sun.shadow.radius = 1.6;
  post = new Post(renderer, scene, camera, sun, U);
  const ring = new THREE.Mesh(new THREE.RingGeometry(.86, 1, 48), new THREE.MeshBasicMaterial({ color: 0xffe9b8, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide })); W.marker = ring; scene.add(ring);
  const cv = Object.assign(document.createElement('canvas'), { width: 64, height: 64 }), cx = cv.getContext('2d'), gr = cx.createRadialGradient(32, 32, 2, 32, 32, 31); gr.addColorStop(0, '#000f'); gr.addColorStop(1, '#0000'); cx.fillStyle = gr; cx.fillRect(0, 0, 64, 64);
  W.blob = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 })); scene.add(W.blob);
  for (const s of SPECIES) { bf[s.id] = new Butterfly(W.butterflies[s.id], 1); scene.add(bf[s.id].root); }
  const az = Math.atan2(sd.x, sd.z); W.menuCam = az + Math.PI - .55; W.menuYaw = W.menuCam - 1.05;
  fly = new Flight(W, camera, bf[species]); setSpecies(species);
  fly.on.land = s => { audio.play('land'); W.motes.burst(fly.pos, 14, .8, .8, [.8, .75, .5]); if (s.flower) bloom(s.flower); else if (s.kind > 0 && !stats.kinds.has(s.kind)) { stats.kinds.add(s.kind); ui.toast(KINDS[s.kind][1], 'Premier atterrissage'); } };
  fly.on.takeoff = p => { audio.play('takeoff'); W.motes.burst(p, 16, 1, .8, [.9, .85, .6]); };
  makeOthers(); resize(); toMenu(); bakeShadows(); step(.016); draw(); ui.setLoading(1);
  const dbg = { W, fly, post, ui, keys, U, camera, renderer, scene, step, draw, bloom, start, toMenu, setSpecies, sun, hemi, bakeShadows, get state() { return state; }, set state(v) { state = v; }, get fps() { return 1000 / ema; }, get stats() { return stats; }, ready: true };
  Object.defineProperties(window.__papillon, Object.getOwnPropertyDescriptors(dbg));
  bindInput(); bindUI(); ui.showMenu(); requestAnimationFrame(t => { last = t; loop(t); });
}
window.__papillon = { ready: false };
init().catch(e => { console.error(e); document.body.dataset.error = e.message; });
