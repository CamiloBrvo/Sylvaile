// Films the trailer from the running game (URL, default the dev server), one exact frame at a time so it is perfectly smooth on any computer.
//   node tools/trailer.mjs sheet out.jpg [shots...]  a few frames of each shot, to check the framing
//   node tools/trailer.mjs film dir [shots...]       one silent clip per shot
//   node tools/trailer.mjs music out.wav             the game's own music and sounds, following the cut
//   node tools/trailer.mjs cut dir out.mp4           puts everything together (needs ffmpeg)
import { chromium } from 'playwright-core'; import { spawn, execFileSync } from 'node:child_process'; import { writeFileSync, mkdirSync } from 'node:fs';
import { SHOTS, FPS, TOTAL } from './trailer-shots.mjs';
const [mode, out, ...want] = process.argv.slice(2), list = SHOTS.filter(s => !want.length || want.includes(s.name)), SHEET = mode === 'sheet', N = +(process.env.N || 4), base = process.env.URL || 'http://localhost:5188/';

if (mode === 'cut') { cut(); process.exit(); }
const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
if (mode === 'music') await music(); else await shoot();
await b.close();

async function shoot() {
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: SHEET ? 1 : 1.5 }); p.on('pageerror', e => console.log('ERROR', e.message));
  await p.addInitScript(() => { let s = 7; window.reseed = v => { s = v; }; Math.random = () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; });   // same takes every time
  await p.goto(`${base}?test&seed=5&q=high`); await p.waitForFunction(() => window.__papillon?.ready, null, { timeout: 60000 }); await p.addScriptTag({ url: `${base}tools/trailer-shots.mjs`, type: 'module' }); await p.waitForFunction(() => window.film);
  if (SHEET) { const files = []; for (const s of list) { const r = await p.evaluate(([n, k]) => film.sheet(n, k), [s.name, N]); r.shots.forEach((d, i) => { const f = `${out}.${s.name}.${i}.jpg`; writeFileSync(f, Buffer.from(d, 'base64')); files.push(f); }); console.log(s.name, s.dur + 's', r.notes.join(' ') || 'clear'); }
    execFileSync('ffmpeg', ['-v', 'error', '-y', ...files.flatMap(f => ['-i', f]), '-filter_complex', `${files.map((_, i) => `[${i}]scale=640:-1[a${i}]`).join(';')};${files.map((_, i) => `[a${i}]`).join('')}xstack=inputs=${files.length}:layout=${files.map((_, i) => `${i % N * 640}_${Math.floor(i / N) * 360}`).join('|')}`, '-frames:v', '1', out]); return; }
  mkdirSync(out, { recursive: true }); let sink; await p.exposeFunction('keep', d => { sink.stdin.write(Buffer.from(d.slice(d.indexOf(',') + 1), 'base64')); });
  for (const s of list) { const t0 = Date.now(), n = Math.round(s.dur * FPS); sink = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '10', '-pix_fmt', 'yuv420p', `${out}/${s.name}.mp4`], { stdio: ['pipe', 'inherit', 'inherit'] }); const done = new Promise(r => sink.on('close', r));
    const notes = await p.evaluate(([name, n]) => film.roll(name, n), [s.name, n]); sink.stdin.end(); await done; console.log(s.name, n, 'frames', ((Date.now() - t0) / 1000).toFixed(0) + 's', notes.join(' ')); }
}

async function music() {
  const p = await b.newPage(); p.on('pageerror', e => console.log('ERROR', e.message)); await p.goto(`${base}ui-dev.html`); await p.addScriptTag({ url: `${base}tools/trailer-shots.mjs`, type: 'module' }); await p.waitForFunction(() => window.score);
  writeFileSync(out, Buffer.from(await p.evaluate(u => score(u), `${base}src/audio/audio.js`), 'base64')); console.log('music', out);
}

function cut() {
  const dir = out, file = want[0], inputs = SHOTS.flatMap(s => ['-i', `${dir}/${s.name}.mp4`]);
  const grade = 'eq=contrast=1.04:saturation=1.05', f = `${SHOTS.map((s, i) => `[${i}:v]${s.weather === 'storm' ? 'eq=gamma=1.22:saturation=1.08' : 'null'}[c${i}]`).join(';')};${SHOTS.map((_, i) => `[c${i}]`).join('')}concat=n=${SHOTS.length}:v=1:a=0,${grade},fade=t=in:st=0:d=0.9,fade=t=out:st=${(TOTAL - 1).toFixed(2)}:d=1,format=yuv420p[v]`;
  execFileSync('ffmpeg', ['-v', 'error', '-y', ...inputs, '-i', `${dir}/music.wav`, '-filter_complex', `${f};[${SHOTS.length}:a]loudnorm=I=-15:TP=-1.5:LRA=11,afade=t=out:st=${TOTAL - 1.6}:d=1.6[a]`, '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'slow', '-crf', '21', '-maxrate', '30M', '-bufsize', '60M', '-ar', '48000', '-c:a', 'aac', '-b:a', '192k', '-t', String(TOTAL), '-movflags', '+faststart', file], { stdio: 'inherit' }); console.log('cut', file);
  // light version for the repository (under 10 MB) and a short looping preview for the README
  const web = 'docs/trailer.mp4', two = n => execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', file, '-vf', 'fps=30,scale=1280:-2:flags=lanczos', '-c:v', 'libx264', '-preset', 'veryslow', '-b:v', '2350k', '-pass', String(n), '-passlogfile', `${dir}/pass`, '-pix_fmt', 'yuv420p', ...(n === 1 ? ['-an', '-f', 'null', '/dev/null'] : ['-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', web])]); two(1); two(2); console.log('cut', web);
  const T = {}; let t = 0; for (const s of SHOTS) { T[s.name] = t; t += s.dur; } const bits = [['land', 1, 1.4], ['species', .75, 1.5], ['fox', .1, 1.1], ['jay', .5, 1.2], ['giant', .9, 1.9], ['title', .7, 1.2]];
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', file, '-filter_complex', `${bits.map(([n, a, d], i) => `[0:v]trim=${T[n] + a}:${T[n] + a + d},setpts=PTS-STARTPTS[b${i}]`).join(';')};${bits.map((_, i) => `[b${i}]`).join('')}concat=n=${bits.length}:v=1,fps=12,scale=600:-2:flags=lanczos,split[p][q];[p]palettegen=max_colors=160:stats_mode=diff[r];[q][r]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle`, '-loop', '0', 'docs/trailer.gif']); console.log('cut docs/trailer.gif');
}
