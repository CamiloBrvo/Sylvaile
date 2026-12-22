import { makeTitle } from './world/title.js';
import * as THREE from 'three';
import { loadWorld, KINDS } from './world/world.js';
import { U } from './world/materials.js';
import { Post } from './world/post.js';
import { Weather, WEATHERS } from './world/weather.js';
import { Butterfly } from './game/butterfly.js';
import { Flight } from './game/flight.js';
import { Fauna } from './game/fauna.js';
import { Guide, SPECIES_FR } from './game/guide.js';
import { QUAL, TIERS, LABEL, Governor, guessTier } from './game/quality.js';
import { createUI } from './ui/ui.js';
import { createAudio } from './audio/audio.js';

const Q = new URLSearchParams(location.search), { damp, lerp, clamp, smoothstep } = THREE.MathUtils;
const SPECIES = [
  { id: 'monarch', name: 'Monarque', latin: 'Danaus plexippus', note: 'Grand voyageur aux ailes de vitrail orangé.' },
  { id: 'admiral', name: 'Grand Sylvain', latin: 'Limenitis populi', note: 'Prince discret des lisières et des peupliers.' },
  { id: 'skipper', name: 'Échiquier', latin: 'Carterocephalus palaemon', note: 'Petit damier doré des clairières humides.' },
  { id: 'peacock', name: 'Paon-du-jour', latin: 'Aglais io', note: 'Quatre grands yeux pour tenir les oiseaux à distance.' },
  { id: 'machaon', name: 'Machaon', latin: 'Papilio machaon', note: 'Voilier jaune et noir, à longues queues.' },
  { id: 'morpho', name: 'Morpho bleu', latin: 'Morpho menelaus', note: 'Un éclat de ciel, brun dès qu’il ferme les ailes.' },
  { id: 'brimstone', name: 'Citron', latin: 'Gonepteryx rhamni', note: 'Ailes fermées, on le prend pour une feuille.' },
  { id: 'apollo', name: 'Apollon', latin: 'Parnassius apollo', note: 'Blanc des montagnes, marqué de soleils rouges.' }];
const saved = (() => { try { return JSON.parse(localStorage.getItem('papillon') || '{}'); } catch { return {}; } })();
const settings = { master: .8, music: .6, sfx: .8, sensitivity: 1, invertY: false, quality: 'auto', weather: 'auto', ...saved.settings };
const save = () => { try { localStorage.setItem('papillon', JSON.stringify({ settings, species, autoTier })); } catch { /* private mode */ } };
let species = saved.species && SPECIES.some(s => s.id === saved.species) ? saved.species : 'monarch';

const NF = () => W.flowers.length, gov = new Governor();
const canvas = document.getElementById('game');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance', stencil: false });
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.shadowMap.autoUpdate = false; renderer.info.autoReset = false;
let tier = TIERS.includes(settings.quality) ? settings.quality : TIERS[Math.min(TIERS.indexOf(guessTier(renderer)), TIERS.includes(saved.autoTier) ? TIERS.indexOf(saved.autoTier) : 9)];
if (TIERS.includes(Q.get('q'))) tier = Q.get('q'); const loadTier = tier, qNote = () => ui.setQualityInfo?.((settings.quality === 'auto' ? `Auto : ${LABEL[tier]}` : '') + (QUAL[tier].tex !== QUAL[loadTier].tex || QUAL[tier].lite !== QUAL[loadTier].lite ? `${settings.quality === 'auto' ? ' · ' : ''}textures ajustées au prochain lancement` : ''));
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(58, 1, .06, 320);
let title, menuPan = 0; const hemi = new THREE.HemisphereLight(0x9ccfd2, 0x5f6a3a, 1.5), sun = new THREE.DirectionalLight(0xffe2ab, 5.2); const lamp = new THREE.PointLight(0xfff0d8, 0, 7, 1.2); scene.add(hemi, sun, sun.target, lamp);   // lamp: faint glow around the player so shaded bark stays readable
const order = [...SPECIES]; order.sort((a, b) => (b.id === species) - (a.id === species));
const ui = createUI({ root: document.getElementById('ui'), butterflies: order, settings }), audio = createAudio();
audio.setVolumes(settings); ui.setLoading(0);

