// Procedural audio of Sylvaile: WebAudio only, no files.
// timeOfDay01: 0 = night, 0.5 = noon, 1 = night. flap01: wing effort (0 still .. 1 hard).
// Weather (update fields, 0 when absent): rain01, wind01, storm01, snow01, shelter01 (1 = under the canopy).
// Cabin (same rule): fire01 (crackling fireplace), indoor01 (1 = inside: rain, wind and birds are muffled).

const clamp01 = (v) => Math.max(0, Math.min(1, Number.isFinite(v) ? v : 0));
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (list) => list[(Math.random() * list.length) | 0];
const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);

// D lydian
const CHORDS = [
  [50, 57, 64, 66], // Dadd9
  [50, 56, 59, 64], // E/D (the lydian colour)
  [47, 54, 57, 62], // Bm7
  [43, 54, 57, 61], // Gmaj7(#11)
  [45, 52, 61, 64], // A
  [50, 57, 61, 66], // Dmaj7
];
const SCALE = [62, 64, 66, 69, 71, 74, 76, 78, 81, 83]; // D major pentatonic over two octaves
const WEATHER_KEYS = ['rain01', 'wind01', 'storm01', 'snow01', 'shelter01', 'fire01', 'indoor01'];
const TICK_VOICES = 8;   // drops pattering on leaves
const DRIP_VOICES = 4;   // fat drops falling from the branches
const MAX_THUNDERS = 3;
const CRACKLE_VOICES = 5;  // sparks of the fireplace

