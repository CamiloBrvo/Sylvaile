// UI layer of Sylvaile: every screen and HUD element. Plain DOM, no framework.
import '@fontsource/im-fell-english/400.css';
import '@fontsource/im-fell-english/400-italic.css';
import '@fontsource/alegreya-sans/400.css';
import '@fontsource/alegreya-sans/500.css';
import '@fontsource/alegreya-sans/700.css';
import './ui.css';
import { SPECIES, speciesId, flowerSVG } from './flowers.js';
import { createMap } from './map.js';

const CONTROLS = [
  [['Souris'], 'Orienter le vol'],
  [['Z', 'W', '↑'], 'Avancer'],
  [['S', '↓'], 'Faire demi-tour'],
  [['Q', 'A', 'D', '←', '→'], 'Pencher'],
  [['Espace'], 'Monter'],
  [['Ctrl', 'C'], 'Descendre'],
  [['Maj'], 'Accélérer'],
  [['E', 'Clic'], 'Se poser, s’envoler'],
  [['F'], 'Suivre le parfum'],
  [['Tab'], 'Carte'],
  [['M'], 'Changer la météo'],
  [['Échap'], 'Pause'],
];

// The loading screen: the clearing of the menu, asleep, whose colours come back as the game loads (picture taken by tools/loading-art.mjs).
const ART = `${import.meta.env?.BASE_URL ?? '/'}loading.jpg`;
const TRAIL = 'M4 40C50 8 92 10 128 32S206 60 246 34S330 4 396 22';
const TIPS = [
  'Les fleurs changent de place à chaque partie.',
  'Ouvre la carte et clique sur une fleur pour suivre son parfum.',
  'Un geai t’a repéré ? Pose-toi, il te perdra de vue.',
  'Vole doucement près des biches, elles ne fuiront pas.',
  'Par temps d’orage, les grands arbres abritent du vent.',
];

const SLIDERS = [
  ['master', 'Volume général', 0, 1, 0.05],
  ['music', 'Musique', 0, 1, 0.05],
  ['sfx', 'Forêt et effets', 0, 1, 0.05],
  ['sensitivity', 'Sensibilité de la souris', 0.3, 2, 0.05],
];
const CHOICES = {
  quality: [['auto', 'Auto'], ['minimal', 'Minimale'], ['low', 'Basse'], ['medium', 'Moyenne'], ['high', 'Haute']],
  weather: [['auto', 'Changeante'], ['clear', 'Éclaircie'], ['mist', 'Brume'], ['rain', 'Pluie'], ['storm', 'Orage'], ['snow', 'Neige']],
};
const CHOICE_LABELS = { quality: 'Qualité d’image', weather: 'Météo' };
const isChoice = (key, v) => CHOICES[key].some(([id]) => id === v);

// Pen drawings for the HUD weather indicator, one path each, slightly uneven on purpose.
const CLOUD = 'M8.6 17.6C5.6 17.9 3.6 16.2 3.8 13.9C4 11.7 6 10.5 8 10.9C8.3 7.6 11 5.4 14.3 5.6C17.2 5.8 19.3 7.6 19.9 10.3C22.6 9.9 25.1 11.5 25 14C24.9 16.4 22.8 17.8 20.2 17.6C16.4 17.3 12.4 17.3 8.6 17.6';
const WEATHER_ICONS = {
  clear: ['Éclaircie', 'M14.2 9.2C17 9 19.1 11.2 19 14.1C18.9 16.8 16.8 18.9 13.9 18.8C11.1 18.7 9.1 16.6 9.2 13.8C9.3 11.2 11.3 9.3 14.7 9.4M14 5.6L14.2 2.4M20 8L22.3 5.8M22.6 14.1L25.7 13.9M19.9 19.8L22 22.2M13.9 22.5L13.8 25.6M8.2 19.9L5.9 22M5.5 14.2L2.4 14.1M8.1 8.2L6 5.9'],
  mist: ['Brume', 'M7.5 8.5C10.5 6.8 13 9.8 16 8.6C18.2 7.7 19.8 7.6 21.5 8.4M3.6 13.4C7 11.8 9.8 14.8 13.5 13.5C16.9 12.3 20.5 14.6 24.6 12.9M6 18.4C9 17.1 11.6 19.5 15 18.3C17.8 17.3 20 18.9 22.4 18.1M9.5 23C12 22.1 14.5 23.7 18.2 22.6'],
  rain: ['Pluie', `${CLOUD}M9.8 20.4L8.3 24.3M15 20.8L13.2 25.6M20 20.4L18.6 24`],
  storm: ['Orage', `${CLOUD}M15.2 19L11.8 23.4L15.4 23L13.2 27.4M7.8 20.5L6.6 23.5M21.4 20.5L20 23.8`],
  snow: ['Neige', 'M14 3.5C14.2 10 13.8 17.5 14 24.6M4.9 8.8C10.8 12 16.6 15.7 23.1 19.3M5 19.2C11 15.9 17 12.1 23 8.7M11.2 5L14 7.4L16.9 5.1M11.1 23L14 20.6L16.8 23M4.7 12.7L8.4 11L8.1 7.1M19.9 21L19.6 17.2L23.3 15.4M8.2 21L8.3 17.1L4.7 15.5M23.4 12.6L19.7 10.9L19.9 7'],
};
const weatherHTML = ([label, d]) => `<span>${label}</span><svg viewBox="0 0 28 29"><path d="${d}"/></svg>`;