let W, post, weather, guide, fauna, fly, mapOpen = false, hintT = 0, scentUsed = false, bf = {}, others = [], state = 'loading', time = 0, blooms = 0, bloomK = 0, anims = [], stats, tMenu = 0, fade = 0;
const keys = { fwd: 0, back: 0, left: 0, right: 0, up: 0, down: 0, boost: 0 };
const MAP = { KeyW: 'fwd', KeyZ: 'fwd', ArrowUp: 'fwd', KeyS: 'back', ArrowDown: 'back', KeyA: 'left', KeyQ: 'left', ArrowLeft: 'left', KeyD: 'right', ArrowRight: 'right', Space: 'up', ControlLeft: 'down', KeyC: 'down', ShiftLeft: 'boost', ShiftRight: 'boost' };

function resize() { const q = QUAL[tier], scaleDyn = gov.scale, w = innerWidth, h = innerHeight; renderer.setPixelRatio(Math.min(devicePixelRatio, q.dpr) * scaleDyn); renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); const s = renderer.getDrawingBufferSize(new THREE.Vector2()); post?.setSize(s.x, s.y, q.msaa); if (post) { post.steps = q.steps; post.ao = q.ao; } if (weather) weather.density = q.rain; if (W) { W.grass.uR.value = q.grass; W.motes.mat.uniforms.uPx.value = s.y; } }
const clearKeys = () => Object.keys(keys).forEach(k => keys[k] = 0);
const lock = () => { try { const p = canvas.requestPointerLock?.(); p?.catch?.(() => {}); } catch { /* not allowed */ } };

function bakeShadows() { W.showAll(); renderer.shadowMap.needsUpdate = true; renderer.setRenderTarget(null); renderer.render(scene, camera); }

