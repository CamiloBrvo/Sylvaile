// Weather: smooth transitions between moods, rain/snow/splashes sheltered by the real canopy, lightning, wet and snowy surfaces.
import * as THREE from 'three';
import { U, OCC } from './materials.js';
const { damp, lerp, clamp } = THREE.MathUtils;

//               sun   hemi  fog  shaft cloud wind rain snow storm  fog colour
const P = {
  clear: { sun: 1,   hemi: 1,    fog: 1,   shaft: 1,   cloud: 0,   wind: 1,   rain: 0,   snow: 0, storm: 0, col: [.16, .24, .24] },
  mist:  { sun: .42, hemi: 1.05, fog: 2.5, shaft: 1.0, cloud: .62, wind: .45, rain: 0,   snow: 0, storm: 0, col: [.30, .37, .36] },
  rain:  { sun: .16, hemi: .98,  fog: 1.55, shaft: .12, cloud: 1,  wind: 1.8, rain: .72, snow: 0, storm: 0, col: [.17, .225, .24] },
  storm: { sun: .05, hemi: .72,  fog: 1.8, shaft: 0,   cloud: 1,   wind: 3.1, rain: 1,   snow: 0, storm: 1, col: [.085, .12, .145] },
  snow:  { sun: .34, hemi: 1.0 , fog: 1.7, shaft: .45, cloud: .85, wind: .7,  rain: 0,   snow: 1, storm: 0, col: [.38, .44, .49] } };
export const WEATHERS = Object.keys(P);
const NEXT = { clear: ['mist', 'rain', 'rain', 'snow'], mist: ['clear', 'clear', 'rain'], rain: ['clear', 'clear', 'storm', 'mist'], storm: ['rain', 'clear'], snow: ['clear', 'mist'] };

