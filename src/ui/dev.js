// Harness for the UI and audio: ui-dev.html?screen=menu|loading|hud|pause|settings|controls|end
// Keys 1-7 switch screens. window.ui, window.audio and window.demo are exposed.
import { createUI } from './ui.js';
import { createAudio } from '../audio/audio.js';

const butterflies = [
  { id: 'monarch', name: 'Monarque', latin: 'Danaus plexippus', note: 'Grand voilier orange veiné de noir. Il plane longtemps entre deux battements.' },
  { id: 'admiral', name: 'Petit sylvain', latin: 'Limenitis populi', note: 'Sombre, traversé d’une bande blanche. Il aime les clairières et le haut des peupliers.' },
  { id: 'skipper', name: 'Hespérie échiquier', latin: 'Carterocephalus palaemon', note: 'Petite, velue, au damier doré. Elle file vite et tourne court.' },
];
const settings = { master: 0.8, music: 0.7, sfx: 0.8, sensitivity: 1, invertY: false, quality: 'high' };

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
}
addEventListener('resize', paint);
paint();

const ui = createUI({ root: document.getElementById('ui-root'), butterflies, settings });
const audio = createAudio();
audio.setVolumes(settings);
addEventListener('pointerdown', () => audio.unlock());
addEventListener('keydown', () => audio.unlock(), true);

ui.on('uisound', (s) => audio.play(s));
ui.on('setting', (k, v) => { console.log('setting', k, v); audio.setVolumes({ [k]: v }); });
for (const name of ['play', 'pause', 'resume', 'menu', 'select']) {
  ui.on(name, (arg) => {
    console.log(name, arg ?? '');
    if (name === 'play' || name === 'resume') { audio.setScene('game'); if (name === 'play') hud(); }
    if (name === 'menu') audio.setScene('menu');
  });
}

function hud() {
  ui.showHUD();
  ui.setProgress(3, 8);
  ui.setPrompt('Se poser sur le tronc', 'E');
  ui.setFlight({ speed01: 0.6, landed: false });
  ui.setCompass(0.7, 23);
  ui.toast('Une fleur s’éveille', 'La lumière revient sur la clairière');
}
const demo = {
  loading: () => ui.setLoading(0.65),
  menu: () => ui.showMenu(),
  hud,
  pause: () => { ui.showHUD(); ui.showPause(); },
  settings: () => { ui.showMenu(); document.querySelector('.menu [data-action=settings]').click(); },
  controls: () => { ui.showMenu(); document.querySelector('.menu [data-action=controls]').click(); },
  end: () => ui.showEnd({ timeSec: 387, landings: 23, blooms: 8 }),
};
window.ui = ui;
window.audio = audio;
window.demo = demo;

addEventListener('keydown', (e) => {
  const name = Object.keys(demo)[Number(e.key) - 1];
  if (name) demo[name]();
});
(demo[new URLSearchParams(location.search).get('screen')] ?? demo.menu)();