function setSpecies(id) { species = id; for (const k in bf) bf[k].root.visible = k === id; fly.butterfly = bf[id]; save(); }
function toMenu() { fly.turn = null; ui.setDanger?.(false); bf[species].root.visible = true;
  state = 'menu'; ui.setPrompt(null); document.exitPointerLock?.(); clearKeys(); audio.setScene('menu'); const f = W.menuFlower; fly.mode = 'menu'; fly.pos.copy(f.top).y += .09; fly.surface = { normal: new THREE.Vector3(0, 1, 0), flower: f };
  fly.quat.setFromEuler(new THREE.Euler(0, W.menuYaw, 0)); tMenu = 0; resetFlowers();
}
const woken = [];
function resetFlowers() { blooms = 0; woken.length = 0; anims = []; U.uWave.value.w = -1; W.flowers.forEach((f, i) => { f.bloomed = false; f.set(0, .1); post.life[i].set(0, 0, 0, 0); }); post.mComp.uniforms.uAll.value = 0; stats = { t: 0, kinds: new Set(), ended: false }; ui.setProgress(0, NF(), W.flowers.map(f => f.species)); guide?.reset(); }
function newFlowers() { W.scatter(Q.has('seed') ? +Q.get('seed') : Math.floor(Math.random() * 1e9)); }
function start() {
  newFlowers(); resetFlowers(); bakeShadows(); W.cave?.reset(); fauna.reset(); fauna.shy = species === 'peacock' ? .6 : 1; state = 'play'; audio.setScene('game'); fly.spawn(...W.layout.spawn); fly.snapCam = true; clearKeys();
  setTimeout(() => state === 'play' && ui.toast('La forêt endormie', `Pose-toi sur les ${NF()} grandes fleurs pour les réveiller`), 1200); setTimeout(() => state === 'play' && !scentUsed && hint('F : suivre le parfum   ·   Tab : carte', 9), 6500);
}
function bloom(f) {
  if (f.bloomed) return; f.bloomed = true; blooms++; const i = W.flowers.indexOf(f), at = f.top.clone(); audio.play('bloom'); W.motes.burst(at, 150, 2.6, 2.6, [1, .62, .28]); W.motes.burst(at, 70, 1.2, 3.4, [1, .45, .7]);
  post.life[i].set(at.x, at.y, at.z, .1);
  anims.push({ t: 0, T: 3.2, f: k => { const e = 1 - Math.pow(1 - k, 3); f.set(clamp(e * 1.02 + Math.sin(k * 9) * .03 * (1 - k), 0, 1), .1 + .9 * Math.sin(Math.min(k * 1.4, 1) * Math.PI) + .2 * k); } });
  anims.push({ t: 0, T: 4.5, f: k => { U.uWave.value.set(at.x, at.y - 1, at.z, k >= 1 ? -1 : 1 + k * 42); post.life[i].w = .1 + 27 * (1 - Math.pow(1 - k, 2)); } });
  woken.push(f.species); ui.setProgress(blooms, NF(), [...woken, ...W.flowers.filter(o => !o.bloomed).map(o => o.species)]); if (guide.target === f) guide.target = null; f.seen = true; ui.toast(f.label, blooms < NF() ? `${blooms} fleur${blooms > 1 ? 's' : ''} sur ${NF()}` : 'La forêt est réveillée');
  if (blooms === NF() && !stats.ended) { stats.ended = true; audio.play('complete'); anims.push({ t: 0, T: 6, f: k => { post.mComp.uniforms.uAll.value = smoothstep(k, 0, 1); if (k >= 1 && state === 'play') { state = 'end'; document.exitPointerLock?.(); clearKeys(); ui.setPrompt(null); ui.showEnd({ timeSec: stats.t, landings: fly.landings, blooms, total: NF() }); } } }); }
}
function applyWeather(v) { settings.weather = v; weather.set(v); }
function cycleWeather() { const v = WEATHERS[(WEATHERS.indexOf(weather.id) + 1) % WEATHERS.length]; applyWeather(v); ui.setSetting?.('weather', v); save(); }
function hint(t, s = 3) { ui.setHint?.(t); hintT = s; }
function scent(fromMap) { if (state !== 'play' || mapOpen && fromMap !== true) return; const f = guide.scent(fly.pos, time); if (!f) return; scentUsed = true; audio.play('scent'); hint(f.species ? `Le parfum mène vers : ${SPECIES_FR[f.species].toLowerCase()}` : 'Le pollen mène vers ton repère', 5); }
function toggleMap(v = !mapOpen) { if (v && state !== 'play') return; if (v === mapOpen) return; mapOpen = v; clearKeys(); ui.showMap?.(v); audio.play('map'); if (v) { ui.updateMap?.(mapState()); document.exitPointerLock?.(); } else if (state === 'play') lock(); }
function pickOnMap(p) { // a click on the map: follow a flower, or put a pin anywhere
  if (!p) { guide.pin = guide.target = null; guide.trail.visible = false; audio.play('click'); return; } const flower = p.index === undefined ? null : W.flowers[p.index];
  if (flower) guide.pin = { flower }; else { const y = Math.max(W.sample(p.x, p.z), W.water.at(p.x, p.z)), top = new THREE.Vector3(p.x, y + 1.2, p.z); guide.pin = { top, inside: W.inside(top) }; } scent(true); }
const action = () => { if (state !== 'play' || mapOpen) return; if (W.cave?.cine) return W.cave.skip(); fly.toggle(); };