const choiceRow = (key) => {
  const group = `<div class="choices ${key}" role="radiogroup" aria-labelledby="ui-${key}">
          ${CHOICES[key].map(([v, l]) => `<button type="button" role="radio" data-nav data-action="choose" data-group="${key}" data-value="${v}"><span>${l}</span>${STROKE}</button>`).join('')}
        </div>`;
  return `
      <div class="field">
        <span class="field-name" id="ui-${key}">${CHOICE_LABELS[key]}</span>
        ${key === 'quality' ? `<div class="with-note">${group}<p class="quality-info" aria-live="polite"></p></div>` : group}
      </div>`;
};

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// Hand-drawn pen stroke shown under the focused item.
const STROKE = '<svg class="ink" viewBox="0 0 200 12" preserveAspectRatio="none" aria-hidden="true"><path d="M2 8C40 4.5 92 9.5 138 6.5C164 4.8 184 3.5 195 5.2C199 6 196 9.5 191 8"/></svg>';

const item = (action, label, extra = '') =>
  `<button type="button" class="item ${extra}" data-nav data-action="${action}"><span>${label}</span>${STROKE}</button>`;

export function createUI({ root, butterflies = [], settings = {} }) {
  const state = { master: 0.8, music: 0.7, sfx: 0.8, sensitivity: 1, invertY: false, quality: 'auto', weather: 'auto', ...settings };
  for (const key of Object.keys(CHOICES)) if (!isChoice(key, state[key])) state[key] = 'auto';
  const listeners = new Map();
  const emit = (name, ...args) => listeners.get(name)?.forEach((cb) => cb(...args));

  let current = 'none';
  let selected = 0;
  let returnTo = 'menu';       // where settings/controls go back to
  const lastFocus = {};

  const el = document.createElement('div');
  el.className = 'ui';
  el.lang = 'fr';
  el.innerHTML = `
  <div class="shade" aria-hidden="true"></div>

<section class="screen loading" data-screen="loading" aria-label="Chargement">
    <img class="asleep" src="${ART}" alt=""><img class="awake" src="${ART}" alt="">
    <p class="wordmark" aria-hidden="true">Sylvaile</p>
    <div class="loading-box">
      <p class="loading-text" role="status">La forêt s’éveille</p>
      <div class="loading-line" role="progressbar" aria-label="Chargement" aria-valuemin="0" aria-valuemax="100">
        <svg viewBox="0 0 400 60" aria-hidden="true"><path class="track" d="${TRAIL}"/><path class="value" pathLength="1" d="${TRAIL}"/></svg>
        <span class="flyer"><i></i><i></i></span>
      </div>
    </div>
    <p class="loading-tip">${TIPS[Math.floor(Math.random() * TIPS.length)]}</p>
  </section>

  <section class="screen menu" data-screen="menu" aria-label="Menu principal">
    <h1 class="sr">Sylvaile</h1>
    <div class="menu-main stage" style="--i:2">
      <p class="lede">Douze fleurs dorment dans la vieille forêt. Pose-toi sur elles pour ramener la lumière.</p>
      <nav class="items">
        ${item('play', 'S’envoler', 'primary')}
        ${item('settings', 'Réglages')}
        ${item('controls', 'Commandes')}
      </nav>
    </div>
    <div class="specimen stage" style="--i:3" role="group" aria-label="Choix du papillon">
      <div class="specimen-head">
        <button type="button" class="arrow" data-nav data-action="prev" aria-label="Papillon précédent">‹</button>
        <h2 class="specimen-name" aria-live="polite"></h2>
        <button type="button" class="arrow" data-nav data-action="next" aria-label="Papillon suivant">›</button>
      </div>
      <div class="specimen-body">
        <p class="latin" lang="la"></p>
        <p class="note"></p>
      </div>
      <div class="specimen-dots" aria-hidden="true">${butterflies.map(() => '<i></i>').join('')}</div>
    </div>
  </section>

  <section class="screen column pause" data-screen="pause" aria-label="Pause">
    <h2 class="title stage" style="--i:0">Pause</h2>
    <nav class="items stage" style="--i:1">
      ${item('resume', 'Reprendre le vol', 'primary')}
      ${item('settings', 'Réglages')}
      ${item('controls', 'Commandes')}
      ${item('menu', 'Menu principal')}
    </nav>
  </section>

  <section class="screen column settings" data-screen="settings" aria-label="Réglages">
    <h2 class="title stage" style="--i:0">Réglages</h2>
    <div class="fields stage" style="--i:1">
      ${SLIDERS.map(([k, label, min, max, step]) => `
      <label class="field">
        <span class="field-name">${label}</span>
        <input type="range" data-nav data-key="${k}" min="${min}" max="${max}" step="${step}">
        <output data-out="${k}"></output>
      </label>`).join('')}
      <div class="field">
        <span class="field-name" id="ui-invert">Inverser l’axe vertical</span>
        <button type="button" class="switch" role="switch" data-nav data-action="invert" aria-labelledby="ui-invert"><i></i></button>
        <output data-out="invertY"></output>
      </div>
      ${Object.keys(CHOICES).map(choiceRow).join('')}
    </div>
    <nav class="items stage" style="--i:2">${item('back', 'Retour')}</nav>
  </section>

  <section class="screen column controls" data-screen="controls" aria-label="Commandes">
    <h2 class="title stage" style="--i:0">Commandes</h2>
    <dl class="keys stage" style="--i:1">
      ${CONTROLS.map(([keys, what]) => `<div><dt>${keys.map((k) => `<kbd>${k}</kbd>`).join('')}</dt><dd>${what}</dd></div>`).join('')}
    </dl>
    <nav class="items stage" style="--i:2">${item('back', 'Retour')}</nav>
  </section>

  <section class="screen column end" data-screen="end" aria-label="Fin de la promenade">
    <div class="garland stage" style="--i:0" aria-hidden="true"></div>
    <h2 class="title stage" style="--i:1">La forêt est réveillée</h2>
    <p class="summary stage" style="--i:2"></p>
    <nav class="items stage" style="--i:3">
      ${item('resume', 'Continuer à voler', 'primary')}
      ${item('play', 'Recommencer')}
      ${item('menu', 'Menu principal')}
    </nav>
  </section>

  <section class="screen hud" data-screen="hud" aria-label="En vol">
    <div class="blooms" role="img"></div>
    <p class="hint"><kbd>Échap</kbd> Pause</p>
    <div class="flight" aria-hidden="true">
      <svg viewBox="0 0 120 40"><path class="track" d="M4 34C28 8 74 2 116 14"/><path class="value" pathLength="1" d="M4 34C28 8 74 2 116 14"/></svg>
      <span class="flight-state"></span>
    </div>
    <div class="compass" aria-hidden="true">
      <svg viewBox="-12 -12 24 24"><path d="M0 -10L8 5Q4 2.5 0 2.5T-8 5Z"/></svg>
      <span></span>
      <em></em>
    </div>
    <p class="nudge" role="status"><kbd></kbd><span></span></p>
    <div class="sky" role="status" aria-label="Météo"><p></p><p></p></div>
    <p class="prompt" aria-live="polite"><kbd></kbd><span></span></p>
    <div class="toast" role="status"><p class="toast-title"></p><p class="toast-sub"></p></div>
  </section>

  <div class="fade" aria-hidden="true"></div>`;
  root.appendChild(el);

  const $ = (s) => el.querySelector(s);
  const $$ = (s) => [...el.querySelectorAll(s)];
  const screens = Object.fromEntries($$('.screen').map((s) => [s.dataset.screen, s]));
  for (const s of Object.values(screens)) { s.inert = true; s.setAttribute('aria-hidden', 'true'); }
  const map = createMap(el);
  el.insertBefore(el.querySelector('.map'), el.querySelector('.fade'));

  /* ---------- screens ---------- */
  function show(name) {
    if (name === current) return;
    const active = document.activeElement;
    if (active && el.contains(active)) { lastFocus[current] = active; active.blur(); }
    current = name;
    el.dataset.current = name;
    if (name !== 'hud') showMap(false);
    for (const [key, s] of Object.entries(screens)) {
      const on = key === name;
      s.classList.toggle('is-active', on);
      s.inert = !on;
      s.setAttribute('aria-hidden', String(!on));
    }
    if (name !== 'hud' && name !== 'loading' && name !== 'none') focusDefault();
  }

  function showMap(on) {
    const next = !!on && (current === 'hud' || current === 'none');
    map.show(next);
    el.classList.toggle('map-open', next);
  }

  const navItems = () => [...(screens[current]?.querySelectorAll('[data-nav]') ?? [])]
    .filter((n) => n.getAttribute('role') !== 'radio' || n.dataset.value === state[n.dataset.group]);

  let silentFocus = false;
  function focus(node, silent = true) {
    if (!node) return;
    silentFocus = silent;
    node.focus({ preventScroll: true });
    silentFocus = false;
  }
  function focusDefault() {
    const s = screens[current];
    const remembered = (current === 'menu' || current === 'pause') && returningFromSub ? lastFocus[current] : null;
    focus(remembered ?? s.querySelector('.primary') ?? navItems()[0]);
    returningFromSub = false;
  }
  let returningFromSub = false;

  function openSub(name) {
    if (current === 'menu' || current === 'pause') returnTo = current;
    show(name);
  }
  function back() {
    returningFromSub = true;
    show(returnTo);
  }

  /* ---------- butterfly choice ---------- */
  function renderSpecimen() {
    const b = butterflies[selected];
    if (!b) return;
    $('.specimen-name').textContent = b.name;
    $('.latin').textContent = b.latin;
    $('.note').textContent = b.note;
    $$('.specimen-dots i').forEach((d, i) => d.classList.toggle('on', i === selected));
  }
  function choose(step) {
    if (butterflies.length < 2) return;
    selected = (selected + step + butterflies.length) % butterflies.length;
    const box = $('.specimen');
    box.classList.remove('swap'); void box.offsetWidth; box.classList.add('swap');
    renderSpecimen();
    emit('select', butterflies[selected].id);
  }

  /* ---------- settings ---------- */
  function renderSettings() {
    for (const [k, , min, max] of SLIDERS) {
      const input = $(`input[data-key="${k}"]`);
      input.value = state[k];
      input.style.setProperty('--p', (state[k] - min) / (max - min));
      $(`[data-out="${k}"]`).textContent = k === 'sensitivity'
        ? `× ${Number(state[k]).toFixed(2).replace('.', ',')}` : `${Math.round(state[k] * 100)} %`;
    }
    $('.switch').setAttribute('aria-checked', String(!!state.invertY));
    $('[data-out="invertY"]').textContent = state.invertY ? 'Oui' : 'Non';
    for (const b of $$('[data-value]')) {
      const on = b.dataset.value === state[b.dataset.group];
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
    }
  }
  // `quiet` is for changes coming from the game (M key): update the control, do not emit.
  function setSetting(key, value, quiet = false) {
    if (state[key] === value || (CHOICES[key] && !isChoice(key, value))) return;
    // Keep the keyboard highlight on the chosen item when its group changes under it.
    const follow = document.activeElement?.dataset?.group === key && el.contains(document.activeElement);
    state[key] = value;
    renderSettings();
    if (follow) focus($(`[data-group="${key}"][data-value="${value}"]`));
    if (!quiet) emit('setting', key, value);
  }

  /* ---------- actions ---------- */
  const actions = {
    play() { show('hud'); resetToast(); emit('play'); },
    resume() { show('hud'); emit('resume'); },
    menu() { resetToast(); show('menu'); emit('menu'); },
    settings() { openSub('settings'); },
    controls() { openSub('controls'); },
    back,
    prev() { choose(-1); },
    next() { choose(1); },
    invert() { setSetting('invertY', !state.invertY); },
    choose(node) { setSetting(node.dataset.group, node.dataset.value); },
  };

  el.addEventListener('click', (e) => {
    const node = e.target.closest('[data-action]');
    if (!node) return;
    emit('uisound', 'click');
    actions[node.dataset.action]?.(node);
  });
  el.addEventListener('input', (e) => {
    const key = e.target.dataset.key;
    if (key) setSetting(key, Number(e.target.value));
  });
  // Mouse and keyboard share one highlight: hovering moves focus.
  el.addEventListener('pointerover', (e) => {
    const node = e.target.closest('[data-nav]');
    if (!node || node.contains(e.relatedTarget) || node === document.activeElement) return;
    if (node.getAttribute('role') === 'radio' || node.type === 'range') { emit('uisound', 'hover'); return; }
    focus(node, false);
  });
  el.addEventListener('focusin', (e) => {
    if (!silentFocus && e.target.matches('[data-nav]')) emit('uisound', 'hover');
  });

  function moveFocus(step) {
    const list = navItems();
    if (!list.length) return;
    const i = list.indexOf(document.activeElement);
    const next = i < 0 ? 0 : (i + step + list.length) % list.length;
    focus(list[next], false);
  }

  function onKey(e) {
    if (current === 'none' || current === 'loading' || e.altKey || e.metaKey) return;
    if (current === 'hud') {
      if (e.key === 'Tab') e.preventDefault(); // the engine opens the map; focus must not wander
      if (e.key === 'Escape' && !e.repeat) {
        e.preventDefault(); e.stopPropagation();
        show('pause'); emit('pause');
      }
      return;
    }
    const active = document.activeElement;
    const k = e.key;
    let used = true;
    if (k === 'ArrowDown') moveFocus(1);
    else if (k === 'ArrowUp') moveFocus(-1);
    else if (k === 'ArrowLeft' || k === 'ArrowRight') {
      const step = k === 'ArrowLeft' ? -1 : 1;
      if (active?.type === 'range') used = false; // native slider behaviour
      else if (active?.getAttribute('role') === 'radio') {
        const key = active.dataset.group, list = CHOICES[key];
        const i = list.findIndex(([v]) => v === state[key]);
        const v = list[Math.max(0, Math.min(list.length - 1, i + step))][0];
        setSetting(key, v); focus($(`[data-group="${key}"][data-value="${v}"]`), false);
      } else if (active?.getAttribute('role') === 'switch') { setSetting('invertY', step > 0); emit('uisound', 'click'); }
      else if (current === 'menu') { emit('uisound', 'click'); choose(step); }
    } else if (k === 'Escape') {
      if (!e.repeat) {
        emit('uisound', 'click');
        if (current === 'settings' || current === 'controls') back();
        else if (current === 'pause' || current === 'end') actions.resume();
      }
    } else if (k === 'Enter' || k === ' ') {
      // Focus lost (click on the scene): bring it back instead of doing nothing.
      if (!el.contains(active)) focusDefault(); else used = false;
      if (used) e.preventDefault();
      e.stopPropagation();
      return;
    } else return;
    e.stopPropagation();
    if (used) e.preventDefault();
  }
  window.addEventListener('keydown', onKey, true);

  /* ---------- HUD ---------- */
  let bloomCount = -1;
  let flowerKinds = [];        // species of each counter icon
  function setProgress(n, total, species = []) {
    const box = $('.blooms');
    const count = Math.max(0, total | 0);
    const kinds = Array.from({ length: count }, (_, i) => speciesId(species?.[i] ?? 'coneflower'));
    const changed = kinds.join() !== flowerKinds.join();
    if (!changed && n === bloomCount) return;
    if (changed) {
      // Keep the icons that stay the same, so that opening remains animated.
      while (box.children.length > count) box.lastElementChild.remove();
      kinds.forEach((kind, i) => {
        const old = box.children[i];
        if (old?.dataset.species === kind) return;
        const holder = document.createElement('div');
        holder.innerHTML = flowerSVG('', kind);
        if (old) old.replaceWith(holder.firstElementChild); else box.appendChild(holder.firstElementChild);
      });
      flowerKinds = kinds;
      box.classList.toggle('many', count > 8);
      box.style.setProperty('--cols', Math.ceil(count / 2));
      box.getBoundingClientRect(); // so that the first opening is animated too
    }
    [...box.children].forEach((f, i) => f.classList.toggle('open', i < n));
    box.setAttribute('aria-label', `${n} fleur${n > 1 ? 's' : ''} réveillée${n > 1 ? 's' : ''} sur ${count}`);
    bloomCount = n;
  }

  let hintText = '';
  function setHint(text) {
    const next = text || '';
    if (next === hintText) return;
    hintText = next;
    const p = $('.nudge');
    if (!next) { p.classList.remove('is-on'); return; }
    // "F : suivre le parfum" shows its key as a key cap.
    const m = /^(\S{1,6})\s:\s(.+)$/.exec(next);
    const kbd = p.querySelector('kbd');
    kbd.hidden = !m;
    kbd.textContent = m ? m[1] : '';
    p.querySelector('span').textContent = m ? m[2] : next;
    p.classList.add('is-on');
  }

  let promptKey = '';
  function setPrompt(text, keyLabel = 'E') {
    const p = $('.prompt');
    const next = text ? `${keyLabel}|${text}` : '';
    if (next === promptKey) return;
    promptKey = next;
    if (!text) { p.classList.remove('is-on'); return; }
    const kbd = p.querySelector('kbd');
    kbd.textContent = keyLabel ?? '';
    kbd.hidden = !keyLabel;
    p.querySelector('span').textContent = text;
    p.classList.add('is-on');
  }

  let toastTimer = 0;
  function resetToast() { clearTimeout(toastTimer); $('.toast').classList.remove('is-on'); }
  function toast(title, subtitle = '', ms = 3800) {
    const t = $('.toast');
    resetToast();
    t.querySelector('.toast-title').textContent = title ?? '';
    t.querySelector('.toast-sub').textContent = subtitle ?? '';
    void t.offsetWidth;
    t.classList.add('is-on');
    toastTimer = setTimeout(() => t.classList.remove('is-on'), ms);
  }

  const flight = $('.flight');
  const flightValue = $('.flight .value');
  let lastSpeed = -1;
  let lastLanded = null;
  function setFlight({ speed01 = 0, landed = false } = {}) {
    const s = Math.round(Math.max(0, Math.min(1, speed01)) * 100) / 100;
    if (s !== lastSpeed) { flightValue.style.strokeDashoffset = 1 - s; lastSpeed = s; }
    if (landed !== lastLanded) {
      flight.classList.toggle('landed', landed);
      $('.flight-state').textContent = landed ? 'Posé' : 'En vol';
      lastLanded = landed;
    }
  }

  const compass = $('.compass');
  function setCompass(angleRad, distance, label = '') {
    if (angleRad == null || !Number.isFinite(angleRad)) { compass.classList.remove('is-on'); return; }
    // 0 = straight ahead (top of screen), positive = to the right. The marker rides an inner ellipse.
    const sin = Math.sin(angleRad), cos = Math.cos(angleRad);
    const x = 50 + sin * 43;
    const y = 50 - cos * (cos > 0 ? 43 : 21);
    compass.style.left = `${x.toFixed(2)}%`;
    compass.style.top = `${y.toFixed(2)}%`;
    compass.querySelector('svg').style.transform = `rotate(${angleRad}rad)`;
    compass.querySelector('span').textContent = Number.isFinite(distance) ? `${Math.round(distance)} m` : '';
    const name = compass.querySelector('em');
    if (name.textContent !== (label || '')) name.textContent = label || '';
    compass.classList.add('is-on');
  }

  // Two stacked layers: the new weather fades in while the old one fades out.
  const weatherBox = $('.sky');
  const layers = [...weatherBox.children];
  let weatherId = null;
  let layer = 0;
  function setWeather(id) {
    const next = Object.hasOwn(WEATHER_ICONS, id) ? id : null;
    if (next === weatherId) return;
    weatherId = next;
    layers[layer].classList.remove('is-on');
    layers[layer].setAttribute('aria-hidden', 'true');
    if (!next) return;
    layer = 1 - layer;
    layers[layer].innerHTML = weatherHTML(WEATHER_ICONS[next]);
    layers[layer].removeAttribute('aria-hidden');
    void weatherBox.offsetWidth;
    layers[layer].classList.add('is-on');
  }

  /* ---------- end, loading, fade ---------- */
  function showEnd({ timeSec = 0, landings = 0, blooms = 0, total } = {}) {
    const secs = Math.round(timeSec);
    const min = Math.floor(secs / 60), sec = secs % 60;
    const time = min ? `${min} min ${String(sec).padStart(2, '0')} s` : `${sec} s`;
    const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;
    const all = Math.max(blooms, total ?? blooms);
    const garland = $('.garland');
    garland.innerHTML = Array.from({ length: all }, (_, i) => flowerSVG('', flowerKinds[i])).join('');
    garland.style.setProperty('--cols', all > 8 ? Math.ceil(all / 2) : Math.max(1, all));
    $('.summary').innerHTML =
      `Tu as réveillé <strong>${plural(blooms, 'fleur', 'fleurs')}${all > blooms ? ` sur ${all}` : ''}</strong> en <strong>${esc(time)}</strong>, ` +
      `après <strong>${plural(landings, 'halte', 'haltes')}</strong> dans la forêt.`;
    resetToast();
    show('end');
    garland.getBoundingClientRect();
    [...garland.children].slice(0, blooms).forEach((f, i) => {
      f.querySelectorAll('.petal, .cone, .bud, .seeds').forEach((part) => { part.style.transitionDelay = `${0.5 + i * 0.12}s`; });
      f.classList.add('open');
    });
  }

  const loadingScreen = screens.loading, trail = $('.loading-line .value'), flyer = $('.flyer');
  function setLoading(p) {
    const v = Math.max(0, Math.min(1, p || 0));
    if (current !== 'loading') show('loading');
    loadingScreen.style.setProperty('--p', v);
    $('.loading-line').setAttribute('aria-valuenow', Math.round(v * 100));
    trail.style.strokeDashoffset = 1 - v;
    const length = trail.getTotalLength(), at = trail.getPointAtLength(length * v), next = trail.getPointAtLength(Math.min(length, length * v + 4));
    flyer.style.left = `${at.x / 4}%`; flyer.style.top = `${at.y / 0.6}%`;
    flyer.style.rotate = `${Math.atan2(next.y - at.y, next.x - at.x + 0.01) * 57.3 + 90}deg`;
  }

  const fadeEl = $('.fade');
  let fadeTimer = 0;
  let fadeDone = null;
  function fade(toBlack, ms = 600) {
    clearTimeout(fadeTimer);
    fadeDone?.();
    fadeEl.style.transitionDuration = `${ms}ms`;
    void fadeEl.offsetWidth;
    fadeEl.classList.toggle('is-black', !!toBlack);
    return new Promise((resolve) => { fadeDone = resolve; fadeTimer = setTimeout(resolve, ms); });
  }

  renderSpecimen();
  renderSettings();
  setFlight({});

  return {
    on(event, cb) {
      if (!listeners.has(event)) listeners.set(event, new Set());
      listeners.get(event).add(cb);
      return () => listeners.get(event).delete(cb);
    },
    setLoading,
    get screen() { return current; },
    showMenu() { resetToast(); show('menu'); },
    showHUD() { show('hud'); },
    // Only interrupts flight: losing pointer lock must not replace the end screen or a menu.
    showPause() { if (current === 'hud' || current === 'none') show('pause'); },
    showEnd,
    hideAll() { show('none'); },
    setProgress,
    setPrompt,
    toast,
    setFlight,
    setCompass,
    setHint,
    setMapData(data) { map.setData(data); },
    showMap,
    updateMap(state) { map.update(state); },
    get mapOpen() { return map.open; },
    setQualityInfo(text) { $('.quality-info').textContent = text ?? ''; },
    setWeather,
    setSetting(key, value) { setSetting(key, value, true); },
    fade,
    get current() { return current; },
    get selected() { return butterflies[selected]?.id; },
    get settings() { return { ...state }; },
    dispose() { window.removeEventListener('keydown', onKey, true); resetToast(); clearTimeout(fadeTimer); map.dispose(); el.remove(); },
  };
}
