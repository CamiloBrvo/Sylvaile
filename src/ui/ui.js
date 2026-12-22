// UI layer of Sylvaile: every screen and HUD element. Plain DOM, no framework.
import '@fontsource/im-fell-english/400.css';
import '@fontsource/im-fell-english/400-italic.css';
import '@fontsource/alegreya-sans/400.css';
import '@fontsource/alegreya-sans/500.css';
import '@fontsource/alegreya-sans/700.css';
import './ui.css';

const CONTROLS = [
  [['Souris'], 'Orienter le vol'],
  [['Z', 'W', '↑'], 'Avancer'],
  [['S', '↓'], 'Freiner'],
  [['Q', 'A', 'D', '←', '→'], 'Pencher'],
  [['Espace'], 'Monter'],
  [['Ctrl', 'C'], 'Descendre'],
  [['Maj'], 'Accélérer'],
  [['E', 'Clic'], 'Se poser, s’envoler'],
  [['Échap'], 'Pause'],
];

const SLIDERS = [
  ['master', 'Volume général', 0, 1, 0.05],
  ['music', 'Musique', 0, 1, 0.05],
  ['sfx', 'Forêt et effets', 0, 1, 0.05],
  ['sensitivity', 'Sensibilité de la souris', 0.3, 2, 0.05],
];
const QUALITY = [['low', 'Basse'], ['medium', 'Moyenne'], ['high', 'Haute']];

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// Coneflower glyph. Petals hinge at the base of the cone: folded up = asleep, drooping = open.
const PETALS = [ // [closed angle, open angle] in degrees, 0 = straight up
  [-24, -100], [24, 100], [-16, -125], [16, 125], [-9, -150], [9, 150], [0, 180],
];
function flowerSVG(cls = '') {
  const petals = PETALS.map(([c, o]) =>
    `<path class="petal" style="--c:${c}deg;--o:${o}deg" d="M0 0C-3.6 -4 -4 -13.5 -1.3 -18.5Q0 -17 1.3 -18.5C4 -13.5 3.6 -4 0 0Z"/>`).join('');
  return `<svg class="flower ${cls}" viewBox="-20 -19 40 41" aria-hidden="true">
    <path class="stem" d="M0 2C1.5 9 -1.5 14 0 21"/><g>${petals}</g>
    <g class="bud">
      <path class="bud-body" d="M0 -15C3 -10.5 6.8 -6.5 6 -1.5C5.4 2.5 2.6 4 0 4S-5.4 2.5 -6 -1.5C-6.8 -6.5 -3 -10.5 0 -15Z"/>
      <path class="bud-tip" d="M0 -15C1.6 -12.6 3.3 -10.6 4.4 -8.6Q2.2 -10 0 -7.6Q-2.2 -10 -4.4 -8.6C-3.3 -10.6 -1.6 -12.6 0 -15Z"/>
      <path class="bud-seam" d="M0 -7.6C1.3 -3.5 .8 0 0 4M-6 -1.5Q-3.5 1 -2.4 3.6M6 -1.5Q3.5 1 2.4 3.6"/>
    </g>
    <path class="cone" d="M-6 2C-7 -6 -3.5 -9.5 0 -9.5S7 -6 6 2Q0 4.5 -6 2Z"/>
    <g class="seeds"><circle cx="-2.6" cy="-4" r=".9"/><circle cx="1.4" cy="-6" r=".9"/><circle cx="2.8" cy="-1.8" r=".9"/><circle cx="-.6" cy="-.8" r=".9"/></g>
  </svg>`;
}

// Hand-drawn pen stroke shown under the focused item.
const STROKE = '<svg class="ink" viewBox="0 0 200 12" preserveAspectRatio="none" aria-hidden="true"><path d="M2 8C40 4.5 92 9.5 138 6.5C164 4.8 184 3.5 195 5.2C199 6 196 9.5 191 8"/></svg>';

const item = (action, label, extra = '') =>
  `<button type="button" class="item ${extra}" data-nav data-action="${action}"><span>${label}</span>${STROKE}</button>`;

