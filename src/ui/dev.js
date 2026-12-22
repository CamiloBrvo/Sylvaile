// Harness for the UI and audio: ui-dev.html?screen=menu|loading|hud|pause|settings|controls|end
// Keys 1-7 switch screens, M cycles the weather, T thunder (Shift: far), B canopy.
// Tab map, F scent, G discovery, I inside the cabin (fire), N one more flower. ?screen=map, ?flowers=16. ?weather=rain picks one, ?sky=day a bright backdrop.
// window.ui, window.audio and window.demo are exposed.
import { createUI } from './ui.js';
import { createAudio } from '../audio/audio.js';

const butterflies = [
  { id: 'monarch', name: 'Monarque', latin: 'Danaus plexippus', note: 'Grand voilier orange veiné de noir. Il plane longtemps entre deux battements.' },
  { id: 'admiral', name: 'Petit sylvain', latin: 'Limenitis populi', note: 'Sombre, traversé d’une bande blanche. Il aime les clairières et le haut des peupliers.' },
  { id: 'skipper', name: 'Hespérie échiquier', latin: 'Carterocephalus palaemon', note: 'Petite, velue, au damier doré. Elle file vite et tourne court.' },
];
const settings = { master: 0.8, music: 0.7, sfx: 0.8, sensitivity: 1, invertY: false, quality: 'auto', weather: 'auto' };

const params = new URLSearchParams(location.search);

// Placeholder for the live 3D scene: a dim forest with a lit flower on the right.
const canvas = document.getElementById('backdrop');
function paint() {
  const w = (canvas.width = innerWidth), h = (canvas.height = innerHeight);
  const c = canvas.getContext('2d');
  const sky = c.createLinearGradient(0, 0, 0, h);
  sky.addColorStop(0, '#4a6a52'); sky.addColorStop(0.55, '#1f3d2d'); sky.addColorStop(1, '#0d1d12');
  c.fillStyle = sky; c.fillRect(0, 0, w, h);
  const glow = (x, y, r, color) => {
    const g = c.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, color); g.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = g; c.fillRect(0, 0, w, h);
  };
  glow(w * 0.55, h * 0.1, h * 0.8, 'rgba(214,226,170,.45)');
  c.fillStyle = 'rgba(10,28,20,.6)';
  for (const [x, t] of [[0.08, 0.06], [0.33, 0.025], [0.46, 0.04], [0.9, 0.08]]) c.fillRect(w * x, 0, w * t, h);
  glow(w * 0.7, h * 0.62, h * 0.2, 'rgba(238,150,185,.85)');
  glow(w * 0.69, h * 0.48, h * 0.11, 'rgba(235,150,50,.95)');
  if (params.get('sky') === 'day') { c.fillStyle = 'rgba(232,240,236,.86)'; c.fillRect(0, 0, w, h); }
}
addEventListener('resize', paint);
paint();

const ui = createUI({ root: document.getElementById('ui-root'), butterflies, settings });
const audio = createAudio();
audio.setVolumes(settings);
addEventListener('pointerdown', () => audio.unlock());
addEventListener('keydown', () => audio.unlock(), true);

ui.on('uisound', (s) => audio.play(s));
ui.on('setting', (k, v) => {
  console.log('setting', k, v);
  if (k === 'weather') applyWeather(v); else audio.setVolumes({ [k]: v });
});

// Fake weather, fed to the audio the way the game does.
const WEATHER = {
  clear: {},
  mist: { wind01: 0.15 },
  rain: { rain01: 0.7, wind01: 0.35 },
  storm: { rain01: 1, wind01: 0.9, storm01: 1 },
  snow: { snow01: 0.85, wind01: 0.25 },
};
const CYCLE = ['auto', ...Object.keys(WEATHER)];
let weather = 'clear';
let shelter = 0;
function applyWeather(choice) {
  weather = choice === 'auto' ? 'clear' : choice;
  ui.setWeather(weather);
}
let lastTick = performance.now();
setInterval(() => {
  const now = performance.now(), dt = (now - lastTick) / 1000;
  lastTick = now;
  audio.update(dt, { landed: false, shelter01: shelter, fire01: indoor, indoor01: indoor, ...WEATHER[weather] });
  if (weather === 'storm' && Math.random() < dt / 9) audio.play('thunder', { distance01: Math.random() });
}, 100);
addEventListener('keydown', (e) => {
  const k = e.key.toLowerCase();
  if (k === 'm') {
    const next = CYCLE[(CYCLE.indexOf(ui.settings.weather) + 1) % CYCLE.length];
    ui.setSetting('weather', next); applyWeather(next);
  } else if (k === 't') audio.play('thunder', { distance01: e.shiftKey ? 1 : 0 });
  else if (k === 'b') shelter = shelter ? 0 : 1;
});
for (const name of ['play', 'pause', 'resume', 'menu', 'select']) {
  ui.on(name, (arg) => {
    console.log(name, arg ?? '');
    if (name === 'play' || name === 'resume') { audio.setScene('game'); if (name === 'play') hud(); }
    if (name === 'menu') audio.setScene('menu');
  });
}

