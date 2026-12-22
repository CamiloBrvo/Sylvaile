// node tools/shot.mjs name "x,y,z,yaw,pitch" ... : screenshots of the real game (GPU Chrome) into docs/shots
import { chromium } from 'playwright-core'; import fs from 'node:fs';
const url = process.env.URL || 'http://localhost:5188/?test', args = process.argv.slice(2); fs.mkdirSync('docs/shots', { recursive: true });
const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const p = await b.newPage({ viewport: { width: 1440, height: 810 } }); const seen = new Set();
p.on('console', m => { const t = m.text(); if (/error|warn/.test(m.type()) && !seen.has(t.slice(0, 90))) { seen.add(t.slice(0, 90)); console.log('[' + m.type() + ']', t.slice(0, 900)); } }); p.on('pageerror', e => console.log('[pageerror]', e.stack?.slice(0, 600)));
await p.goto(url); await p.waitForFunction(() => window.__papillon?.ready || document.body.dataset.error, null, { timeout: 25000 });
const err = await p.evaluate(() => document.body.dataset.error); if (err) { console.log('INIT ERROR', err); await b.close(); process.exit(1); }
const snap = async n => { await p.screenshot({ path: `docs/shots/${n}.jpg`, quality: 88, type: 'jpeg' }); };
for (let i = 0; i < args.length; i += 2) { const [n, v] = [args[i], args[i + 1]];
  if (v === 'menu') { await p.waitForTimeout(1800); await snap(n); continue; }
  await p.evaluate(([v, weather]) => { const g = window.__papillon, [x, y, z, yaw, pitch, all] = v.split(',').map(Number); if (g.state !== 'play') { g.ui.showHUD(); g.start(); } if (weather) g.weather.force(weather); if (all) g.W.flowers.forEach(f => g.bloom(f)); g.fly.mode = 'fly'; g.fly.pos.set(x, y + g.W.sample(x, z), z); g.fly.yaw = g.fly.bodyYaw = yaw; g.fly.pitch = pitch; g.fly.vel.set(0, 0, 0); g.fly.snapCam = true; g.fly.curDist = undefined; }, [v, process.env.WEATHER]);
  await p.waitForTimeout(v.split(',')[5] ? 5000 : 700); await snap(n); }
console.log(await p.evaluate(() => { const g = window.__papillon, r = g.renderer.info.render; return `fps ${g.fps.toFixed(1)} calls ${r.calls} tris ${(r.triangles / 1e6).toFixed(2)}M`; }));
await b.close();