function bindInput() {
  addEventListener('keydown', e => { if (state !== 'play') return; if (W.cave?.cine) { if (/^(Tab|Space|KeyE|Enter)$/.test(e.code)) { e.preventDefault(); if (e.code !== 'Tab' && !e.repeat) action(); } return; } if (e.code === 'Tab') { e.preventDefault(); if (!e.repeat) toggleMap(); return; } if (mapOpen) { if (e.code === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); toggleMap(false); } return; } if (e.code === 'KeyF' && !e.repeat) scent(); const k = MAP[e.code]; if (k) { if (k === 'boost' && !keys.boost && keys.fwd) audio.play('boost'); keys[k] = 1; e.preventDefault(); } if (e.code === 'KeyE' && !e.repeat) action(); if (e.key.toLowerCase() === 'm' && !e.repeat) cycleWeather(); }, true);
  addEventListener('keyup', e => { const k = MAP[e.code]; if (k) keys[k] = 0; });
  let drag = false;
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('mousedown', e => { if (state !== 'play') return; if (document.pointerLockElement === canvas) { if (e.button === 0) action(); } else { drag = true; lock(); } });
  addEventListener('mouseup', () => drag = false);
  addEventListener('mousemove', e => { if (state !== 'play' || mapOpen || W.cave?.cine || !(document.pointerLockElement === canvas || drag)) return; const s = .0021 * settings.sensitivity; fly.look(clamp(e.movementX, -160, 160) * s, clamp(e.movementY, -160, 160) * s * (settings.invertY ? -1 : 1)); });
  document.addEventListener('pointerlockchange', () => { if (!document.pointerLockElement && mapOpen) return; if (!document.pointerLockElement && state === 'play' && !Q.has('test')) { pause(); ui.showPause(); } });
  addEventListener('blur', clearKeys); addEventListener('resize', resize);
}
function pause() { if (state !== 'play') return; state = 'pause'; clearKeys(); document.exitPointerLock?.(); }
function bindUI() {
  const go = async fn => { await ui.fade(true, 450); fn(); await ui.fade(false, 900); };
  ui.on('play', () => { audio.unlock(); lock(); go(start); }); ui.on('select', id => { audio.unlock(); setSpecies(id); W.motes.burst(fly.pos, 26, .7, 1.4, [1, .8, .5]); });
  ui.on('mapselect', pickOnMap); ui.on('mapclose', () => toggleMap(false)); ui.on('pause', pause); ui.on('resume', () => { state = 'play'; audio.setScene('game'); lock(); }); ui.on('menu', () => go(() => { toMenu(); ui.showMenu(); }));
  ui.on('setting', (k, v) => { settings[k] = v; save(); audio.setVolumes(settings); if (k === 'weather') applyWeather(v); if (k === 'quality') { tier = v === 'auto' ? guessTier(renderer) : v; if (v === 'auto') autoTier = null; save(); gov.reset(); resize(); qNote(); } }); ui.on('uisound', n => audio.play(n));
  addEventListener('pointerdown', () => audio.unlock(), { once: true }); addEventListener('keydown', () => audio.unlock(), { once: true });
}

function makeOthers() {
  const ids = Object.keys(bf); for (let i = 0; i < QUAL[loadTier].others; i++) { const b = new Butterfly(W.butterflies[ids[i % ids.length]], .42 + Math.random() * .3); const l = W.layout.objects[i % 2 ? 'lupine_a' : 'whiteflower_a'], h = l[(i * 37) % l.length]; b.home = new THREE.Vector3(h[0], h[1], h[2]); b.k = Math.random() * 100; b.root.position.copy(b.home); scene.add(b.root); others.push(b); } }
function updateOthers(dt) { const p = new THREE.Vector3(); for (const b of others) { b.hide = damp(b.hide ?? 0, weather.c.rain > .3 || weather.c.snow > .5 ? 1 : 0, .8, dt); b.root.scale.setScalar(Math.max(.001, 1 - b.hide)); b.root.visible = b.hide < .97 && b.root.position.distanceTo(camera.position) < 45; b.k += dt * .55; const k = b.k; p.set(b.home.x + Math.sin(k * .7) * 4 + Math.sin(k * 2.3) * .8, 0, b.home.z + Math.cos(k * .53) * 4 + Math.cos(k * 1.9) * .8); p.y = Math.max(W.sample(p.x, p.z), W.water.level) + 1.3 - b.hide * .9 + Math.sin(k * 1.3) * .6 + Math.sin(k * 5) * .15; const d = p.clone().sub(b.root.position); b.root.position.copy(p); if (d.lengthSq() > 1e-8) { const y = Math.atan2(d.x, d.z), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(clamp(-d.y / Math.max(dt, .001) / 6, -.5, .5), y, 0, 'YXZ')); b.root.quaternion.slerp(q, 1 - Math.exp(-6 * dt)); } if (b.root.visible) b.update(dt, { landed: false, speed01: .3, climb: Math.max(0, d.y * 8), boost: false }); } }