export class Weather {
  constructor(renderer, scene, overlay, isWater) {
    this.renderer = renderer; this.scene = scene; this.id = 'clear'; this.auto = true; this.timer = 70; this.c = { ...P.clear, col: [...P.clear.col] }; this.flash = 0; this.bolts = []; this.strike = 6; this.on = {}; this.gust = new THREE.Vector3(); this.t = 0; this.shelter = 0; this.density = 1;
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const common = { uTime: U.uTime, uOcc: U.uOcc, uC: { value: new THREE.Vector3() }, tDepth: { value: null }, uNF: { value: new THREE.Vector2() }, uRes: { value: new THREE.Vector2(1, 1) }, uFogCol: U.uFogCol, uFlash: U.uFlash, uSlant: { value: new THREE.Vector2() }, uFall: { value: 0 } }; this.u = common;
    const VH = `uniform float uTime, uFall, uFlash; uniform sampler2D uOcc; uniform vec3 uC; uniform vec2 uSlant, uRes; attribute vec4 s; varying vec2 q; varying float vA, vZ; float occ(vec2 p){ return texture2D(uOcc, vec2(p.x,-p.y)/${OCC}.+.5).r; }`;
    const FH = `uniform sampler2D tDepth; uniform vec2 uNF, uRes; uniform vec3 uFogCol; uniform float uFlash; varying vec2 q; varying float vA, vZ; float soft(){ float d = texture2D(tDepth, gl_FragCoord.xy/uRes).r*2.-1.; float z = 2.*uNF.x*uNF.y/(uNF.y+uNF.x-d*(uNF.y-uNF.x)); return clamp((z-vZ)*4., 0., 1.); }`;
    const quads = (n, vs, fs, uni = {}) => { const g = new THREE.InstancedBufferGeometry(), pl = new THREE.PlaneGeometry(2, 2); g.index = pl.index; g.setAttribute('position', pl.attributes.position); const a = new Float32Array(n * 4); for (let i = 0; i < a.length; i++) a[i] = Math.random(); g.setAttribute('s', new THREE.InstancedBufferAttribute(a, 4)); g.instanceCount = 0;
      const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide, uniforms: { ...common, ...uni }, vertexShader: VH + vs, fragmentShader: FH + fs })); m.frustumCulled = false; m.userData.max = n; m.visible = false; overlay.add(m); return m; };
    this.rain = quads(9000, `void main(){ vec3 B = vec3(30.,20.,30.); float sp = 1.+s.w*.35; vec3 w = s.xyz*B; w.y -= uFall*sp; w.xz += uSlant*uFall*sp; w = mod(w-uC+B*.5, B)+uC-B*.5;
        vec3 dir = normalize(vec3(uSlant.x,-1.,uSlant.y)); vec3 V = w-cameraPosition; float d = length(V); vec3 side = normalize(cross(dir,V)); float len = .24+.22*s.w, wid = max(.0035, d*.0011);
        vec3 p = w + dir*position.y*len + side*position.x*wid; q = position.xy; float o = occ(w.xz); vA = step(o-.05, w.y)*smoothstep(.35,1.2,d)*smoothstep(15.,9.,d)*(.5+.5*s.w); vec4 mv = viewMatrix*vec4(p,1.); vZ = -mv.z; gl_Position = vA > 0. ? projectionMatrix*mv : vec4(2.,2.,2.,1.); }`,
      `void main(){ float a = vA*(1.-abs(q.x))*smoothstep(1.,.2,abs(q.y))*soft(); gl_FragColor = vec4(uFogCol*1.6+vec3(.22,.26,.29)+uFlash*.8, a*.46); }`);
    this.splash = quads(1500, `void main(){ float T = uTime*2.6+s.z*20., k = floor(T), f = fract(T); vec2 r = fract(s.xy*vec2(127.1,311.7)+k*vec2(.754877,.569840)); vec2 xz = mod(r*20.-uC.xz+10., 20.)+uC.xz-10.; float y = occ(xz); vec3 w = vec3(xz.x,y+.02,xz.y); float d = distance(w,cameraPosition); float S = (.035+.05*s.w)*(.5+f);
        vec3 rt = vec3(viewMatrix[0][0],viewMatrix[1][0],viewMatrix[2][0]); vec3 p = w + rt*position.x*S*1.3 + vec3(0.,1.,0.)*(position.y+1.)*S*.8; q = vec2(position.x, position.y*.5+.5); vA = (1.-f)*smoothstep(10.,8.,d)*step(.4,d)*step(abs(w.y-uC.y),9.); vec4 mv = viewMatrix*vec4(p,1.); vZ = -mv.z-.08; gl_Position = vA>0. ? projectionMatrix*mv : vec4(2.,2.,2.,1.); q.x += 0.; }`,
      `void main(){ float ring = smoothstep(.22,.0,abs(length(vec2(q.x, q.y*3.2))-.8)); float a = abs(q.x)*3.+.5, j = abs(fract(a)-.5), h = .35+.5*fract(sin(floor(a)*12.9)*437.5); float drop = smoothstep(.26,.0,length(vec2(j*.55,(q.y-h)*1.3))); gl_FragColor = vec4(uFogCol*1.5+vec3(.32,.37,.40)+uFlash*.8, max(ring*.55,drop)*vA*.75*soft()); }`);
    this.snow = quads(6500, `void main(){ vec3 B = vec3(28.,18.,28.); float sp = .75+s.w*.5; vec3 w = s.xyz*B; w.y -= uFall*sp; w.xz += uSlant*uFall*sp + vec2(sin(uTime*.9+s.x*40.), cos(uTime*.7+s.z*50.))*(.25+.3*s.w); w = mod(w-uC+B*.5,B)+uC-B*.5; float d = distance(w,cameraPosition); vec4 mv = viewMatrix*vec4(w,1.); float S = max(.010+.016*s.w, d*.0012); mv.xy += position.xy*S; q = position.xy; vA = smoothstep(occ(w.xz)-.05, occ(w.xz)+.25, w.y)*smoothstep(.3,1.,d)*smoothstep(14.,9.,d); vZ = -mv.z; gl_Position = vA>0. ? projectionMatrix*mv : vec4(2.,2.,2.,1.); }`,
      `void main(){ float r = length(q); if(r>1.) discard; gl_FragColor = vec4(vec3(.74,.80,.88)+uFogCol*.3, smoothstep(1.,.25,r)*vA*.9*soft()); }`);
    const bg = new THREE.BufferGeometry(); this.boltPos = new Float32Array(400 * 3); bg.setAttribute('position', new THREE.BufferAttribute(this.boltPos, 3)); this.bolt = new THREE.Mesh(bg, new THREE.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { ...common, uA: { value: 0 } }, vertexShader: 'varying vec2 q; varying float vA, vZ; uniform float uA; void main(){ q = vec2(0.); vA = uA; vec4 mv = viewMatrix*vec4(position,1.); vZ = -mv.z; gl_Position = projectionMatrix*mv; }', fragmentShader: FH + 'void main(){ gl_FragColor = vec4(vec3(1.6,1.8,2.4)*vA*soft(), 1.); }' })); this.bolt.frustumCulled = false; this.bolt.visible = false; overlay.add(this.bolt);
  }
  /** One-time height map of the first surface under the sky: gives true shelter under trees, arches and rocks. */
  bakeShelter(hide) {
    const N = 2048, rt = new THREE.WebGLRenderTarget(N, N, { depthTexture: new THREE.DepthTexture(N, N, THREE.FloatType) }), cam = new THREE.OrthographicCamera(-OCC / 2, OCC / 2, OCC / 2, -OCC / 2, 1, 121); cam.up.set(0, 0, -1); cam.position.set(0, 90, 0); cam.lookAt(0, 0, 0); cam.updateMatrixWorld(true);
    const vis = hide.map(o => o.visible); hide.forEach(o => o.visible = false); this.renderer.setRenderTarget(rt); this.renderer.clear(); this.renderer.render(this.scene, cam); hide.forEach((o, i) => o.visible = vis[i]);
    const out = new THREE.WebGLRenderTarget(N, N, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    const q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ depthTest: false, uniforms: { d: { value: rt.depthTexture } }, vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = vec4(position.xy,0.,1.); }', fragmentShader: 'varying vec2 u; uniform sampler2D d; void main(){ gl_FragColor = vec4(90.-1.-120.*texture2D(d,u).r,0.,0.,1.); }' })); q.frustumCulled = false;
    this.renderer.setRenderTarget(out); this.renderer.render(q, new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1)); const px = new Uint16Array(N * N * 4); this.renderer.readRenderTargetPixels(out, 0, 0, N, N, px); this.renderer.setRenderTarget(null);
    this.map = new Float32Array(N * N); for (let i = 0; i < N * N; i++) this.map[i] = THREE.DataUtils.fromHalfFloat(px[i * 4]); this.N = N; U.uOcc.value = out.texture; rt.dispose();
  }
  roof(x, z) { const N = this.N, i = clamp(Math.floor((x / OCC + .5) * N), 0, N - 1), j = clamp(Math.floor((-z / OCC + .5) * N), 0, N - 1); return this.map[j * N + i]; }
  set(id) { if (id === 'auto') { this.auto = true; this.timer = Math.min(this.timer, 40); return; } this.auto = false; this.go(id); }
  go(id) { if (!P[id] || id === this.id) return; this.id = id; this.timer = 75 + Math.random() * 55; this.strike = 5; this.on.change?.(id); }
  /** Jump to a mood instantly (tests, screenshots). */
  force(id) { this.auto = false; this.id = id; const p = P[id]; this.c = { ...p, col: [...p.col] }; U.uWet.value = p.rain > 0 ? 1 : 0; U.uSnow.value = p.snow; this.on.change?.(id); this.apply(0); }
  lightning(pos) {
    const a = Math.random() * 6.283, R = 55 + Math.random() * 35, base = new THREE.Vector3(pos.x + Math.cos(a) * R, 4, pos.z + Math.sin(a) * R); let n = 0; const seg = (p, w, len, br) => { let c = p.clone(); for (let i = 0; i < len && n < 390; i++) { const e = c.clone().add(new THREE.Vector3((Math.random() - .5) * 5, -3.2 - Math.random() * 2.4, (Math.random() - .5) * 5)), sx = -Math.sin(a) * w, sz = Math.cos(a) * w; for (const v of [[c, -1], [c, 1], [e, 1], [c, -1], [e, 1], [e, -1]]) this.boltPos.set([v[0].x + sx * v[1], v[0].y, v[0].z + sz * v[1]], n++ * 3); if (br && Math.random() < .3) seg(e, w * .45, 4, false); c = e; if (c.y < 0) break; } };
    seg(base.setY(58), .16, 14, true); this.bolt.geometry.setDrawRange(0, n); this.bolt.geometry.attributes.position.needsUpdate = true; this.flashT = 0; this.boltOn = true; const far = clamp((R - 50) / 45, 0, 1); this.bolts.push({ t: .35 + far * 1.9, far });
  }
  update(dt, cam, pos) {
    this.t += dt; if (this.auto) { this.timer -= dt; if (this.timer <= 0) { const o = this.finale ? ['clear'] : NEXT[this.id]; this.timer = 60; this.go(o[Math.floor(Math.random() * o.length)]); } }
    const g = P[this.id], c = this.c; for (const k of ['sun', 'hemi', 'fog', 'shaft', 'cloud', 'wind']) c[k] = damp(c[k], g[k], .42, dt); for (let i = 0; i < 3; i++) c.col[i] = damp(c.col[i], g.col[i], .42, dt);
    const ready = c.cloud > .7 ? 1 : 0; c.rain = damp(c.rain, g.rain * (g.rain ? ready : 1), .5, dt); c.snow = damp(c.snow, g.snow * (g.snow ? ready : 1), .5, dt); c.storm = damp(c.storm, g.storm, .5, dt);
    const lin = (v, t, up, dn) => v < t ? Math.min(t, v + dt / up) : Math.max(t, v - dt / dn);
    U.uWet.value = lin(U.uWet.value, c.rain > .15 ? 1 : c.snow > .3 ? .25 : 0, 12, 45); U.uSnow.value = lin(U.uSnow.value, c.snow > .3 ? 1 : 0, 26, c.rain > .2 ? 8 : 20);
    if (c.storm > .6) { this.strike -= dt; if (this.strike <= 0) { this.strike = 6 + Math.random() * 9; this.lightning(pos); } }
    if (this.flashT !== undefined) { this.flashT += dt; const t = this.flashT, f = Math.max(Math.exp(-t * 11), t > .14 ? .8 * Math.exp(-(t - .14) * 7) : 0); this.flash = f * (this.calm ? .25 : .8); this.bolt.visible = t < .32; this.bolt.material.uniforms.uA.value = f; if (t > 1.4) { this.flash = 0; this.flashT = undefined; } }
    for (const b of [...this.bolts]) if ((b.t -= dt) <= 0) { this.bolts.splice(this.bolts.indexOf(b), 1); this.on.thunder?.(b.far); }
    const s = this.map ? clamp((this.roof(pos.x, pos.z) - pos.y - .5) / 1.2, 0, 1) : 0; this.shelter = damp(this.shelter, s, 2.5, dt);
    const w = Math.max(0, c.wind - 1.2) * (1 - this.shelter * .6), gu = .5 + .5 * Math.sin(this.t * .7) * Math.sin(this.t * .31 + 1); this.gust.set(.8, Math.sin(this.t * 1.7) * .15, .45).multiplyScalar(w * gu * .75);
    this.apply(dt, cam, pos);
  }
  apply(dt, cam) {
    const c = this.c; U.uWind.value = c.wind; U.uRain.value = c.rain; U.uCloud.value = c.cloud; U.uFlash.value = this.flash; U.uFogCol.value.setRGB(...c.col); if (!cam) return;
    const u = this.u; u.uC.value.copy(cam.position); u.uNF.value.set(cam.near, cam.far); const wet = c.rain > .02, sn = c.snow > .02; u.uFall.value = (u.uFall.value + dt * (wet ? 15 : 1.5)) % 600; const sl = wet ? .05 + c.wind * .06 : .22; u.uSlant.value.set(damp(u.uSlant.value.x, sl, 1, dt), damp(u.uSlant.value.y, sl * .55, 1, dt));
    for (const [m, k] of [[this.rain, c.rain], [this.splash, c.rain], [this.snow, c.snow]]) { m.visible = k > .02; m.geometry.instanceCount = Math.floor(m.userData.max * k * this.density); }
  }
}