// Fake forest for the map and the counter.
const TOTAL = Math.min(16, Number(params.get('flowers')) || 12);
const KINDS = ['coneflower', 'poppy', 'sunflower', 'waterlily'];
const PLACES = ['la clairière', 'le ruisseau', 'la vieille souche', 'la mare', 'les falaises', 'le grand chêne', 'la cabane', 'le sentier'];
const species = Array.from({ length: TOTAL }, (_, i) => KINDS[i % 4]);
let woken = 3, indoor = 0;
let seed = 5;
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const R = 90;
const stream = [[-80, -45], [-50, -30], [-28, -34], [-6, -12], [8, 4], [22, 26], [20, 48], [34, 78]];
const pool = [8, 4, 9];
const cabin = [-34, 28];
const paths = [[[0, 70], [-8, 46], [-30, 33], [-34, 28]], [[-34, 28], [-44, 4], [-30, -18], [-4, -40], [30, -46], [54, -30]], [[-8, 46], [18, 40], [46, 18], [54, -30]]];
const trees = Array.from({ length: 620 }, () => { const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * R * 0.94; return [Math.cos(a) * d, Math.sin(a) * d, 1 + rnd() * 3]; });
const cliffs = Array.from({ length: 90 }, (_, i) => { const a = -2.7 + i * 0.033; return [Math.cos(a) * R * 0.93 + rnd() * 3, Math.sin(a) * R * 0.93 + rnd() * 3]; });
const flowers = Array.from({ length: TOTAL }, (_, i) => {
  const a = i * 2.4 + 0.7, d = R * (0.22 + 0.6 * ((i * 0.618) % 1));
  return { x: Math.cos(a) * d, z: Math.sin(a) * d, species: species[i], label: `${['Échinacée', 'Coquelicot', 'Tournesol', 'Nénuphar'][i % 4]} de ${PLACES[i % PLACES.length]}`.replace('de le ', 'du ').replace('de les ', 'des '), state: 'hidden' };
});
const player = { x: -12, z: 36, yaw: 2.5 };
ui.setMapData({ radius: R, stream, paths, pool, cabin, cliffs, trees });
ui.setQualityInfo('Auto : moyenne');
function mapState() {
  flowers.forEach((f, i) => { f.state = i < woken ? 'awake' : i < woken + 4 ? 'seen' : 'hidden'; });
  ui.updateMap({ player, flowers });
}
function toggleMap(on = !ui.mapOpen) { mapState(); ui.showMap(on); audio.play('map'); }

function hud() {
  ui.showHUD();
  ui.setProgress(woken, TOTAL, species);
  ui.setPrompt('Se poser sur le tronc', 'E');
  ui.setFlight({ speed01: 0.6, landed: false });
  ui.setCompass(0.7, 23, 'Coquelicot');
  ui.setHint('F : suivre le parfum');
  ui.setWeather(weather);
  ui.toast('Une fleur s’éveille', 'La lumière revient sur la clairière');
}
const demo = {
  loading: () => ui.setLoading(0.65),
  menu: () => ui.showMenu(),
  hud,
  pause: () => { ui.showHUD(); ui.showPause(); },
  settings: () => { ui.showMenu(); document.querySelector('.menu [data-action=settings]').click(); },
  controls: () => { ui.showMenu(); document.querySelector('.menu [data-action=controls]').click(); },
  end: () => { ui.setProgress(woken, TOTAL, species); ui.showEnd({ timeSec: 387, landings: 23, blooms: TOTAL, total: TOTAL }); },
  map: () => { hud(); toggleMap(true); },
};
window.ui = ui;
window.audio = audio;
window.demo = demo;
window.fake = { player, flowers, mapState };

addEventListener('keydown', (e) => {
  if (ui.current !== 'hud' || e.repeat) return;
  const k = e.key.toLowerCase();
  if (k === 'tab') toggleMap();
  else if (k === 'f') audio.play('scent');
  else if (k === 'g') audio.play('discover');
  else if (k === 'i') indoor = indoor ? 0 : 1;
  else if (k === 'n') { woken = (woken + 1) % (TOTAL + 1); ui.setProgress(woken, TOTAL, species); mapState(); }
});

addEventListener('keydown', (e) => {
  const name = Object.keys(demo)[Number(e.key) - 1];
  if (name) demo[name]();
});
if (params.get('weather')) { ui.setSetting('weather', params.get('weather')); applyWeather(ui.settings.weather); }
(demo[params.get('screen')] ?? demo.menu)();