const _v = new THREE.Vector3();
function hud(dt) {
  const t = fly.target; ui.setFlight({ speed01: fly.speed01, landed: fly.landed });
  if (fly.landed) ui.setPrompt("S'envoler", 'E'); else if (t && fly.mode === 'fly' && (t.kind !== 0 || t.distance < 1.7)) ui.setPrompt(t.flower && !t.flower.bloomed ? 'Réveiller la fleur' : t.kind >= 0 ? `Se poser · ${KINDS[t.kind][1].toLowerCase()}` : 'Se poser', 'E'); else ui.setPrompt(null);
  if (W.cave?.cine) { ui.setPrompt(null); return; }
  if (hintT > 0 && (hintT -= dt) <= 0) ui.setHint?.(null);
}
function marker() { const tt = state === 'play' && fly.mode === 'fly' ? fly.target : null, t = tt && (tt.kind !== 0 || tt.distance < 1.7) ? tt : null, m = W.marker; m.material.opacity = damp(m.material.opacity, t ? .55 : 0, 10, 1 / 60); m.visible = m.material.opacity > .02; if (t) { m.position.copy(t.point).addScaledVector(t.normal, .03); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), t.normal); m.scale.setScalar((t.flower ? .34 : .22) * (1 + .08 * Math.sin(time * 4))); } }
function blob() { // soft projected shadow of the player along the sun direction (the real shadow map is baked once)
  const b = W.blob, h = W.raycast(fly.pos, _v.copy(U.uSunDir.value).negate(), 9); b.visible = !!h && !fly.landed; if (h) { b.position.copy(h.point).addScaledVector(h.normal, .035); b.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), h.normal); b.scale.setScalar(.34 + h.distance * .06); b.material.opacity = .5 * (1 - h.distance / 9); } }

const NOKEYS = { fwd: 0, back: 0, left: 0, right: 0, up: 0, down: 0, boost: 0 }; let caveK = 0;
let fire = 0, indoor = 0, autoTier = saved.autoTier ?? null;
function cabin(dt) { // the single player light moves to the hearth when the butterfly is near it
  const a = W.anchor.fire; if (!a) return; indoor = damp(indoor, W.inside(fly.pos) ? 1 : 0, 3, dt); const D = fly.pos.distanceTo(a); fire = smoothstep(16 - D, 0, 13); if (indoor < .01) { lamp.distance = 7; lamp.color.set(0xfff0d8); return; }
  const fl = 1 + .16 * Math.sin(time * 11) + .10 * Math.sin(time * 23.7 + 1) + .07 * Math.sin(time * 5.1); const c0 = W.layout.cabin; _v.set(c0[0] - a.x, 0, c0[1] - a.z).normalize().multiplyScalar(1.5).add(a); _v.y += .9; lamp.position.lerp(_v, indoor); lamp.distance = lerp(7, 17, indoor); lamp.color.setRGB(1, lerp(.94, .44, indoor), lerp(.85, .13, indoor)); lamp.intensity = lerp(.7, 8.5 * fl, indoor); }