export function createUI({ root, butterflies = [], settings = {} }) {
  const state = { master: 0.8, music: 0.7, sfx: 0.8, sensitivity: 1, invertY: false, quality: 'high', ...settings };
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
    <div class="loading-box">
      ${flowerSVG('loading-flower')}
      <h1 class="wordmark">Sylvaile</h1>
      <p class="loading-text" role="status">La forêt s’éveille…</p>
      <div class="loading-line" role="progressbar" aria-label="Chargement" aria-valuemin="0" aria-valuemax="100"><i></i></div>
    </div>
  </section>

  <section class="screen column menu" data-screen="menu" aria-label="Menu principal">
    <header class="stage" style="--i:0">
      <h1 class="wordmark">Sylvaile</h1>
      <p class="lede">Huit fleurs dorment dans la vieille forêt. Pose-toi sur elles pour ramener la lumière.</p>
    </header>
    <nav class="items stage" style="--i:1">
      ${item('play', 'S’envoler', 'primary')}
      ${item('settings', 'Réglages')}
      ${item('controls', 'Commandes')}
    </nav>
    <div class="specimen stage" style="--i:2" role="group" aria-label="Choix du papillon">
      <div class="specimen-head">
        <button type="button" class="arrow" data-nav data-action="prev" aria-label="Papillon précédent">‹</button>
        <h2 class="specimen-name" aria-live="polite"></h2>
        <button type="button" class="arrow" data-nav data-action="next" aria-label="Papillon suivant">›</button>
      </div>
      <div class="specimen-body">
        <p class="latin" lang="la"></p>
        <p class="note"></p>
      </div>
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
      <div class="field">
        <span class="field-name" id="ui-quality">Qualité d’image</span>
        <div class="choices" role="radiogroup" aria-labelledby="ui-quality">
          ${QUALITY.map(([v, l]) => `<button type="button" role="radio" data-nav data-action="quality" data-value="${v}"><span>${l}</span>${STROKE}</button>`).join('')}
        </div>
      </div>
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
    </div>
    <p class="prompt" aria-live="polite"><kbd></kbd><span></span></p>
    <div class="toast" role="status"><p class="toast-title"></p><p class="toast-sub"></p></div>
  </section>

  <div class="fade" aria-hidden="true"></div>`;
  root.appendChild(el);

  const $ = (s) => el.querySelector(s);
  const $$ = (s) => [...el.querySelectorAll(s)];
  const screens = Object.fromEntries($$('.screen').map((s) => [s.dataset.screen, s]));
  for (const s of Object.values(screens)) { s.inert = true; s.setAttribute('aria-hidden', 'true'); }

  /* ---------- screens ---------- */
  function show(name) {
    if (name === current) return;
    const active = document.activeElement;
    if (active && el.contains(active)) { lastFocus[current] = active; active.blur(); }
    current = name;
    el.dataset.current = name;
    for (const [key, s] of Object.entries(screens)) {
      const on = key === name;
      s.classList.toggle('is-active', on);
      s.inert = !on;
      s.setAttribute('aria-hidden', String(!on));
    }
    if (name !== 'hud' && name !== 'loading' && name !== 'none') focusDefault();
  }

  const navItems = () => [...(screens[current]?.querySelectorAll('[data-nav]') ?? [])]
    .filter((n) => n.getAttribute('role') !== 'radio' || n.dataset.value === state.quality);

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
      const on = b.dataset.value === state.quality;
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
    }
  }
  function setSetting(key, value) {
    if (state[key] === value) return;
    state[key] = value;
    renderSettings();
    emit('setting', key, value);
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
    quality(node) { setSetting('quality', node.dataset.value); },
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
        const i = QUALITY.findIndex(([v]) => v === state.quality);
        const v = QUALITY[Math.max(0, Math.min(QUALITY.length - 1, i + step))][0];
        setSetting('quality', v); focus($(`[data-value="${v}"]`), false);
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
  let bloomTotal = -1;
  function setProgress(n, total) {
    const box = $('.blooms');
    if (total !== bloomTotal) {
      box.innerHTML = Array.from({ length: total }, () => flowerSVG()).join('');
      bloomTotal = total; bloomCount = -1;
      box.getBoundingClientRect(); // so that the first opening is animated too
    }
    if (n === bloomCount) return;
    [...box.children].forEach((f, i) => f.classList.toggle('open', i < n));
    box.setAttribute('aria-label', `${n} fleurs réveillées sur ${total}`);
    bloomCount = n;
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
  function setCompass(angleRad, distance) {
    if (angleRad == null || !Number.isFinite(angleRad)) { compass.classList.remove('is-on'); return; }
    // 0 = straight ahead (top of screen), positive = to the right. The marker rides an inner ellipse.
    const sin = Math.sin(angleRad), cos = Math.cos(angleRad);
    const x = 50 + sin * 43;
    const y = 50 - cos * (cos > 0 ? 43 : 30);
    compass.style.left = `${x.toFixed(2)}%`;
    compass.style.top = `${y.toFixed(2)}%`;
    compass.querySelector('svg').style.transform = `rotate(${angleRad}rad)`;
    compass.querySelector('span').textContent = Number.isFinite(distance) ? `${Math.round(distance)} m` : '';
    compass.classList.add('is-on');
  }

  /* ---------- end, loading, fade ---------- */
  function showEnd({ timeSec = 0, landings = 0, blooms = 0 } = {}) {
    const total = Math.round(timeSec);
    const min = Math.floor(total / 60), sec = total % 60;
    const time = min ? `${min} min ${String(sec).padStart(2, '0')} s` : `${sec} s`;
    const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;
    const garland = $('.garland');
    garland.innerHTML = Array.from({ length: blooms }, () => flowerSVG()).join('');
    $('.summary').innerHTML =
      `Tu as réveillé <strong>${plural(blooms, 'fleur', 'fleurs')}</strong> en <strong>${esc(time)}</strong>, ` +
      `après <strong>${plural(landings, 'halte', 'haltes')}</strong> dans la forêt.`;
    resetToast();
    show('end');
    garland.getBoundingClientRect();
    [...garland.children].forEach((f, i) => { f.style.setProperty('--delay', `${0.5 + i * 0.14}s`); f.classList.add('open'); });
  }

  const loadingPetals = $$('.loading-flower .petal');
  function setLoading(p) {
    const v = Math.max(0, Math.min(1, p || 0));
    if (current !== 'loading') show('loading');
    $('.loading-line i').style.transform = `scaleX(${v})`;
    $('.loading-line').setAttribute('aria-valuenow', Math.round(v * 100));
    loadingPetals.forEach((petal, i) => {
      const [c, o] = PETALS[i];
      petal.style.transform = `rotate(${c + (o - c) * v}deg) scale(${0.35 + 0.65 * v})`;
    });
    const open = Math.max(0, Math.min(1, (v - 0.15) / 0.5));
    $('.loading-flower .bud').style.opacity = 1 - open;
    $('.loading-flower .cone').style.opacity = open;
    $('.loading-flower .seeds').style.opacity = open;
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
    fade,
    get current() { return current; },
    get selected() { return butterflies[selected]?.id; },
    get settings() { return { ...state }; },
    dispose() { window.removeEventListener('keydown', onKey, true); resetToast(); clearTimeout(fadeTimer); el.remove(); },
  };
}
