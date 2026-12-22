// node tools/cornertest.mjs : drives the butterfly hard into corners, gaps and under roots, and checks that neither it nor the camera ever crosses a surface.
import { chromium } from 'playwright-core'; const url = process.env.URL || 'http://localhost:5188/?test';
const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] }), p = await b.newPage({ viewport: { width: 480, height: 300 } }); let bad = 0; const ok = (n, c, x = '') => { console.log(c ? '  ok  ' : ' FAIL ', n, x); if (!c) bad++; };
await p.goto(url); await p.waitForFunction(() => window.__papillon?.ready, null, { timeout: 40000 });
const r = await p.evaluate(() => {
  const g = __papillon, W = g.W, f = g.fly, V = f.pos.constructor, out = { runs: 0, frames: 0, bodyCross: 0, camCross: 0, camTight: 0, bodyTight: 0, nan: 0, where: [] }; g.ui.showHUD(); g.start(); g.manual = true;
  let sd = 7; const rnd = () => (sd = sd * 16807 % 2147483647) / 2147483647, K = { fwd: 0, back: 0, left: 0, right: 0, up: 0, down: 0, boost: 0 };
  const spots = []; const c = W.layout.cabin, fx = W.door.x - c[0], fz = W.door.z - c[1], L = Math.hypot(fx, fz), X = [fz / L, -fx / L], Z = [fx / L, fz / L];
  if (W.lib.cabin) for (const [x, z] of [[-4.6, -3.4], [4.6, -3.4], [-4.6, 3.4], [4.6, 3.4], [0, 0], [2, 0]]) for (const y of [.6, 2.6, 4.6]) spots.push([c[0] + x * X[0] + z * Z[0], W.door.y - 2.4 + y, c[1] + x * X[1] + z * Z[1], 'cabin']);
  for (const n of ['root_arch_a', 'tree_giant_a', 'tree_giant_b', 'rock_boulder_a', 'rock_boulder_b', 'rock_slab_a', 'log_a', 'cliff_a', 'stump_a', 'lantern_a']) for (const o of (W.layout.objects[n] || []).slice(0, 4)) { const a = rnd() * 6.28; spots.push([o[0] + Math.cos(a) * 3.2, Math.max(W.sample(o[0] + Math.cos(a) * 3.2, o[2] + Math.sin(a) * 3.2), o[1]) + .9, o[2] + Math.sin(a) * 3.2, n]); }
  const d = new V(), seg = (a, b) => { d.subVectors(b, a); const l = d.length(); if (l < 1e-4) return null; return W.raycast(a, d.multiplyScalar(1 / l), l - .01); };
  for (const [x, y, z, n] of spots) { f.pos.set(x, y, z); const c0 = W.closest(f.pos, .3); if (c0 && c0.distance < .27) continue; out.runs++; f.mode = 'fly'; f.vel.set(0, 0, 0); f.yaw = rnd() * 6.28; f.pitch = rnd() - .6; f.snapCam = true; f.curDist = undefined; let hit = 0;
    for (let i = 0; i < 150; i++) { if (i % 30 === 0) { for (const k in K) K[k] = 0; K.fwd = +(rnd() < .8); K.back = +(!K.fwd); K.left = +(rnd() < .3); K.right = +(rnd() < .3); K.up = +(rnd() < .25); K.down = +(rnd() < .3); K.boost = +(rnd() < .5); f.yaw += (rnd() - .5) * 4; f.pitch = (rnd() - .55) * 1.6; }
      const a = f.pos.clone(); f.update(1 / 45, K); out.frames++; if (!isFinite(f.pos.x + g.camera.position.x)) { out.nan++; break; }
      if (seg(a, f.pos)) { out.bodyCross++; hit = 1; } const q = W.closest(f.pos, .25); if (q && q.distance < .12) { out.bodyTight++; }
      if (seg(f.pos, g.camera.position)) { out.camCross++; hit |= 2; } const e = W.closest(g.camera.position, .25); if (e && e.distance < .1) out.camTight++; }
    if (hit) out.where.push(n + hit); }
  return out; });
console.log(JSON.stringify({ ...r, where: undefined }), r.where.join(' ')); ok('butterfly never crosses a surface', !r.bodyCross, r.bodyCross + '/' + r.frames); ok('butterfly keeps clear of walls', r.bodyTight < r.frames * .002, r.bodyTight); ok('camera never crosses a surface', !r.camCross, r.camCross + '/' + r.frames); ok('camera never touches a wall', r.camTight < r.frames * .002, r.camTight); ok('no invalid positions', !r.nan);
await b.close(); console.log(bad ? bad + ' FAILED' : 'ALL PASSED'); process.exit(bad ? 1 : 0);