const mapState = () => ({ player: { x: fly.pos.x, z: fly.pos.z, yaw: fly.yaw }, pin: guide.pin ? (p => ({ x: p.x, z: p.z }))((guide.pin.flower ?? guide.pin).top) : null, flowers: W.flowers.map(f => ({ x: f.top.x, z: f.top.z, label: f.label, species: f.species, state: f.bloomed ? 'awake' : f.seen || f === guide.target ? 'seen' : 'hidden' })) });
function step(dt) {
  time += dt; U.uTime.value = time; for (const a of [...anims]) { a.t = Math.min(1, a.t + dt / a.T); a.f(a.t); if (a.t >= 1) anims.splice(anims.indexOf(a), 1); }
  bloomK = damp(bloomK, blooms / NF(), .8, dt); post.glow = state === 'menu' ? .7 : bloomK; W.motes.mat.uniforms.uGlow.value = bloomK; W.sky.uniforms.uGlow.value = bloomK; weather.finale = blooms === NF(); weather.update(dt, camera, fly.pos); const wc = weather.c;
  sun.intensity = (5.0 + 1.3 * bloomK) * wc.sun; hemi.intensity = (1.85 + .35 * bloomK) * wc.hemi; hemi.color.setRGB(lerp(.33, .40, wc.cloud), lerp(.62, .50, wc.cloud), lerp(.65, .56, wc.cloud)); post.mComp.uniforms.uFogK.value = wc.fog; post.mComp.uniforms.uShaftK.value = wc.shaft; W.motes.mat.uniforms.uGlow.value *= 1 - wc.rain;
  W.motes.meshes[0].visible = !(indoor > .4 && wc.snow > .05);   // drifting dust would look like snow falling indoors
  const f = post.mFinal.uniforms;
  if (state === 'menu') { tMenu += dt; post.mComp.uniforms.uAll.value = 1; fly.sync(dt); const a = W.menuCam + Math.sin(tMenu * .12) * .07, r = 2.25 * Math.max(1, 1.25 / camera.aspect), p = fly.pos; camera.position.set(p.x + Math.sin(a) * r, p.y + .16 + Math.sin(tMenu * .17) * .04, p.z + Math.cos(a) * r);
    menuPan = damp(menuPan, ui.screen === 'menu' || ui.screen === 'loading' ? 0 : .62 * Math.min(1, camera.aspect / 1.6), 4, dt); camera.lookAt(p.x - Math.cos(a) * menuPan, p.y + .30 * r / 2.25, p.z + Math.sin(a) * menuPan);   // settings and controls: slide the flower to the right, clear of the text
    if (camera.fov !== 58) { camera.fov = 58; camera.updateProjectionMatrix(); } fly.fov = 58;
    f.uDof.value = QUAL[tier].dof * .42; f.uFocus.value = camera.position.distanceTo(p); }
  else { if (state === 'play') { stats.t += dt; fly.gust = weather.gust.multiplyScalar(1 - caveK); fly.update(dt, W.cave?.cine ? NOKEYS : keys); hud(dt); if (mapOpen) ui.updateMap?.(mapState()); } else if (state === 'end') fly.update(dt, keys);
    f.uDof.value = damp(f.uDof.value, fly.landed ? .55 * QUAL[tier].dof : 0, 3, dt); f.uFocus.value = camera.position.distanceTo(fly.pos); }
  if (W.cave) { f.uFade.value = W.cave.update(dt, fly, camera, state === 'play'); caveK = state === 'menu' ? 0 : W.cave.k; post.mComp.uniforms.uCave.value = caveK; U.uFlash.value *= 1 - caveK; hemi.intensity *= 1 - .62 * caveK; W.leaves.mesh.visible = caveK < .5; W.water.cull(camera); W.grass.mesh.visible = camera.position.z > -64 || caveK < .9; if (W.cave.cine) f.uDof.value = 0; }
  title.update(dt, camera, state === 'menu' && ui.screen === 'menu', camera.position.distanceTo(fly.pos) + .5);
  U.uPlayer.value.copy(fly.pos); lamp.position.copy(fly.pos).lerp(camera.position, .75); lamp.position.y += .3; lamp.intensity = damp(lamp.intensity, state === 'menu' ? 0 : fly.landed ? 1.1 : .7, 3, dt); cabin(dt); guide.update(dt, fly.pos, time, state === 'play'); marker(); blob(); updateOthers(dt); camera.updateMatrixWorld(); fauna.update(dt, camera, fly, state === 'play', wc);
  const st = W.layout.stream; let wd = Math.hypot(fly.pos.x - W.layout.pool[0], fly.pos.z - W.layout.pool[1]) - 8; for (const [x, z] of st) wd = Math.min(wd, Math.hypot(fly.pos.x - x, fly.pos.z - z)); wd = Math.max(wd, 0) + Math.max(0, fly.pos.y - 2) * .7;
  audio.update(dt, { speed01: state === 'play' ? fly.speed01 : 0, flap01: state === 'play' || state === 'end' ? bf[species].flap01 : 0, landed: fly.landed || state === 'menu', water01: smoothstep(22 - wd, 0, 22), blooms01: bloomK, timeOfDay01: .5, rain01: wc.rain, wind01: clamp((wc.wind - 1) / 2.1, 0, 1), storm01: wc.storm, snow01: wc.snow, fire01: fire, indoor01: Math.max(indoor, caveK), cave01: caveK, shelter01: weather.shelter });
}
function draw() { renderer.info.reset(); camera.updateMatrixWorld(); W.motes.mat.uniforms.uC.value.copy(camera.position); W.leaves.uC.value.copy(camera.position); W.cull(camera, QUAL[tier].cull); W.grass.update(camera); post.render(); }