export function createAudio({ context = null } = {}) {
  let ctx = null;
  let n = null;            // node graph
  let timer = 0;
  let suspendTimer = 0;
  let scene = 'menu';
  const volumes = { master: 0.8, music: 0.7, sfx: 0.8 };
  const world = { speed01: 0, flap01: 0, landed: true, water01: 0, blooms01: 0, timeOfDay01: 0.5, rain01: 0, wind01: 0, storm01: 0, snow01: 0, shelter01: 0, fire01: 0, indoor01: 0 };
  const next = { chord: 0, pluck: 0, bird: 0, cricket: 0, gust: 0, bubble: 0, bell: 0, drop: 0, drip: 0, squall: 0, spark: 0, flame: 0 };
  let chordIndex = 0;
  let melodyPos = 4;
  let lastUpdate = -1;
  let birdMood = 1;       // 0 = birds silent; falls at once with rain, comes back slowly
  let thunders = 0;

  /* ---------- helpers ---------- */
  const gain = (v = 0, dest) => { const g = ctx.createGain(); g.gain.value = v; if (dest) g.connect(dest); return g; };
  const filter = (type, freq, q = 0.7, dest) => {
    const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q; if (dest) f.connect(dest); return f;
  };
  const panner = (pan, dest) => {
    const p = ctx.createStereoPanner(); p.pan.value = pan; p.connect(dest); return p;
  };
  const glide = (param, value, tau = 0.08, t = ctx.currentTime) => param.setTargetAtTime(value, t, tau);

  // Envelope that starts and ends exactly at zero, so it never clicks.
  function envelope(param, t, peak, attack, hold, release) {
    param.setValueAtTime(0, t);
    param.linearRampToValueAtTime(peak, t + attack);
    param.setValueAtTime(peak, t + attack + hold);
    param.setTargetAtTime(0, t + attack + hold, release / 4);
    param.linearRampToValueAtTime(0, t + attack + hold + release * 1.6);
    return t + attack + hold + release * 1.6 + 0.02;
  }
  // Frees a whole voice once its source has stopped.
  function release(source, ...nodes) {
    source.onended = () => { source.disconnect(); nodes.forEach((x) => x.disconnect()); };
  }
  function osc(type, freq, t, stop, dest) {
    const o = ctx.createOscillator();
    o.type = type; o.frequency.setValueAtTime(freq, t); o.connect(dest); o.start(t); o.stop(stop);
    return o;
  }

  // kind: 'white', 'pink' or 'brown'
  function noiseBuffer(seconds, kind) {
    const len = Math.floor(seconds * ctx.sampleRate);
    const fadeLen = Math.floor(0.2 * ctx.sampleRate);
    const raw = new Float32Array(len + fadeLen);
    let b0 = 0, b1 = 0, b2 = 0;
    for (let i = 0; i < raw.length; i++) {
      const w = Math.random() * 2 - 1;
      if (kind === 'brown') {
        b0 = (b0 + 0.02 * w) / 1.02; raw[i] = b0 * 3;
      } else if (kind === 'pink') {
        b0 = 0.99765 * b0 + w * 0.099046; b1 = 0.963 * b1 + w * 0.2965164; b2 = 0.57 * b2 + w * 1.0526913;
        raw[i] = (b0 + b1 + b2 + w * 0.1848) * 0.16;
      } else raw[i] = w * 0.5;
    }
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const out = buf.getChannelData(0);
    out.set(raw.subarray(0, len));
    for (let i = 0; i < fadeLen; i++) { // equal-power crossfade of the tail into the head: seamless loop
      const k = (i / fadeLen) * Math.PI / 2;
      out[i] = raw[i] * Math.sin(k) + raw[len + i] * Math.cos(k);
    }
    return buf;
  }
  function noiseLoop(buffer, dest) {
    const s = ctx.createBufferSource(); s.buffer = buffer; s.loop = true; s.connect(dest);
    s.start(0, Math.random() * buffer.duration * 0.9);
    return s;
  }

  function impulse(seconds) {
    const len = Math.floor(seconds * ctx.sampleRate);
    const buf = ctx.createBuffer(2, len, ctx.sampleRate);
    for (let c = 0; c < 2; c++) {
      const d = buf.getChannelData(c);
      let low = 0;
      for (let i = 0; i < len; i++) {
        const x = i / len;
        const a = 0.85 - 0.7 * x; // the tail gets darker
        low += a * ((Math.random() * 2 - 1) - low);
        d[i] = low * Math.pow(1 - x, 3) * Math.min(1, i / (0.012 * ctx.sampleRate));
      }
    }
    return buf;
  }

  /* ---------- graph ---------- */
  function build() {
    const g = {};
    g.out = gain(0.9, ctx.destination);
    g.limiter = ctx.createDynamicsCompressor();
    Object.entries({ threshold: -12, knee: 6, ratio: 16, attack: 0.003, release: 0.3 })
      .forEach(([k, v]) => { g.limiter[k].value = v; });
    g.limiter.connect(g.out);
    g.visibility = gain(1, g.limiter);
    g.master = gain(volumes.master, g.visibility);
    g.music = gain(volumes.music, g.master);
    g.sfx = gain(volumes.sfx, g.master);

    g.reverb = ctx.createConvolver(); g.reverb.buffer = impulse(3.4);
    g.musicWet = gain(0.55, g.music);
    g.sfxWet = gain(0.4, g.sfx);
    g.reverb.connect(g.musicWet);
    g.musicSend = gain(1, g.reverb);
    g.sfxReverb = ctx.createConvolver(); g.sfxReverb.buffer = impulse(2.2);
    g.sfxReverb.connect(g.sfxWet);
    g.sfxSend = gain(1, g.sfxReverb);

    g.duck = gain(1, g.music);        // storm mutes the music a little
    g.duck.connect(g.musicSend);
    g.scene = gain(1, g.duck);        // music level per scene
    // cabin walls: everything outdoors goes through these two (dry, and on its way to the reverb)
    g.doorGain = gain(1, g.sfx);
    g.door = filter('lowpass', 19000, 0.3, g.doorGain);
    g.doorWetGain = gain(1, g.sfxSend);
    g.doorWet = filter('lowpass', 19000, 0.3, g.doorWetGain);
    g.hush = filter('lowpass', 19000, 0.3, g.door); // snow muffles the forest
    g.hush.connect(g.doorWet);
    g.ambience = gain(scene === 'menu' ? 0.6 : 1, g.hush);
    g.weather = gain(scene === 'menu' ? 0.6 : 1, g.door);

    const pink = noiseBuffer(7, 'pink');
    const white = noiseBuffer(3, 'white');
    g.white = white;
    g.brown = noiseBuffer(5, 'brown');

    // wind: a low body and a leafy upper layer
    g.windGain = gain(0.11, g.ambience);
    g.windFilter = filter('lowpass', 480, 0.5, g.windGain);
    noiseLoop(pink, g.windFilter);
    g.leafGain = gain(0.012, g.ambience);
    noiseLoop(pink, filter('bandpass', 2600, 0.6, g.leafGain));

    // stream
    g.water = gain(0, g.ambience);
    g.waterLow = filter('bandpass', 520, 0.8, g.water);
    g.waterHigh = filter('bandpass', 1900, 1.2, gain(0.5, g.water));
    noiseLoop(pink, g.waterLow);
    noiseLoop(white, gain(0.22, g.waterHigh));

    // wing flutter: noise whose amplitude beats at wing rate
    g.flutter = gain(0, g.sfx);
    const beat = gain(0.5, g.flutter);
    g.flutterLfo = ctx.createOscillator(); g.flutterLfo.type = 'sine'; g.flutterLfo.frequency.value = 8;
    g.flutterLfo.connect(gain(0.5, beat.gain)); g.flutterLfo.start();
    noiseLoop(pink, filter('highpass', 180, 0.5, filter('lowpass', 850, 0.8, beat)));

    // air rush
    g.air = gain(0, g.sfx);
    g.airFilter = filter('bandpass', 500, 0.7, g.air);
    noiseLoop(pink, g.airFilter);

    // rain bed: a fine hiss and a soft body, both swelling slightly
    g.rainSwell = gain(1, g.weather);
    g.rainHiss = gain(0, g.rainSwell);
    g.rainTone = filter('lowpass', 7000, 0.4, g.rainHiss);
    noiseLoop(white, filter('highpass', 1300, 0.4, g.rainTone));
    g.rainBody = gain(0, g.rainSwell);
    noiseLoop(pink, filter('bandpass', 750, 0.5, g.rainBody));

    // drops: fixed pools of voices that stay silent between drops, so nothing is ever allocated
    g.ticks = Array.from({ length: TICK_VOICES }, (_, i) => {
      const p = panner((i / (TICK_VOICES - 1)) * 1.6 - 0.8, g.weather);
      const env = gain(0, p);
      const f = filter('bandpass', 3000, 2.2, env);
      noiseLoop(white, f);
      return { f, env, free: 0 };
    });
    g.drips = Array.from({ length: DRIP_VOICES }, (_, i) => {
      const p = panner([-0.6, 0.35, -0.2, 0.7][i % 4], g.weather);
      p.connect(g.doorWet);
      const env = gain(0, p);
      const o = ctx.createOscillator(); o.connect(env); o.start();
      return { o, env, free: 0 };
    });

    // weather wind: amount (wind01) times a gust shape moved by the scheduler
    g.gustAmount = gain(0, g.weather);
    g.gust = gain(0.5, g.gustAmount);
    g.gustFilter = filter('bandpass', 420, 0.8, g.gust);
    noiseLoop(pink, g.gustFilter);
    g.howl = filter('bandpass', 700, 7, gain(0.16, g.gust));
    noiseLoop(pink, g.howl);

    // snow: faint airy shimmer
    g.snowAir = gain(0, g.weather);
    g.shimmer = gain(0.6, g.snowAir);
    g.shimmerFilter = filter('bandpass', 5600, 3, g.shimmer);
    noiseLoop(white, g.shimmerFilter);
    g.shimmer.connect(g.doorWet);

    g.thunder = filter('highpass', 30, 0.5, g.door);
    g.thunder.connect(g.doorWet);

    // fireplace: a soft flickering roar and a fixed pool of sparks
    g.fire = gain(0, g.sfx);
    g.fire.connect(g.sfxSend);
    g.flame = gain(0.7, g.fire);
    g.flameFilter = filter('lowpass', 320, 0.6, gain(0.16, g.flame));
    noiseLoop(g.brown, g.flameFilter);
    noiseLoop(pink, filter('bandpass', 900, 0.6, gain(0.05, g.flame)));
    g.sparks = Array.from({ length: CRACKLE_VOICES }, (_, i) => {
      const env = gain(0, panner((i / (CRACKLE_VOICES - 1)) * 0.7 - 0.35, g.fire));
      const f = filter('bandpass', 2000, 1.4, env);
      noiseLoop(white, f);
      return { f, env, free: 0 };
    });
    return g;
  }

  /* ---------- instruments ---------- */
  function pad(midi, t, dur, level) {
    const env = gain(0, n.scene);
    const lp = filter('lowpass', 700 + world.blooms01 * 900, 0.4, env);
    const stop = envelope(env.gain, t, level, 3.2, Math.max(0, dur - 3.2), 4);
    const a = osc('triangle', hz(midi), t, stop, lp); a.detune.value = -5;
    const b = osc('sine', hz(midi), t, stop, lp); b.detune.value = 6;
    release(a, lp, env); release(b);
  }
  function kalimba(midi, t, level, pan = rand(-0.5, 0.5), bus = n.scene) {
    const p = panner(pan, bus);
    const env = gain(0, p);
    const stop = envelope(env.gain, t, level, 0.006, 0, 1.6);
    const a = osc('sine', hz(midi), t, stop, env);
    const hiEnv = gain(0, p);
    const hiStop = envelope(hiEnv.gain, t, level * 0.12, 0.004, 0, 0.18);
    const b = osc('sine', hz(midi) * 3.01, t, hiStop, hiEnv);
    release(a, env); release(b, hiEnv);
    setTimeoutDisconnect(a, p);
  }
  function harp(midi, t, level, pan = rand(-0.6, 0.6), bus = n.scene) {
    const p = panner(pan, bus);
    const env = gain(0, p);
    const lp = filter('lowpass', 3200, 0.5, env);
    lp.frequency.setValueAtTime(3200, t);
    lp.frequency.setTargetAtTime(600, t, 0.35);
    const stop = envelope(env.gain, t, level, 0.01, 0, 2.4);
    const a = osc('triangle', hz(midi), t, stop, lp);
    release(a, lp, env);
    setTimeoutDisconnect(a, p);
  }
  // Also free the panner of a voice once it has ended.
  function setTimeoutDisconnect(source, node) {
    const previous = source.onended;
    source.onended = () => { previous?.(); node.disconnect(); };
  }

  // Filtered noise burst with a moving cutoff.
  function swish(t, { from, to, dur, level, type = 'bandpass', q = 0.9, bus = n.sfx }) {
    const env = gain(0, bus);
    const f = filter(type, from, q, env);
    f.frequency.setValueAtTime(from, t);
    f.frequency.exponentialRampToValueAtTime(to, t + dur);
    const s = ctx.createBufferSource(); s.buffer = n.white; s.loop = true; s.connect(f);
    const stop = envelope(env.gain, t, level, dur * 0.35, 0, dur * 0.55);
    s.start(t, Math.random()); s.stop(stop);
    release(s, f, env);
  }

  /* ---------- forest life ---------- */
  function chirpNote(t, f0, f1, dur, level, dest) {
    const env = gain(0, dest);
    const stop = envelope(env.gain, t, level, dur * 0.3, dur * 0.25, dur * 0.3);
    const o = osc('sine', f0, t, stop, env);
    o.frequency.exponentialRampToValueAtTime(f1, t + dur);
    release(o, env);
    return o;
  }
  function bird(t) {
    const distance = Math.random();
    const out = gain(1 - distance * 0.6, panner(rand(-0.9, 0.9), n.ambience));
    const lp = filter('lowpass', 7000 - distance * 4200, 0.5, out);
    const level = 0.035;
    const base = rand(2100, 3600);
    const species = (Math.random() * 4) | 0;
    let end = t;
    if (species === 0) { // quick rising chirps
      const count = 2 + ((Math.random() * 4) | 0);
      for (let i = 0; i < count; i++) { chirpNote(end, base * rand(0.9, 1.05), base * rand(1.25, 1.5), rand(0.05, 0.09), level, lp); end += rand(0.11, 0.18); }
    } else if (species === 1) { // trill
      const count = 8 + ((Math.random() * 8) | 0);
      for (let i = 0; i < count; i++) { chirpNote(end, base * 1.25, base, 0.04, level * 0.7 * (1 - i / (count * 1.6)), lp); end += 0.062; }
    } else if (species === 2) { // two-tone whistle
      const f = rand(1500, 2300);
      chirpNote(end, f * 1.19, f * 1.17, 0.28, level, lp); end += 0.38;
      chirpNote(end, f, f * 0.98, 0.42, level, lp); end += 0.45;
    } else { // warble
      const count = 4 + ((Math.random() * 5) | 0);
      for (let i = 0; i < count; i++) { const d = rand(0.06, 0.14); chirpNote(end, base * rand(0.8, 1.35), base * rand(0.8, 1.35), d, level * 0.8, lp); end += d + rand(0.01, 0.05); }
    }
    const tail = osc('sine', 20, t, end + 0.6, gain(0)); // silent marker to free the bus
    release(tail, lp, out);
  }
  function cricket(t, level) {
    const p = panner(rand(-0.95, 0.95), n.ambience);
    const env = gain(0, p);
    const f = rand(3900, 4600);
    const pulses = 3 + ((Math.random() * 3) | 0);
    env.gain.setValueAtTime(0, t);
    for (let i = 0; i < pulses; i++) {
      const at = t + i * 0.034;
      env.gain.linearRampToValueAtTime(level, at + 0.008);
      env.gain.linearRampToValueAtTime(0, at + 0.026);
      env.gain.setValueAtTime(0, at + 0.033);
    }
    const o = osc('sine', f, t, t + pulses * 0.034 + 0.02, env);
    release(o, env, p);
  }

  /* ---------- weather ---------- */
  function tick(t, level) {
    const v = n.ticks.find((x) => x.free <= t);
    if (!v) return;
    const dur = rand(0.014, 0.045);
    const sheltered = world.shelter01;
    v.f.frequency.setValueAtTime(rand(1800, 5200) * (1 - 0.35 * sheltered), t);
    v.env.gain.setValueAtTime(0, t);
    v.env.gain.linearRampToValueAtTime(level, t + 0.002);
    v.env.gain.linearRampToValueAtTime(level * 0.22, t + dur * 0.35);
    v.env.gain.linearRampToValueAtTime(0, t + dur);
    v.free = t + dur + 0.004;
  }
  function drip(t, level) {
    const v = n.drips.find((x) => x.free <= t);
    if (!v) return;
    const f = rand(480, 1250);
    v.o.frequency.setValueAtTime(f, t);
    v.o.frequency.exponentialRampToValueAtTime(f * rand(1.5, 2.1), t + 0.055);
    v.env.gain.setValueAtTime(0, t);
    v.env.gain.linearRampToValueAtTime(level, t + 0.005);
    v.env.gain.linearRampToValueAtTime(level * 0.25, t + 0.035);
    v.env.gain.linearRampToValueAtTime(0, t + 0.09);
    v.free = t + 0.1;
  }
  const spread = (mean) => Math.min(mean * 3, -Math.log(1 - Math.random()) * mean); // irregular intervals

  function scheduleWeather(end) {
    const { rain01: rain, shelter01: shelter, wind01: wind, snow01: snow } = world;
    if (rain < 0.02) next.drop = next.drip = end;
    while (next.drop < end) {
      tick(next.drop, rand(0.015, 0.075) * (0.45 + 0.55 * rain) * (1 - 0.3 * shelter));
      next.drop += spread(1 / ((5 + 34 * rain) * (1 - 0.45 * shelter)));
    }
    while (next.drip < end) {
      drip(next.drip, rand(0.006, 0.022) * (1 + 1.1 * shelter));
      next.drip += 0.04 + spread(1 / (rain * (0.8 + 5 * shelter) + 0.15));
    }
    while (next.squall < end) {
      const t = next.squall;
      const s = Math.random();
      n.gust.gain.setTargetAtTime(0.3 + 0.7 * s, t, 0.7);
      n.gustFilter.frequency.setTargetAtTime(260 + 500 * s * (0.4 + wind), t, 0.9);
      n.howl.frequency.setTargetAtTime(520 + 380 * s, t, 1.1);
      n.rainSwell.gain.setTargetAtTime(rand(0.82, 1.12), t, 0.8);
      if (snow > 0.02) {
        n.shimmer.gain.setTargetAtTime(rand(0.15, 1), t, 0.9);
        n.shimmerFilter.frequency.setTargetAtTime(rand(4600, 6800), t, 1.2);
      }
      next.squall += rand(1.1, 3.2);
    }
  }

  function spark(t, level, freq, dur) {
    const v = n.sparks.find((x) => x.free <= t);
    if (!v) return;
    v.f.frequency.setValueAtTime(freq, t);
    v.env.gain.setValueAtTime(0, t);
    v.env.gain.linearRampToValueAtTime(level, t + 0.0015);
    v.env.gain.linearRampToValueAtTime(level * 0.18, t + dur * 0.3);
    v.env.gain.linearRampToValueAtTime(0, t + dur);
    v.free = t + dur + 0.004;
  }
  function scheduleFire(end) {
    if (world.fire01 < 0.01) { next.spark = next.flame = end; return; }
    while (next.spark < end) {
      const pop = Math.random() < 0.1;
      if (pop) spark(next.spark, rand(0.14, 0.26), rand(600, 1300), rand(0.04, 0.08));
      else spark(next.spark, rand(0.03, 0.13), rand(1500, 4800), rand(0.008, 0.025));
      next.spark += Math.random() < 0.35 ? rand(0.02, 0.06) : rand(0.08, 0.4);
    }
    while (next.flame < end) {
      n.flame.gain.setTargetAtTime(rand(0.45, 1), next.flame, 0.12);
      n.flameFilter.frequency.setTargetAtTime(rand(240, 460), next.flame, 0.15);
      next.flame += rand(0.15, 0.5);
    }
  }

  // Rolling thunder. distance01: 0 = overhead (sharp crack), 1 = far away (low roll).
  function thunder(t, distance01 = 0.5) {
    if (thunders >= MAX_THUNDERS) return;
    thunders++;
    const d = clamp01(distance01);
    const near = 1 - d;
    const level = 0.34 + 0.42 * near;

    const env = gain(0, n.thunder);
    const lp = filter('lowpass', 200, 0.5, env);
    const s = ctx.createBufferSource(); s.buffer = n.brown; s.loop = true; s.connect(lp);
    lp.frequency.setValueAtTime(240 + 900 * near * near, t);
    env.gain.setValueAtTime(0, t);
    let at = t + 0.04 + 0.6 * d;
    env.gain.linearRampToValueAtTime(level, at);
    const rolls = 4 + ((Math.random() * 3) | 0);
    for (let i = 0; i < rolls; i++) { // several rumbles, each weaker and darker
      const k = 1 - i / (rolls + 0.6);
      at += rand(0.18, 0.42);
      env.gain.linearRampToValueAtTime(level * k * rand(0.3, 0.5), at);
      at += rand(0.14, 0.38);
      env.gain.linearRampToValueAtTime(level * k * rand(0.65, 1), at);
      lp.frequency.setTargetAtTime((110 + 320 * near) * (0.6 + 0.6 * k) * rand(0.8, 1.2), at - 0.15, 0.2);
    }
    const tail = 1.6 + 1.4 * d;
    env.gain.linearRampToValueAtTime(0, at + tail);
    s.start(t, Math.random() * 4); s.stop(at + tail + 0.05);
    s.onended = () => { thunders--; s.disconnect(); lp.disconnect(); env.disconnect(); };

    if (near > 0.35) { // the crack: a few quick tearing bursts, kept below the harsh range
      const k = (near - 0.35) / 0.65;
      const crack = gain(0, n.thunder);
      const top = filter('lowpass', 4200, 0.5, crack);
      const band = filter('bandpass', 1500, 0.6, top);
      const c = ctx.createBufferSource(); c.buffer = n.white; c.loop = true; c.connect(band);
      crack.gain.setValueAtTime(0, t);
      let x = t;
      for (const a of [0.55, 1, 0.6, 0.35]) {
        crack.gain.linearRampToValueAtTime(0.5 * k * a, x + 0.008);
        x += rand(0.04, 0.09);
        crack.gain.linearRampToValueAtTime(0.09 * k * a, x);
      }
      crack.gain.linearRampToValueAtTime(0, x + 0.45);
      band.frequency.setValueAtTime(2100, t);
      band.frequency.exponentialRampToValueAtTime(500, x + 0.4);
      c.start(t, Math.random()); c.stop(x + 0.5);
      release(c, band, top, crack);
    }
  }

  /* ---------- scheduler ---------- */
  function schedule(now, horizon) {
    const end = now + horizon;
    const b = world.blooms01;
    const night = Math.abs(world.timeOfDay01 - 0.5) * 2;
    for (const k of Object.keys(next)) if (next[k] < now) next[k] = now + (k === 'chord' ? 0.05 : rand(0.3, 1.5));

    while (next.chord < end) {
      const t = next.chord;
      const chord = CHORDS[chordIndex];
      chord.forEach((m, i) => pad(m, t + i * 0.12, 9, 0.028));
      if (b > 0.2) pad(chord[0] - 12, t, 9, 0.02 + 0.02 * b);
      if (b > 0.45) { pad(chord[2] + 12, t + 1.5, 7, 0.012); pad(chord[3] + 12, t + 2.5, 6, 0.01); }
      chordIndex = Math.random() < 0.2 ? (Math.random() * CHORDS.length) | 0 : (chordIndex + 1) % CHORDS.length;
      next.chord += 8.5;
    }
    while (next.pluck < end) {
      const t = next.pluck;
      // a wandering melody, small steps, many rests
      melodyPos = Math.max(0, Math.min(SCALE.length - 1, melodyPos + pick([-2, -1, -1, 1, 1, 2, 3, -3])));
      if (Math.random() < 0.34 + 0.4 * b) {
        const voice = Math.random() < 0.65 ? kalimba : harp;
        voice(SCALE[melodyPos], t, rand(0.05, 0.09));
        if (Math.random() < 0.12 + 0.25 * b) harp(SCALE[Math.max(0, melodyPos - 3)], t + 0.36, 0.04);
      }
      next.pluck += pick([0.72, 0.72, 1.44, 0.36, 2.16]);
    }
    while (next.bell < end) {
      if (b > 0.65) kalimba(pick(SCALE) + 12, next.bell, 0.022 * b);
      next.bell += rand(1.8, 4.5);
    }
    scheduleWeather(end);
    scheduleFire(end);
    while (next.bird < end) {
      if (Math.random() > night * 0.75 && Math.random() < birdMood) bird(next.bird);
      next.bird += rand(1.2, 6.5) * (1.3 - 0.55 * b);
    }
    while (next.cricket < end) {
      const dry = clamp01(1 - 2.2 * world.rain01) * (1 - world.storm01) * (1 - world.snow01);
      if (dry > 0.02) cricket(next.cricket, (0.0025 + 0.008 * night) * dry);
      next.cricket += Math.random() < 0.8 ? rand(0.28, 0.55) : rand(1.5, 4);
    }
    while (next.gust < end) {
      const t = next.gust;
      const strength = Math.random();
      n.windGain.gain.setTargetAtTime(0.06 + 0.11 * strength, t, 1.6);
      n.windFilter.frequency.setTargetAtTime(300 + 420 * strength, t, 1.8);
      n.leafGain.gain.setTargetAtTime(0.005 + 0.022 * strength * strength, t, 1.2);
      next.gust += rand(2.5, 6);
    }
    while (next.bubble < end) {
      const t = next.bubble;
      n.waterLow.frequency.setTargetAtTime(rand(380, 720), t, 0.06);
      n.waterHigh.frequency.setTargetAtTime(rand(1400, 2600), t, 0.05);
      if (world.water01 > 0.05 && Math.random() < 0.5) {
        const f = rand(500, 1100);
        chirpNote(t, f, f * 1.5, 0.05, 0.02 * world.water01, n.ambience);
      }
      next.bubble += rand(0.07, 0.2);
    }
  }

  function startTimer() {
    if (context || timer) return; // an injected (offline) context is scheduled by hand
    timer = setInterval(() => { if (ctx.state === 'running') schedule(ctx.currentTime, 0.5); }, 120);
    schedule(ctx.currentTime, 0.5);
  }
  function stopTimer() { clearInterval(timer); timer = 0; }

  function onVisibility() {
    if (!ctx) return;
    clearTimeout(suspendTimer);
    if (document.hidden) {
      stopTimer();
      n.visibility.gain.cancelScheduledValues(ctx.currentTime);
      glide(n.visibility.gain, 0, 0.04);
      suspendTimer = setTimeout(() => ctx.suspend(), 250);
    } else {
      ctx.resume().then(() => {
        n.visibility.gain.cancelScheduledValues(ctx.currentTime);
        glide(n.visibility.gain, 1, 0.3);
        startTimer();
      });
    }
  }

  /* ---------- one-shots ---------- */
  const sounds = {
    hover(t) { kalimba(86, t, 0.025, 0, n.sfx); },
    click(t) { kalimba(74, t, 0.09, -0.1, n.sfx); kalimba(81, t + 0.07, 0.07, 0.1, n.sfx); },
    takeoff(t) {
      swish(t, { from: 250, to: 1400, dur: 0.5, level: 0.14 });
      for (let i = 0; i < 6; i++) swish(t + i * 0.07, { from: 420, to: 300, dur: 0.06, level: 0.12 * (1 - i / 8), type: 'lowpass' });
    },
    land(t) {
      swish(t, { from: 900, to: 180, dur: 0.22, level: 0.12, type: 'lowpass' });
      const env = gain(0, n.sfx);
      const stop = envelope(env.gain, t, 0.12, 0.008, 0, 0.18);
      const o = osc('sine', 150, t, stop, env);
      o.frequency.exponentialRampToValueAtTime(70, t + 0.16);
      release(o, env);
      kalimba(69, t + 0.06, 0.04, 0, n.sfx);
    },
    bloom(t) {
      [62, 66, 69, 73, 76, 80, 81].forEach((m, i) => harp(m, t + i * 0.11, 0.1, -0.5 + i * 0.16, n.sfx));
      [86, 90, 93].forEach((m, i) => kalimba(m, t + 0.85 + i * 0.16, 0.05, rand(-0.5, 0.5), n.sfx));
      [50, 57, 66].forEach((m) => padShot(m, t, 0.045));
      swish(t, { from: 1200, to: 4200, dur: 1.4, level: 0.025 });
    },
    complete(t) {
      [[50, 62, 66, 69], [52, 64, 68, 71], [50, 66, 69, 74, 78]].forEach((chord, c) => {
        const at = t + c * 0.9;
        chord.forEach((m, i) => harp(m, at + i * 0.09, 0.085, -0.4 + i * 0.2, n.sfx));
        chord.slice(0, 3).forEach((m) => padShot(m, at, 0.04));
      });
      [81, 86, 90, 93, 98].forEach((m, i) => kalimba(m, t + 2.7 + i * 0.2, 0.05, rand(-0.6, 0.6), n.sfx));
    },
    thunder(t, o) { thunder(t, o?.distance01); },
    boost(t) { swish(t, { from: 220, to: 1700, dur: 0.7, level: 0.16 }); },
    // following a scent: a soft rising tone that shimmers (detuned pairs beating against each other)
    scent(t) {
      [[74, 81, 0, 0.034], [78, 86, 0.14, 0.026], [81, 90, 0.3, 0.018]].forEach(([from, to, delay, level]) => {
        const at = t + delay;
        for (const cents of [-9, 9]) {
          const env = gain(0, n.sfx);
          env.connect(n.sfxSend);
          const stop = envelope(env.gain, at, level, 0.45, 0.25, 0.8);
          const o = osc('sine', hz(from), at, stop, env);
          o.detune.value = cents;
          o.frequency.exponentialRampToValueAtTime(hz(to), at + 1.1);
          release(o, env);
        }
      });
      [93, 98, 102].forEach((m, i) => kalimba(m, t + 0.55 + i * 0.13, 0.014, rand(-0.6, 0.6), n.sfx));
      swish(t, { from: 1600, to: 5200, dur: 1.2, level: 0.02 });
    },
    // the jay's rasping cry: two harsh bursts, each made of quick grains
    jay(t) {
      for (const [at, len] of [[0, 14], [0.42, 18]]) for (let i = 0; i < len; i++) {
        const k = i / len, level = 0.1 * Math.sin(Math.PI * Math.min(1, k * 1.15 + 0.08));
        swish(t + at + i * 0.0165, { from: 2500 - k * 500, to: 1900 - k * 350, dur: 0.015, level, q: 3.2 });
        if (i % 2) swish(t + at + i * 0.0165, { from: 4300, to: 3500, dur: 0.012, level: level * 0.5, q: 2.4 });
      }
    },
    // feathers beating close by
    wings(t) { for (let i = 0; i < 7; i++) swish(t + i * 0.17, { from: 700, to: 190, dur: 0.12, level: 0.2 * (1 - i / 9), type: 'lowpass' }); },
    // knocked in mid-air: a soft thud and a flutter
    bump(t) {
      const env = gain(0, n.sfx), stop = envelope(env.gain, t, 0.22, 0.006, 0.02, 0.24), o = osc('sine', 170, t, stop, env);
      o.frequency.exponentialRampToValueAtTime(58, t + 0.2); release(o, env);
      for (let i = 0; i < 9; i++) swish(t + 0.05 + i * 0.055, { from: 900, to: 380, dur: 0.045, level: 0.13 * (1 - i / 10) });
      kalimba(57, t + 0.02, 0.05, 0, n.sfx); kalimba(52, t + 0.13, 0.04, 0, n.sfx);
    },
    // the stele wakes: glassy notes climbing over a slow low chord
    runes(t) {
      [38, 45, 50, 57].forEach((m, i) => padShot(m, t + i * 0.2, 0.05));
      [62, 69, 71, 76, 78, 81, 83, 88, 90].forEach((m, i) => { kalimba(m, t + 0.25 + i * 0.24, 0.05 + i * 0.004, Math.sin(i * 1.7) * 0.6, n.sfx); if (i % 2) harp(m - 12, t + 0.3 + i * 0.24, 0.05, 0, n.sfx); });
      swish(t + 2.5, { from: 300, to: 3600, dur: 1.6, level: 0.09 });
      [57, 64, 69].forEach((m) => padShot(m, t + 2.9, 0.05));
    },
    // the stone door sinks: a long grinding rumble and a dull stop
    rumble(t) {
      const env = gain(0, n.sfx), lp = filter('lowpass', 210, 0.8, env), s = ctx.createBufferSource(); env.connect(n.sfxSend); s.buffer = n.brown; s.loop = true; s.connect(lp);
      const stop = envelope(env.gain, t, 0.42, 0.35, 3.8, 0.6); s.start(t, Math.random() * 3); s.stop(stop); release(s, lp, env);
      for (let i = 0; i < 25; i++) swish(t + 0.1 + i * 0.17 + rand(0, 0.06), { from: rand(500, 900), to: rand(180, 320), dur: 0.12, level: rand(0.03, 0.08), q: 1.4 });
      const thud = gain(0, n.sfx), end = envelope(thud.gain, t + 4.45, 0.32, 0.008, 0.02, 0.5), o = osc('sine', 84, t + 4.45, end, thud); thud.connect(n.sfxSend); o.frequency.exponentialRampToValueAtTime(38, t + 4.8); release(o, thud);
      [62, 69, 74, 78].forEach((m, i) => harp(m, t + 4.6 + i * 0.13, 0.08, -0.3 + i * 0.2, n.sfx));
    },
    // the sanctuary: the light climbs the tree, wings take off, then the great butterfly opens
    sanctuary(t) {
      [38, 50, 57, 62].forEach((m, i) => padShot(m, t + i * 0.15, 0.05));
      for (let i = 0; i < 18; i++) kalimba(SCALE[Math.min(SCALE.length - 1, Math.floor(i / 2))] + (i % 2 ? 7 : 0), t + 0.3 + i * 0.19, 0.03 + i * 0.0015, Math.sin(i) * 0.7, n.sfx);
      for (let i = 0; i < 26; i++) swish(t + 1.2 + i * 0.14 + rand(0, 0.05), { from: rand(500, 900), to: rand(250, 420), dur: 0.07, level: 0.05 * Math.sin((i + 1) / 27 * Math.PI) + 0.01, type: 'lowpass' });
      [[43, 59, 66, 74], [45, 61, 69, 76]].forEach((c, k) => c.forEach((m, i) => { padShot(m, t + 4 + k * 1.9, 0.035); harp(m, t + 4 + k * 1.9 + i * 0.1, 0.06, -0.4 + i * 0.25, n.sfx); }));
      [38, 50, 57, 62, 66, 69].forEach((m) => padShot(m, t + 8.1, 0.05));
      [62, 66, 69, 74, 78, 81, 86, 90, 93].forEach((m, i) => harp(m, t + 8.1 + i * 0.07, 0.085, -0.6 + i * 0.15, n.sfx));
      for (let i = 0; i < 12; i++) kalimba(pick(SCALE) + 12, t + 9 + i * 0.36, 0.03, rand(-0.8, 0.8), n.sfx);
      swish(t + 12.6, { from: 900, to: 3800, dur: 1.5, level: 0.05 });
    },
    // unfolding a page: two dry rustles
    map(t) {
      swish(t, { from: 1700, to: 3800, dur: 0.16, level: 0.14, q: 0.6 });
      swish(t + 0.11, { from: 4200, to: 1500, dur: 0.24, level: 0.11, q: 0.7 });
      for (let i = 0; i < 7; i++) swish(t + 0.02 + i * 0.034 + rand(0, 0.012), { from: rand(2500, 5500), to: rand(1500, 3000), dur: 0.022, level: rand(0.04, 0.11), q: 1.2 });
    },
    // something found: two warm notes, a fifth apart
    discover(t) {
      [[69, 0], [76, 0.19]].forEach(([m, delay]) => {
        harp(m, t + delay, 0.11, delay ? 0.2 : -0.2, n.sfx);
        kalimba(m + 12, t + delay, 0.035, 0, n.sfx);
        padShot(m - 12, t + delay, 0.035);
      });
    },
  };
  function padShot(midi, t, level) {
    const env = gain(0, n.sfx);
    env.connect(n.sfxSend);
    const stop = envelope(env.gain, t, level, 0.5, 0.8, 2.4);
    const o = osc('triangle', hz(midi), t, stop, env);
    release(o, env);
  }

  /* ---------- public ---------- */
  return {
    unlock() {
      if (!ctx) {
        const Ctx = globalThis.AudioContext || globalThis.webkitAudioContext;
        if (!context && !Ctx) return Promise.resolve();
        ctx = context || new Ctx({ latencyHint: 'interactive' });
        n = build();
        if (!context) document.addEventListener('visibilitychange', onVisibility);
        startTimer();
      }
      if (!context && !document.hidden && ctx.state !== 'running') return ctx.resume();
      return Promise.resolve();
    },
    setVolumes(v = {}) {
      for (const k of Object.keys(volumes)) if (v[k] != null) volumes[k] = clamp01(v[k]);
      if (n) for (const k of Object.keys(volumes)) glide(n[k].gain, volumes[k], 0.05);
    },
    setScene(name) {
      scene = name === 'menu' ? 'menu' : 'game';
      if (!n) return;
      glide(n.ambience.gain, scene === 'menu' ? 0.6 : 1, 1);
      glide(n.weather.gain, scene === 'menu' ? 0.6 : 1, 1);
      glide(n.scene.gain, scene === 'menu' ? 1 : 0.82, 1);
      if (scene === 'menu') { glide(n.fire.gain, 0, 0.3); glide(n.door.frequency, 19000, 0.3); glide(n.doorWet.frequency, 19000, 0.3); glide(n.doorGain.gain, 1, 0.3); glide(n.doorWetGain.gain, 1, 0.3); }
      if (scene === 'menu') for (const g of [n.flutter, n.air, n.water]) glide(g.gain, 0, 0.2);
    },
    update(dt, s = {}) {
      for (const k of ['speed01', 'flap01', 'water01', 'blooms01', 'timeOfDay01']) if (s[k] != null) world[k] = clamp01(s[k]);
      if (s.landed != null) world.landed = !!s.landed;
      for (const k of WEATHER_KEYS) world[k] = clamp01(s[k]);
      const calm = (1 - clamp01(world.rain01 * 2)) * (1 - world.storm01) * (1 - 0.75 * world.snow01);
      birdMood = calm < birdMood ? calm : Math.min(calm, birdMood + (Number.isFinite(dt) && dt > 0 ? dt : 0) / 14);
      if (!n || ctx.state === 'closed') return;
      const t = ctx.currentTime;
      if (lastUpdate >= 0 && t - lastUpdate < 0.03 && t >= lastUpdate) return; // limit automation events
      lastUpdate = t;
      const inGame = scene === 'game';
      const flap = inGame && !world.landed ? world.flap01 : 0;
      const speed = inGame && !world.landed ? world.speed01 : 0;
      glide(n.flutter.gain, flap * 0.16, 0.06);
      glide(n.flutterLfo.frequency, 6 + 5 * flap, 0.1);
      glide(n.air.gain, speed * speed * 0.2, 0.15);
      glide(n.airFilter.frequency, 350 + 1100 * speed, 0.15);
      glide(n.water.gain, (inGame ? world.water01 : 0) ** 1.4 * 0.22, 0.25);
      const { rain01: rain, wind01: wind, storm01: storm, snow01: snow, shelter01: shelter } = world;
      glide(n.rainHiss.gain, rain ** 1.3 * 0.11 * (1 - 0.65 * shelter), 0.6);
      glide(n.rainBody.gain, rain * 0.22 * (1 - 0.3 * shelter), 0.6);
      glide(n.rainTone.frequency, 7500 - 4800 * shelter, 0.5);
      glide(n.gustAmount.gain, wind ** 1.3 * 0.42 * (1 - 0.35 * shelter), 0.8);
      glide(n.snowAir.gain, snow * 0.016, 1.2);
      glide(n.hush.frequency, 19000 * Math.pow(1500 / 19000, snow), 1);
      glide(n.duck.gain, 1 - 0.34 * storm, 1.2);
      const indoor = inGame ? world.indoor01 : 0;
      for (const f of [n.door, n.doorWet]) glide(f.frequency, 19000 * Math.pow(650 / 19000, indoor), 0.3);
      for (const g of [n.doorGain, n.doorWetGain]) glide(g.gain, 1 - 0.5 * indoor, 0.3);
      glide(n.fire.gain, inGame ? world.fire01 : 0, 0.35);
    },
    play(name, options) {
      if (!n || (!context && ctx.state !== 'running')) return;
      sounds[name]?.(ctx.currentTime + 0.01, options);
    },
    /** Test hook: pre-schedule `seconds` of generative content (offline rendering). */
    scheduleAhead(seconds) { if (n) schedule(ctx.currentTime, seconds); },
    get context() { return ctx; },
    dispose() {
      stopTimer();
      clearTimeout(suspendTimer);
      document.removeEventListener('visibilitychange', onVisibility);
      if (ctx && !context) ctx.close();
      ctx = null; n = null; thunders = 0;
      for (const k of Object.keys(next)) next[k] = 0;
    },
  };
}