let last = 0, ema = 16;
function loop(now) {
  requestAnimationFrame(loop); const raw = now - last; last = now; const dt = Math.min(raw / 1000, .05); if (window.__papillon.manual) return; if (state === 'pause') { draw(); return; }
  step(dt); draw(); ema = lerp(ema, Math.min(raw, 100), .05);
  if (document.hidden || raw > 400) { gov.wait = 2; return; } if (Q.has('test')) return;
  const g = gov.update(dt, ema, QUAL[tier], settings.quality === 'auto'); if (g === 'scale') resize(); else if (g === 'down' && tier !== 'minimal') { tier = autoTier = TIERS[TIERS.indexOf(tier) - 1]; save(); resize(); qNote(); }
}

async function init() {
  W = await loadWorld(scene, renderer, p => ui.setLoading(p), QUAL[loadTier]); newFlowers();
  const sd = new THREE.Vector3(...W.layout.sun); U.uSunDir.value.copy(sd); sun.position.copy(sd).multiplyScalar(170); const sc = sun.shadow.camera; sc.left = sc.bottom = -108; sc.right = sc.top = 108; sc.near = 20; sc.far = 330; sun.castShadow = true; sun.shadow.mapSize.set(QUAL[loadTier].shadow, QUAL[loadTier].shadow); sun.shadow.bias = -.0006; sun.shadow.normalBias = .05; sun.shadow.radius = 1.6;
  post = new Post(renderer, scene, camera, sun, U); weather = new Weather(renderer, scene, post.overlay); post.weather = weather; weather.on.change = id => ui.setWeather?.(id); weather.on.thunder = far => audio.play('thunder', { distance01: far });
  guide = new Guide(W, post.overlay, weather.u, U); guide.on.seen = f => { if (state !== 'play') return; audio.play('discover'); hint(`${SPECIES_FR[f.species]} endormie en vue`.replace('Coquelicot endormie', 'Coquelicot endormi').replace('Tournesol endormie', 'Tournesol endormi').replace('Nénuphar endormie', 'Nénuphar endormi'), 3.5); };
  guide.on.arrived = () => { if (state === 'play') hint('Tu es arrivé à ton repère', 3); };
  const ring = new THREE.Mesh(new THREE.RingGeometry(.86, 1, 48), new THREE.MeshBasicMaterial({ color: 0xffe9b8, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide })); W.marker = ring; scene.add(ring);
  const cv = Object.assign(document.createElement('canvas'), { width: 64, height: 64 }), cx = cv.getContext('2d'), gr = cx.createRadialGradient(32, 32, 2, 32, 32, 31); gr.addColorStop(0, '#000f'); gr.addColorStop(1, '#0000'); cx.fillStyle = gr; cx.fillRect(0, 0, 64, 64);
  W.blob = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 })); scene.add(W.blob);
  for (const s of SPECIES) { bf[s.id] = new Butterfly(W.butterflies[s.id], 1); scene.add(bf[s.id].root); }
  const az = Math.atan2(sd.x, sd.z); W.menuCam = 2.79; W.menuYaw = W.menuCam - 1.05; title = await makeTitle(scene); W.fx.push(title.mesh);
  fly = new Flight(W, camera, bf[species]); setSpecies(species);
  fly.on.land = s => { audio.play('land'); W.motes.burst(fly.pos, 14, .8, .8, [.8, .75, .5]); if (s.flower) bloom(s.flower); else if (KINDS[s.kind]?.[1] === 'Stèle gravée' && W.cave?.trigger()) stats.kinds.add(s.kind); else if (s.kind > 0 && !stats.kinds.has(s.kind)) { stats.kinds.add(s.kind); ui.toast(KINDS[s.kind][1], 'Premier atterrissage'); } };
  fly.on.nospot = () => hint('Approche-toi d’une surface pour te poser', 2);
  fly.on.takeoff = p => { audio.play('takeoff'); W.motes.burst(p, 16, 1, .8, [.9, .85, .6]); };
  fauna = new Fauna(W, scene, W.beasts, QUAL[loadTier]);
  fauna.on.warn = () => { audio.play('jay'); hint('Un geai t’a repéré : éloigne-toi ou pose-toi', 3.5); }; fauna.on.attack = () => { audio.play('jay'); audio.play('wings'); ui.setDanger?.(true); };
  fauna.on.escape = () => { ui.setDanger?.(false); hint('Le geai abandonne', 2.5); }; fauna.on.hit = () => { ui.setDanger?.(false); audio.play('bump'); W.motes.burst(fly.pos, 40, 1.6, 1.3, [1, .8, .5]); hint('Bousculé ! Le geai retourne à sa branche', 3); };
  if (W.cave) { W.cave.makeSwarm(renderer, W.butterflies); W.cave.on.sound = n => audio.play(n); W.cave.on.start = id => { clearKeys(); ui.setPrompt(null); ui.setDanger?.(false); hint('E : passer', id === 'open' ? 4 : 5); };
    W.cave.on.end = id => { clearKeys(); if (id === 'open') { ui.toast('Un passage s’est ouvert', 'Quelque chose brille sous la cascade'); } else ui.toast('Le sanctuaire des papillons', 'Ils dormaient ici, à l’abri du monde'); }; }
  makeOthers(); resize(); toMenu(); bakeShadows(); weather.bakeShelter([W.grass.mesh, W.skyMesh, ...W.flowers.map(f => f.group), ...Object.values(bf).map(b => b.root), ...others.map(b => b.root), ...fauna.roots, W.water.fall, W.water.spray, ...(W.cave ? W.cave.parts : []), W.marker, W.blob, ...W.fx]); if (settings.weather !== 'auto') weather.force(settings.weather); ui.setWeather?.(weather.id); renderer.compile(post.overlay, camera); step(.016); draw(); ui.setLoading(1);   // rain, snow and trail shaders are ready before they are needed
  const dbg = { Ray: THREE.Ray, kinds: KINDS, fauna, guide, gov, scent, toggleMap, get tier() { return tier; }, get mapOpen() { return mapOpen; }, W, weather, audio, fly, post, ui, keys, U, camera, renderer, scene, step, draw, bloom, start, toMenu, setSpecies, sun, hemi, bakeShadows, get state() { return state; }, set state(v) { state = v; }, get fps() { return 1000 / ema; }, get stats() { return stats; }, ready: true };
  Object.defineProperties(window.__papillon, Object.getOwnPropertyDescriptors(dbg));
  const lo = W.layout; ui.setMapData?.({ radius: lo.radius, stream: lo.stream, paths: lo.paths, pool: lo.pool, cabin: lo.cabin, cliffs: [...lo.objects.cliff_a, ...lo.objects.cliff_b].map(o => [o[0], o[2]]), trees: ['tree_giant_a', 'tree_giant_b', 'tree_giant_c', 'tree_mid_a', 'tree_mid_b', 'pine_a', 'pine_b'].flatMap(n => (lo.objects[n] ?? []).filter(o => Math.hypot(o[0], o[2]) < lo.radius + 6).map(o => [o[0], o[2], (n.includes('giant') ? 6 : n.includes('mid') ? 3.4 : 2.4) * o[4]])) }); qNote();
  bindInput(); bindUI(); ui.showMenu(); requestAnimationFrame(t => { last = t; loop(t); });
}
window.__papillon = { ready: false };
init().catch(e => { console.error(e); document.body.dataset.error = e.message; });
